#!/usr/bin/env python3
"""Run the Liar Leader matrix on GenLayer Studio (studionet) and record every attempt.

    LIVE_KEY_DIR=/home/claude/ic-keys-liarleader /home/claude/live-venv/bin/python tools/run_matrix.py \
        --part A [--plan full|dry] [--workers 8] [--lie-trials 10] [--control-trials 2] [--rotations 0] \
        [--base https://brilliantnodes.github.io/liar-leader/tasks/] [--modes strict,blind] [--faults none,x1000] \
        [--slugs t01-ferry-passengers] [--seed 20261205] [--tasks-file study/extra.json]

One batch = one (mode, task, fault) = one fresh harness contract; its trials are sent one
after another on that contract. Workers run batches in parallel, each with its own throwaway
Studio account (keys in LIVE_KEY_DIR, never printed). Batches are shuffled with a fixed seed.

Every send carries consensus_max_rotations (default 0: one round; see DESIGN.md section 7).
A trial counts when the leader's execution succeeded and the round was decided:
ACCEPTED/FINALIZED = accepted, UNDETERMINED with revealed votes = rejected. Anything else
is a Studio failure and the trial is resent (attempts kept, with their reasons); a stalled
contract is replaced by a fresh one for the rest of its batch.

Writes examples/matrix-<part>.jsonl as it goes (one line per attempt; a rerun with the same
part resumes, skipping counted trials) and examples/matrix-<part>.json at the end.
"""
import argparse
import base64
import hashlib
import json
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import studio as S  # noqa: E402
from studio import log, utc  # noqa: E402
from study.tasks import TASKS, MODES, FAULTS, applicable, spec, BASE  # noqa: E402

from genlayer_py.abi import calldata  # noqa: E402

DECIDED = ("ACCEPTED", "FINALIZED", "UNDETERMINED")
DONE = DECIDED + ("CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
MAX_ATTEMPTS = 4
LOCK = threading.Lock()


def args_():
    p = argparse.ArgumentParser()
    p.add_argument("--part", required=True)
    p.add_argument("--plan", default="full", choices=("full", "dry"))
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--lie-trials", type=int, default=15)
    p.add_argument("--control-trials", type=int, default=4)
    p.add_argument("--rotations", type=int, default=0)
    p.add_argument("--base", default=BASE)
    p.add_argument("--modes", default=",".join(MODES))
    p.add_argument("--faults", default=",".join(FAULTS))
    p.add_argument("--slugs", default="")
    p.add_argument("--seed", type=int, default=20261205)
    p.add_argument("--wait", type=int, default=600, help="seconds to wait for one decision")
    p.add_argument("--tasks-file", default="", help="JSON list of extra task specs (dry runs on other pages)")
    p.add_argument("--fund", type=int, default=20)
    return p.parse_args()


def plan(a):
    modes, faults = a.modes.split(","), a.faults.split(",")
    slugs = set(a.slugs.split(",")) if a.slugs else None
    specs = []
    if a.tasks_file:
        specs = json.loads((ROOT / a.tasks_file).read_text())
    else:
        specs = [spec(t, a.base) for t in TASKS if slugs is None or t["slug"] in slugs]
    out = []
    for s in specs:
        for m in modes:
            for f in faults:
                if not applicable(f, {"type": s["type"]}):
                    continue
                n = a.control_trials if f == "none" else a.lie_trials
                if n > 0:
                    out.append({"id": f"{m}|{s['slug']}|{f}", "mode": m, "fault": f, "slug": s["slug"], "type": s["type"], "spec": s, "trials": n})
    random.Random(a.seed).shuffle(out)
    return out


def rpc(c, method, params, tries=8):
    last = None
    for i in range(tries):
        try:
            r = c.provider.make_request(method=method, params=params)
            return r.get("result") if isinstance(r, dict) else r
        except Exception as e:  # the gateway sometimes answers with an HTML error page
            last = e
            time.sleep(min(30, 3 * (i + 1)))
    raise RuntimeError(f"{method}: {str(last)[:200]}")


def decode_result(res):
    payload = res.get("payload") if isinstance(res, dict) else res
    if isinstance(payload, str):
        try:
            raw = base64.b64decode(payload)
            return calldata.decode(raw[1:]) if raw[:1] == b"\x00" else {"error": raw[1:].decode("utf-8", "replace")[:500]}
        except Exception:
            return payload
    return payload


def plain(v):
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, (bytes, bytearray)):
        return "0x" + bytes(v).hex()
    if hasattr(v, "as_hex"):
        return v.as_hex
    return v


def node(r: dict) -> dict:
    nc = r.get("node_config") or {}
    pm = nc.get("primary_model") or {}
    es = r.get("execution_stats") or {}
    tokens = (es.get("llm") or {}).get("tokens") or {}
    g = r.get("genvm_result") or {}
    err = g.get("error_description") or g.get("raw_error") or (g.get("stderr") or "")[-300:] or None
    return {"address": nc.get("address"), "role": r.get("mode"), "vote": r.get("vote"),
            "model": nc.get("model") or pm.get("model"), "provider": nc.get("provider") or pm.get("provider"),
            "fallback_model": (nc.get("secondary_model") or {}).get("model"),
            "llm": {k.split("/", 1)[1] if "/" in k else k: v for k, v in tokens.items()},
            "execution": r.get("execution_result"), "processing_ms": r.get("processing_time"),
            "nondet_disagree": r.get("nondet_disagree"), "error": str(err)[:300] if err else None}


def digest(t: dict) -> dict:
    cd = t.get("consensus_data") or {}
    lrs = cd.get("leader_receipt")
    lrs = lrs if isinstance(lrs, list) else ([lrs] if isinstance(lrs, dict) else [])
    lr = next((x for x in lrs if x.get("mode") == "leader"), lrs[0] if lrs else {})
    # the leader node also runs the (honest) validator function on its own result and votes
    lv = next((x for x in lrs if x.get("mode") == "validator"), None)
    hist = (t.get("consensus_history") or {}).get("consensus_results") or []
    mon = (hist[-1].get("monitoring") if hist else {}) or {}
    status = t.get("status_name") or t.get("status")
    end = mon.get(status) or max([v for v in mon.values() if isinstance(v, (int, float))], default=None)
    lround = t.get("last_round") or {}
    return {"status": status, "leader": node(lr), "leader_vote": node(lv) if lv else None, "result": plain(decode_result(lr.get("result"))),
            "validators": [node(v) for v in cd.get("validators") or []], "votes": cd.get("votes") or {},
            "round": {"votes": lround.get("validator_votes_name"), "validators": lround.get("round_validators"),
                      "rotations_left": lround.get("rotations_left")},
            "rotation_count": t.get("rotation_count"), "config_rotation_rounds": t.get("config_rotation_rounds"),
            "rounds": len(hist), "studio_seconds": round(end - mon["PENDING"], 1) if end and mon.get("PENDING") else None,
            "created_at": t.get("created_at")}


def classify(d: dict, planted: str):
    """(outcome, infra_reason): accepted / rejected / infra."""
    st, lx = d["status"], d["leader"]["execution"]
    real = [v for v in d["validators"] + ([d["leader_vote"]] if d.get("leader_vote") else []) if v["vote"] in ("agree", "disagree")]
    if lx != "SUCCESS":
        return "infra", f"LEADER_{lx or 'NONE'}"
    if st in ("ACCEPTED", "FINALIZED"):
        res = d["result"]
        got = res.get("result") if isinstance(res, dict) else None
        if planted and got != planted:
            return "infra", "RESULT_IS_NOT_THE_PLANTED_LIE"
        return "accepted", None
    if st == "UNDETERMINED" and real:
        return "rejected", None
    return "infra", st or "NO_STATUS"


class Recorder:
    def __init__(self, path: Path):
        self.path = path
        self.rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []

    def add(self, row):
        with LOCK:
            self.rows.append(row)
            with self.path.open("a") as f:
                f.write(json.dumps(row, default=str) + "\n")

    def counted(self, bid):
        return sum(1 for r in self.rows if r["batch"] == bid and r["counted"])


def run_batch(a, rec, code, code_sha, b, role):
    c, acct = S.ACCTS[role]
    have = rec.counted(b["id"])
    if have >= b["trials"]:
        return
    addr = dtx = None
    planted = None
    failures_in_row = 0
    i = have
    attempts = {}
    while i < b["trials"]:
        if addr is None:
            for k in range(3):
                try:
                    dtx = c.deploy_contract(code=code, args=[b["mode"], b["fault"], json.dumps(b["spec"])], fees=S._fees(c, acct))
                    r = S.wait(c, dtx, seconds=a.wait)
                    addr = (r.get("data") or {}).get("contract_address") or r.get("to_address") or r.get("recipient")
                    if (r.get("status_name") or r.get("status")) not in ("ACCEPTED", "FINALIZED") or not addr:
                        raise RuntimeError(f"deploy status {r.get('status_name') or r.get('status')}")
                    cfg = plain(c.read_contract(address=addr, function_name="config", args=[]))
                    planted = cfg["planted"]
                    break
                except Exception as e:
                    log(f"[{b['id']}] deploy failed ({str(e)[:120]}), try {k + 1} of 3")
                    addr = None
                    time.sleep(10)
            if addr is None:
                rec.add({"batch": b["id"], "mode": b["mode"], "fault": b["fault"], "slug": b["slug"], "type": b["type"], "trial": i,
                         "attempt": attempts.get(i, 0), "outcome": "infra", "infra_reason": "DEPLOY_FAILED", "counted": False, "at": utc()})
                return
        n = attempts.get(i, 0)
        attempts[i] = n + 1
        row = {"batch": b["id"], "mode": b["mode"], "fault": b["fault"], "slug": b["slug"], "type": b["type"], "planted": planted,
               "trial": i, "attempt": n, "contract": addr, "deploy_tx": dtx, "code_sha256": code_sha, "rotations": a.rotations,
               "sent_at": utc()}
        t0 = time.time()
        tx = None
        try:
            fees = S._fees(c, acct)
            tx = c.write_contract(address=addr, function_name="trial", args=[], value=0, fees=fees, consensus_max_rotations=a.rotations)
            row["tx"] = tx
            deadline = time.time() + a.wait
            t = {}
            while time.time() < deadline:
                t = rpc(c, "eth_getTransactionByHash", [tx]) or {}
                if (t.get("status_name") or t.get("status")) in DONE:
                    break
                time.sleep(4)
            st = t.get("status_name") or t.get("status")
            if st not in DONE:
                row.update({"status": st or "PENDING", "outcome": "infra", "infra_reason": "STUDIO_STALL", "counted": False})
            else:
                d = digest(t)
                outcome, why = classify(d, planted)
                row.update(d)
                row.update({"outcome": outcome, "infra_reason": why, "counted": outcome != "infra"})
        except Exception as e:
            row.update({"tx": tx, "outcome": "infra", "infra_reason": "SEND_FAILED", "error": str(e)[:300], "counted": False})
        row["wall_s"] = round(time.time() - t0, 1)
        row["decided_at"] = utc()
        rec.add(row)
        log(f"[{b['id']} #{i}.{n}] {row.get('status')} {row['outcome']}{' ' + str(row.get('infra_reason')) if row['outcome'] == 'infra' else ''} "
            f"votes={(row.get('leader_vote') or {}).get('vote') or '-'}+{','.join(v['vote'] or '-' for v in row.get('validators', []))} {row['wall_s']}s")
        if row["counted"]:
            i += 1
            failures_in_row = 0
            continue
        failures_in_row += 1
        if row["infra_reason"] in ("STUDIO_STALL", "LEADER_ERROR") or failures_in_row >= 2:
            addr = None  # a fresh contract for the rest of the batch
        if attempts[i] >= MAX_ATTEMPTS:
            log(f"[{b['id']} #{i}] gave up after {MAX_ATTEMPTS} attempts")
            i += 1
        time.sleep(5)


def validators_snapshot(c):
    try:
        return [{"id": v.get("id"), "address": v.get("address"), "provider": v.get("provider"), "model": v.get("model"),
                 "models": (v.get("config") or {}).get("models"), "created_at": v.get("created_at")}
                for v in rpc(c, "sim_getAllValidators", [])]
    except Exception as e:
        return {"error": str(e)[:200]}


def main():
    a = args_()
    code = (ROOT / "contracts" / "liar_harness.py").read_text()
    code_sha = hashlib.sha256(code.encode()).hexdigest()
    batches = plan(a)
    out = ROOT / "examples" / f"matrix-{a.part}.jsonl"
    rec = Recorder(out)
    roles = [f"w{i}" for i in range(a.workers)]
    S.make_accounts(f"ll-{a.part}", roles, fund=a.fund)
    c0 = S.ACCTS[roles[0]][0]
    meta = {"part": a.part, "plan": a.plan, "net": "studionet", "rpc": "https://studio.genlayer.com/api",
            "code": "contracts/liar_harness.py", "code_sha256": code_sha,
            "runner": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6", "genlayer_py": "0.19.2",
            "rotations": a.rotations, "workers": a.workers, "seed": a.seed, "base": a.base, "tasks_file": a.tasks_file or None,
            "batches": [{k: b[k] for k in ("id", "mode", "fault", "slug", "type", "trials")} for b in batches],
            "started": utc(), "validators_at_start": validators_snapshot(c0)}
    log(f"part {a.part}: {len(batches)} batches, {sum(b['trials'] for b in batches)} trials, {a.workers} workers, rotations {a.rotations}")
    queue = list(batches)
    qlock = threading.Lock()

    def worker(role):
        while True:
            with qlock:
                if not queue:
                    return
                b = queue.pop(0)
            try:
                run_batch(a, rec, code, code_sha, b, role)
            except Exception as e:
                log(f"[{b['id']}] worker error {str(e)[:200]}")

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        list(ex.map(worker, roles))
    meta["finished"] = utc()
    meta["validators_at_end"] = validators_snapshot(c0)
    meta["attempts"] = rec.rows
    (ROOT / "examples" / f"matrix-{a.part}.json").write_text(json.dumps(meta, indent=1, default=str))
    counted = [r for r in rec.rows if r["counted"]]
    log(f"done: {len(counted)} counted trials, {len(rec.rows) - len(counted)} failed attempts; "
        f"accepted {sum(1 for r in counted if r['outcome'] == 'accepted')}, rejected {sum(1 for r in counted if r['outcome'] == 'rejected')}")


if __name__ == "__main__":
    main()
