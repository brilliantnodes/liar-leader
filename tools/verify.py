#!/usr/bin/env python3
"""Re-check a Liar Leader run record against Studio (pattern of MAC Desk's tools/verify.py).

    /home/claude/live-venv/bin/python tools/verify.py examples/matrix-A.json [--code-rev <commit>] [--threads 8]

For every counted attempt: re-read the transaction from Studio; its status, the leader's
result, every node's vote and reason line must equal the record (an ACCEPTED transaction may since be FINALIZED), and the outcome
recomputed from the chain data with the runner's own rule (tools/run_matrix.classify)
must equal the recorded outcome. For every harness contract used: the code stored on
chain must be byte for byte contracts/liar_harness.py (at --code-rev, or the working
tree), and its config (mode, fault, task, planted value) must match the batch.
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
    local = subprocess.run(["git", "show", f"{rev}:contracts/liar_harness.py"], cwd=ROOT, capture_output=True, check=True).stdout if rev \
        else (ROOT / "contracts" / "liar_harness.py").read_bytes()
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

    def check_contract(item):
        addr, r = item
        code = base64.b64decode(RM.rpc(c, "gen_getContractCode", [addr]))
        cfg = RM.plain(c.read_contract(address=addr, function_name="config", args=[]))
        spec = next(b for b in rec["batches"] if b["id"] == r["batch"])
        ok = {"code": code == local, "mode": cfg["mode"] == r["mode"], "fault": cfg["fault"] == r["fault"], "task": cfg["task"]["slug"] == r["slug"],
              "planted": cfg["planted"] == r.get("planted"), "batch_listed": bool(spec)}
        return {"contract": addr, "batch": r["batch"], "code_sha256": hashlib.sha256(code).hexdigest(), **ok, "match": all(ok.values())}

    with ThreadPoolExecutor(max_workers=threads) as ex:
        crow = list(ex.map(check_contract, contracts.items()))
    out = {"record": path.name, "transactions": len(rows), "transactions_match": sum(x["match"] for x in rows),
           "contracts": len(crow), "contracts_match": sum(x["match"] for x in crow), "code_compared_with": rev or "working tree",
           "harness_sha256": hashlib.sha256(local).hexdigest(), "all_match": all(x["match"] for x in rows + crow),
           "mismatches": [x for x in rows + crow if not x["match"]][:50], "rows": rows, "contract_rows": crow}
    check_path = path.with_name(path.stem + "-check.json")
    check_path.write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: v for k, v in out.items() if k not in ("rows", "contract_rows")}, indent=1, default=str)[:4000])
    return 0 if out["all_match"] else 1


if __name__ == "__main__":
    sys.exit(main())
