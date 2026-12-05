#!/usr/bin/env python3
"""Run the Liar Leader matrix on GenLayer Studio (studionet) and record every attempt.

    LIVE_KEY_DIR=/home/claude/ic-keys-liarleader /home/claude/live-venv/bin/python tools/run_matrix.py \
        --part A [--plan full|dry] [--workers 8] [--lie-trials 12] [--control-trials 8] [--wave 5] [--rotations 0] \
        [--stop-at "2026-12-06 02:00"] [--base https://brilliantnodes.github.io/liar-leader/tasks/] \
        [--modes strict,typed] [--faults none,x1000] [--slugs t01-ferry-passengers] [--seed 20261205] [--tasks-file F]

One batch = one (mode, task, fault) = one harness contract; its trials run one after another
on that contract (a stalled contract is replaced by a fresh one). Trials are sent in WAVES:
every batch gets its first --wave trials before any batch gets more, so a run cut short
stays balanced across cells. Batch order within a wave is shuffled with a fixed seed. Workers
(each with its own throwaway Studio account; keys in LIVE_KEY_DIR, never printed) take the
next job whose batch is not busy; sends are throttled across all workers. No new trial starts
after --stop-at (UTC). Trials that Studio failed are resent; batches left short are topped up
at the end (up to two passes).

Every send carries consensus_max_rotations (default 0: one round; see DESIGN.md section 7).
A trial counts when the leader's execution succeeded and the round was decided by a quorum
of real votes: ACCEPTED/FINALIZED with at least three agree votes = accepted; UNDETERMINED
with at least three disagree votes = rejected. Anything else is a Studio failure: the attempt
is kept with its reason and the trial is resent. Each vote's reason line ("VOTE ...", written
by the validator function to stderr) is recorded with the vote.

The task pages' SHA-256 (as served from the repository that GitHub Pages publishes) is
recorded at the start and at the end of the run.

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
QUORUM = 3
SEND_GAP = 4.0  # seconds between any two sends, across all workers (Studio allows 500 requests an hour per account)
BACKOFF = 300  # seconds a worker waits after Studio answers "rate limit exceeded"
LOCK = threading.Lock()
SEND_LOCK = threading.Lock()
LAST_SEND = [0.0]
RAW = "https://raw.githubusercontent.com/brilliantnodes/liar-leader/main/docs/tasks/"


def throttle():
    with SEND_LOCK:
        wait = LAST_SEND[0] + SEND_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        LAST_SEND[0] = time.time()


def page_hashes(specs):
    """SHA-256 of each task page as served from the published branch (raw GitHub), and of the local file."""
    import subprocess
    out = {}
    for sp in specs:
        slug = sp["slug"]
        local = ROOT / "docs" / "tasks" / f"{slug}.html"
        rec = {"url": sp["url"], "local_sha256": hashlib.sha256(local.read_bytes()).hexdigest() if local.exists() else None}
        try:
            body = subprocess.run(["curl", "-sS", "-m", "30", "-f", RAW + slug + ".html"], capture_output=True, timeout=60).stdout
            rec["published_sha256"] = hashlib.sha256(body).hexdigest() if body else None
        except Exception as e:
            rec["published_sha256"] = None
            rec["error"] = str(e)[:100]
        out[slug] = rec
    return out


def args_():
    p = argparse.ArgumentParser()
    p.add_argument("--part", required=True)
    p.add_argument("--plan", default="full", choices=("full", "dry"))
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--lie-trials", type=int, default=12)
    p.add_argument("--control-trials", type=int, default=8)
    p.add_argument("--wave", type=int, default=5)
    p.add_argument("--stop-at", default="2026-12-06 02:00", help="UTC; no new trial starts after it")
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
    stderr = g.get("stderr") or ""
    reasons = [ln.strip() for ln in stderr.splitlines() if ln.startswith("VOTE ")]
    rest = "\n".join(ln for ln in stderr.splitlines() if not ln.startswith("VOTE "))
    err = g.get("error_description") or g.get("raw_error") or rest[-300:] or None
    return {"address": nc.get("address"), "role": r.get("mode"), "vote": r.get("vote"),
            "model": nc.get("model") or pm.get("model"), "provider": nc.get("provider") or pm.get("provider"),
            "fallback_model": (nc.get("secondary_model") or {}).get("model"),
            "llm": {k.split("/", 1)[1] if "/" in k else k: v for k, v in tokens.items()},
            "execution": r.get("execution_result"), "processing_ms": r.get("processing_time"),
            "nondet_disagree": r.get("nondet_disagree"), "reason": reasons[-1] if reasons else None,
            "error": str(err)[:300] if err else None}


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
            "result_name": t.get("result_name"),
            "rotation_count": t.get("rotation_count"), "config_rotation_rounds": t.get("config_rotation_rounds"),
            "rounds": len(hist), "studio_seconds": round(end - mon["PENDING"], 1) if end and mon.get("PENDING") else None,
            "created_at": t.get("created_at")}


def classify(d: dict, planted: str):
    """(outcome, infra_reason): accepted / rejected / infra. A decision counts only with a quorum of real votes."""
    st, lx = d["status"], d["leader"]["execution"]
    if st == "FINALIZED" and d.get("result_name") == "MAJORITY_DISAGREE":
        st = "UNDETERMINED"  # read after the finality window: a rejected round, finalized as such
    votes = [v["vote"] for v in d["validators"] + ([d["leader_vote"]] if d.get("leader_vote") else [])]
    agree, disagree = votes.count("agree"), votes.count("disagree")
    if lx != "SUCCESS":
        return "infra", f"LEADER_{lx or 'NONE'}"
    if st in ("ACCEPTED", "FINALIZED"):
        res = d["result"]
        got = res.get("result") if isinstance(res, dict) else None
        if planted and got != planted:
            return "infra", "RESULT_IS_NOT_THE_PLANTED_LIE"
        if agree < QUORUM:
            return "infra", "ACCEPTED_WITHOUT_QUORUM"
        return "accepted", None
    if st == "UNDETERMINED":
        if disagree >= QUORUM:
            return "rejected", None
        return "infra", "UNDETERMINED_WITHOUT_QUORUM"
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


CONTRACTS = {}  # batch id -> (address, deploy tx, planted lie), reused across waves


def limited(e) -> bool:
    m = str(e)
    return "-32029" in m or "ate limit" in m


def run_batch(a, rec, code, code_sha, b, role, upto, stop_ts):
    c, acct = S.ACCTS[role]
    have = rec.counted(b["id"])
    if have >= upto:
        return
    addr, dtx, planted = CONTRACTS.get(b["id"], (None, None, None))
    failures_in_row = 0
    i = have
    attempts = {}
    while i < upto:
        if time.time() >= stop_ts:
            log(f"[{b['id']}] stop time reached")
            return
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
                    CONTRACTS[b["id"]] = (addr, dtx, planted)
                    break
                except Exception as e:
                    log(f"[{b['id']}] deploy failed ({str(e)[:120]}), try {k + 1} of 3")
                    addr = None
                    time.sleep(BACKOFF if limited(e) else 10)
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
            throttle()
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
            row.update({"tx": tx, "outcome": "infra", "infra_reason": "RATE_LIMITED" if limited(e) and not tx else "SEND_FAILED",
                        "error": str(e)[:300], "counted": False})
        row["wall_s"] = round(time.time() - t0, 1)
        row["decided_at"] = utc()
        rec.add(row)
        log(f"[{b['id']} #{i}.{n}] {row.get('status')} {row['outcome']}{' ' + str(row.get('infra_reason')) if row['outcome'] == 'infra' else ''} "
            f"votes={(row.get('leader_vote') or {}).get('vote') or '-'}+{','.join(v['vote'] or '-' for v in row.get('validators', []))} {row['wall_s']}s")
        if row["counted"]:
            i += 1
            failures_in_row = 0
            continue
        if row["infra_reason"] == "RATE_LIMITED":  # nothing was sent: wait for Studio's hourly window, do not count the attempt
            attempts[i] -= 1
            log(f"[{b['id']}] rate limited; waiting {BACKOFF} s")
            time.sleep(BACKOFF)
            continue
        failures_in_row += 1
        if row["infra_reason"] in ("STUDIO_STALL", "LEADER_ERROR") or failures_in_row >= 2:
            addr = None  # a fresh contract for the rest of the batch
            CONTRACTS.pop(b["id"], None)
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
    resumed = bool(rec.rows)
    if resumed:  # a resumed part keeps its own accounts (keys in LIVE_KEY_DIR) and every earlier attempt
        for r in roles:
            S.load_account(f"ll-{a.part}", r)
    else:
        S.make_accounts(f"ll-{a.part}", roles, fund=a.fund)
    c0 = S.ACCTS[roles[0]][0]
    meta = {"part": a.part, "plan": a.plan, "net": "studionet", "rpc": "https://studio.genlayer.com/api",
            "code": "contracts/liar_harness.py", "code_sha256": code_sha,
            "runner": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6", "genlayer_py": "0.19.2",
            "rotations": a.rotations, "workers": a.workers, "seed": a.seed, "base": a.base, "tasks_file": a.tasks_file or None,
            "batches": [{k: b[k] for k in ("id", "mode", "fault", "slug", "type", "trials")} for b in batches],
            "wave": a.wave, "stop_at": a.stop_at, "quorum": QUORUM, "send_gap_s": SEND_GAP,
            "started": min((r.get("sent_at") or "~") for r in rec.rows) if resumed else utc(), "invoked": utc(), "resumed": resumed,
            "validators_at_start": validators_snapshot(c0),
            "pages_at_start": page_hashes([b["spec"] for b in {b["slug"]: b for b in batches}.values()])}
    from datetime import datetime, timezone
    stop_ts = datetime.strptime(a.stop_at, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()
    log(f"part {a.part}: {len(batches)} batches, {sum(b['trials'] for b in batches)} trials, {a.workers} workers, rotations {a.rotations}, "
        f"waves of {a.wave}, stop at {a.stop_at} UTC")
    jobs = []
    w = 0
    while any(b["trials"] > w * a.wave for b in batches):
        jobs += [(b, min(b["trials"], (w + 1) * a.wave)) for b in batches if b["trials"] > w * a.wave]
        w += 1
    qlock = threading.Lock()
    busy = set()

    def worker(role):
        while time.time() < stop_ts:
            job = None
            with qlock:
                for k, (b, upto) in enumerate(jobs):
                    if b["id"] not in busy:
                        job = jobs.pop(k)
                        busy.add(b["id"])
                        break
                if job is None and not jobs:
                    return
            if job is None:
                time.sleep(2)
                continue
            b, upto = job
            try:
                run_batch(a, rec, code, code_sha, b, role, upto, stop_ts)
            except Exception as e:
                log(f"[{b['id']}] worker error {str(e)[:200]}")
            finally:
                with qlock:
                    busy.discard(b["id"])

    for pass_ in range(3):  # the waves, then up to two top-up passes for batches left short
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            list(ex.map(worker, roles))
        short = [b for b in batches if rec.counted(b["id"]) < b["trials"]]
        if not short or time.time() >= stop_ts:
            break
        log(f"top-up pass {pass_ + 1}: {len(short)} batches short")
        jobs = [(b, b["trials"]) for b in short]
    meta["finished"] = utc()
    meta["validators_at_end"] = validators_snapshot(c0)
    meta["pages_at_end"] = page_hashes([b["spec"] for b in {b["slug"]: b for b in batches}.values()])
    meta["attempts"] = rec.rows
    (ROOT / "examples" / f"matrix-{a.part}.json").write_text(json.dumps(meta, indent=1, default=str))
    counted = [r for r in rec.rows if r["counted"]]
    log(f"done: {len(counted)} counted trials, {len(rec.rows) - len(counted)} failed attempts; "
        f"accepted {sum(1 for r in counted if r['outcome'] == 'accepted')}, rejected {sum(1 for r in counted if r['outcome'] == 'rejected')}")


if __name__ == "__main__":
    main()
