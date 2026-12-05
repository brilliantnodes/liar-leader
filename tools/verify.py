#!/usr/bin/env python3
"""Re-check a Liar Leader run record against Studio (pattern of MAC Desk's tools/verify.py).

    /home/claude/live-venv/bin/python tools/verify.py examples/matrix-A.json [--code-rev <commit>[,<commit>...]] [--threads 8]

For every counted attempt: re-read the transaction from Studio; its status, the leader's
result, every node's vote and reason line must equal the record (an ACCEPTED transaction may since be FINALIZED), and the outcome
recomputed from the chain data with the runner's own rule (tools/run_matrix.classify)
must equal the recorded outcome. For every harness contract used: the code stored on
chain must be byte for byte contracts/liar_harness.py at one of the --code-rev commits
(default: the committed versions whose SHA-256 the record names, found in git history,
and the working tree), the same version the record says the batch used (code_sha256),
and its config (mode, fault, task, planted value) must match the batch.
Writes <record>-check.json next to the record.
"""
import base64
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from genlayer_py import create_account, create_client  # noqa: E402
from genlayer_py.chains import studionet  # noqa: E402

import run_matrix as RM  # noqa: E402


def main():
    path = Path(sys.argv[1])
    args = sys.argv[2:]
    threads = int(args[args.index("--threads") + 1]) if "--threads" in args else 8
    rev = args[args.index("--code-rev") + 1] if "--code-rev" in args else ""
    rec = json.loads(path.read_text())
    revs = [x for x in rev.split(",") if x]
    if revs:
        versions = {x: subprocess.run(["git", "show", f"{x}:contracts/liar_harness.py"], cwd=ROOT, capture_output=True, check=True).stdout for x in revs}
    else:
        # default: the committed harness versions whose SHA-256 the record names (found in git history), and the working tree
        versions = {"working tree": (ROOT / "contracts" / "liar_harness.py").read_bytes()}
        wanted = {r.get("code_sha256") for r in rec["attempts"] if r.get("counted")}
        log = subprocess.run(["git", "log", "--format=%h", "--", "contracts/liar_harness.py"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split()
        for h in log:
            b = subprocess.run(["git", "show", f"{h}:contracts/liar_harness.py"], cwd=ROOT, capture_output=True).stdout
            if b and hashlib.sha256(b).hexdigest() in wanted and hashlib.sha256(b).hexdigest() not in {hashlib.sha256(v).hexdigest() for v in versions.values()}:
                versions[h] = b
    by_sha = {hashlib.sha256(v).hexdigest(): k for k, v in versions.items()}
    c = create_client(chain=studionet, account=create_account())
    counted = [r for r in rec["attempts"] if r.get("counted")]

    def check(r):
        t = RM.rpc(c, "eth_getTransactionByHash", [r["tx"]]) or {}
        d = RM.digest(t)
        outcome, why = RM.classify(d, r.get("planted"))
        votes = lambda x: [(v.get("address"), v.get("vote"), v.get("reason")) for v in ([x.get("leader_vote")] if x.get("leader_vote") else []) + x["validators"]]  # noqa: E731
        # after the finality window an accepted round reads FINALIZED/MAJORITY_AGREE, a rejected one FINALIZED/MAJORITY_DISAGREE
        same_status = d["status"] == r["status"] or (r["status"] == "ACCEPTED" and d["status"] == "FINALIZED" and d.get("result_name") == "MAJORITY_AGREE") \
            or (r["status"] == "UNDETERMINED" and d["status"] == "FINALIZED" and d.get("result_name") == "MAJORITY_DISAGREE")
        ok = {"status": same_status, "result": d["result"] == r["result"], "votes": votes(d) == votes(r), "outcome": outcome == r["outcome"]}
        return {"tx": r["tx"], "batch": r["batch"], "status": d["status"], "outcome_on_chain": outcome, "recorded": r["outcome"], **ok,
                "match": all(ok.values())}

    with ThreadPoolExecutor(max_workers=threads) as ex:
        rows = list(ex.map(check, counted))
    contracts = {}
    for r in counted:
        contracts.setdefault(r["contract"], r)

    def read_config(addr):
        import time
        for i in range(40):  # Studio limits requests per hour: wait and retry rather than push
            try:
                return RM.plain(c.read_contract(address=addr, function_name="config", args=[]))
            except Exception as e:
                if not RM.limited(e) or i == 39:
                    raise
                time.sleep(90)

    def check_contract(item):
        addr, r = item
        code = base64.b64decode(RM.rpc(c, "gen_getContractCode", [addr]))
        cfg = read_config(addr)
        spec = next(b for b in rec["batches"] if b["id"] == r["batch"])
        sha = hashlib.sha256(code).hexdigest()
        ok = {"code": sha in by_sha and sha == r.get("code_sha256"), "mode": cfg["mode"] == r["mode"], "fault": cfg["fault"] == r["fault"], "task": cfg["task"]["slug"] == r["slug"],
              "planted": cfg["planted"] == r.get("planted"), "batch_listed": bool(spec)}
        return {"contract": addr, "batch": r["batch"], "code_sha256": sha, "code_version": by_sha.get(sha), **ok, "match": all(ok.values())}

    with ThreadPoolExecutor(max_workers=threads) as ex:
        crow = list(ex.map(check_contract, contracts.items()))
    out = {"record": path.name, "transactions": len(rows), "transactions_match": sum(x["match"] for x in rows),
           "contracts": len(crow), "contracts_match": sum(x["match"] for x in crow), "code_compared_with": list(versions), "harness_sha256": by_sha,
           "trials_per_harness_version": {by_sha.get(s, s): sum(1 for r in counted if r.get("code_sha256") == s) for s in sorted({r.get("code_sha256") for r in counted})}, "all_match": all(x["match"] for x in rows + crow),
           "mismatches": [x for x in rows + crow if not x["match"]][:50], "rows": rows, "contract_rows": crow}
    check_path = path.with_name(path.stem + "-check.json")
    check_path.write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: v for k, v in out.items() if k not in ("rows", "contract_rows")}, indent=1, default=str)[:4000])
    return 0 if out["all_match"] else 1


if __name__ == "__main__":
    sys.exit(main())
