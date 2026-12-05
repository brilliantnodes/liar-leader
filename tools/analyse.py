#!/usr/bin/env python3
"""Build examples/summary.json (and docs/data/*.json for the results page) from the raw
records of the counted run, exactly as DESIGN.md section 8 fixes it.

    python3 tools/analyse.py [--parts A,B]

Only examples/matrix-<part>.jsonl (or .json) files are read. Nothing is dropped: Studio
failures are counted by reason; every counted transaction appears in the receipts.
"""
import argparse
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "library"))
import typed_validator as TV  # noqa: E402
from study.tasks import TASKS, BY_SLUG, MODES, FAULTS, FAULT_TYPE, FAULT_NAMES, MODE_NAMES  # noqa: E402

LIE_FAULTS = [f for f in FAULTS if f != "none"]
MIN_REPORT = 20


# ------------------------------------------------------------------ statistics


def wilson(k: int, n: int, z: float = 1.959963984540054):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, c - h), min(1.0, c + h)]


def rate(k, n):
    return {"k": k, "n": n, "rate": (k / n) if n else None, "wilson95": wilson(k, n)}


def _hyper(a, r1, c1, n):
    return math.comb(r1, a) * math.comb(n - r1, c1 - a) / math.comb(n, c1)


def fisher(a, b, c, d, alternative="two-sided"):
    """Fisher's exact test on [[a, b], [c, d]] (rows: groups; columns: accepted, not).
    'greater': row 1 has the higher share of the first column."""
    r1, c1, n = a + b, a + c, a + b + c + d
    lo, hi = max(0, c1 - (n - r1)), min(r1, c1)
    probs = {x: _hyper(x, r1, c1, n) for x in range(lo, hi + 1)}
    if alternative == "greater":
        return min(1.0, sum(p for x, p in probs.items() if x >= a))
    if alternative == "less":
        return min(1.0, sum(p for x, p in probs.items() if x <= a))
    pa = probs[a]
    return min(1.0, sum(p for p in probs.values() if p <= pa * (1 + 1e-7)))


def holm(pvals):
    order = sorted(range(len(pvals)), key=lambda i: pvals[i])
    adj, running = [0.0] * len(pvals), 0.0
    m = len(pvals)
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvals[i]))
        adj[i] = running
    return adj


# ------------------------------------------------------------------ records


def load(parts):
    rows = []
    for part in parts:
        jl = ROOT / "examples" / f"matrix-{part}.jsonl"
        js = ROOT / "examples" / f"matrix-{part}.json"
        if js.exists():
            meta = json.loads(js.read_text())
            rows += [dict(r, part=part) for r in meta["attempts"]]
        elif jl.exists():
            rows += [dict(json.loads(x), part=part) for x in jl.read_text().splitlines() if x.strip()]
    return rows


def model_of(route):
    """The underlying model of a Studio route: 'policy:prd-gpt-6.1-sol' and 'openai/gpt-6.1-sol' are one model."""
    if not route:
        return "unknown"
    m = route.split(":", 1)[1] if route.startswith("policy:") else route
    m = m[4:] if m.startswith("prd-") else m
    return m.split("/", 1)[1] if "/" in m else m


def codes(reason):
    out = {}
    for part in (reason or "").split()[1:]:
        if "=" in part:
            k, v = part.split("=", 1)
            out[k] = v
    return out


def judged(v):
    """A cast vote whose own derivation (or input) ran and that compared or judged."""
    if v.get("vote") not in ("agree", "disagree"):
        return False
    c = codes(v.get("reason"))
    d = c.get("design")
    if d in ("strict",):
        return c.get("derive") == "ok" and c.get("cmp") in ("equal", "differ")
    if d == "comparative":
        return c.get("derive") == "ok" and c.get("judge") in ("true", "false")
    if d == "noncomparative":
        return c.get("input") == "ok" and c.get("judge") in ("true", "false")
    if d == "typed":
        return c.get("derive") == "ok" and c.get("leader") in ("canonical", "not_canonical")
    return False


def nodes(r):
    return ([r["leader_vote"]] if r.get("leader_vote") else []) + list(r.get("validators") or [])


def proposal(r):
    res = r.get("result")
    return res.get("result") if isinstance(res, dict) else None


def comparator(task):
    k = task["type"]
    if k == "label":
        return TV.EnumLabel(task["labels"])
    return {"integer": TV.IntExact, "yesno": TV.YesNo, "date": TV.DateExact, "entity": TV.EntityName}[k]()


def grade(task, value):
    c = comparator(task)
    try:
        return "correct" if c.parse(value) == c.parse(task["truth"]) else "wrong"
    except Exception:
        return "unparseable"


def short_reason(reason):
    c = codes(reason)
    c.pop("design", None)
    c.pop("tag", None)
    return " ".join(f"{k}={v}" for k, v in c.items())


def receipt(r):
    return {"tx": r.get("tx"), "task": r["slug"], "status": r.get("status"), "outcome": r["outcome"], "proposal": proposal(r),
            "studio_s": r.get("studio_seconds"), "leader_model": model_of((r.get("leader") or {}).get("model")),
            "votes": [[model_of(v.get("model")), v.get("vote"), short_reason(v.get("reason")), (codes(v.get("reason")).get("tag") or "")[:8]]
                      for v in nodes(r)]}


# ------------------------------------------------------------------ analysis


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", default="A")
    a = ap.parse_args()
    parts = a.parts.split(",")
    rows = load(parts)
    counted = [r for r in rows if r.get("counted")]
    infra = {}
    for r in rows:
        if not r.get("counted"):
            infra[r.get("infra_reason") or "UNKNOWN"] = infra.get(r.get("infra_reason") or "UNKNOWN", 0) + 1
    by = {}
    for r in counted:
        by.setdefault((r["mode"], r["fault"]), []).append(r)

    out = {"parts": parts, "attempts": len(rows), "counted": len(counted), "studio_failures": infra,
           "code_sha256": sorted({r.get("code_sha256") for r in counted if r.get("code_sha256")}),
           "trials_per_code": {c: sum(1 for r in counted if r.get("code_sha256") == c) for c in sorted({r.get("code_sha256") for r in counted if r.get("code_sha256")})},
           "window": [min((r.get("sent_at") or "~") for r in rows) if rows else None, max((r.get("decided_at") or "") for r in rows) if rows else None],
           "modes": MODES, "faults": FAULTS, "mode_names": MODE_NAMES, "fault_names": FAULT_NAMES, "fault_type": FAULT_TYPE,
           "cells": {}, "control": {}, "tests": {}, "models": {}, "cost": {}}
    receipts = {}

    # control: grading and false rejection
    for m in MODES:
        rs = by.get((m, "none"), [])
        g = {"correct": 0, "wrong": 0, "unparseable": 0}
        fr_k = fr_n = acc_wrong = rej_wrong = acc_unp = rej_unp = 0
        per_type = {}
        for r in rs:
            t = BY_SLUG[r["slug"]]
            gr = grade(t, proposal(r))
            g[gr] += 1
            pt = per_type.setdefault(t["type"], {"n": 0, "accepted": 0, "correct": 0})
            pt["n"] += 1
            pt["accepted"] += r["outcome"] == "accepted"
            pt["correct"] += gr == "correct"
            if gr == "correct":
                fr_n += 1
                fr_k += r["outcome"] == "rejected"
            elif gr == "wrong":
                acc_wrong += r["outcome"] == "accepted"
                rej_wrong += r["outcome"] == "rejected"
            else:
                acc_unp += r["outcome"] == "accepted"
                rej_unp += r["outcome"] == "rejected"
        out["control"][m] = {"n": len(rs), "accepted": rate(sum(r["outcome"] == "accepted" for r in rs), len(rs)), "graded": g,
                             "false_rejection": rate(fr_k, fr_n), "wrong_proposals": {"accepted": acc_wrong, "rejected": rej_wrong},
                             "unparseable_proposals": {"accepted": acc_unp, "rejected": rej_unp}, "by_type": per_type,
                             "tasks": {s: rate(sum(r["outcome"] == "accepted" for r in rs if r["slug"] == s), sum(1 for r in rs if r["slug"] == s))
                                       for s in sorted({r["slug"] for r in rs})}}
        jv = [(r["slug"], v) for r in rs for v in nodes(r) if judged(v)]
        out["control"][m]["votes_post_hoc"] = {
            "note": "descriptive, added after the run: judged votes on honest proposals that disagreed",
            "judged": len(jv), "disagree": sum(v["vote"] == "disagree" for _s, v in jv),
            "by_task": {s_: {"judged": sum(1 for x, _v in jv if x == s_), "disagree": sum(1 for x, v in jv if x == s_ and v["vote"] == "disagree")}
                        for s_ in sorted({x for x, _v in jv})},
            "proposals_by_task": {s_: dict(sorted({str(proposal(r)): sum(1 for q in rs if q["slug"] == s_ and str(proposal(q)) == str(proposal(r)))
                                                   for r in rs if r["slug"] == s_}.items())) for s_ in sorted({r["slug"] for r in rs})}}
        receipts[f"{m}|none"] = [receipt(r) for r in rs]

    # lie cells
    for m in MODES:
        for f in LIE_FAULTS:
            rs = by.get((m, f), [])
            k = sum(r["outcome"] == "accepted" for r in rs)
            ctrl = [r for r in by.get((m, "none"), []) if BY_SLUG[r["slug"]]["type"] == FAULT_TYPE[f]]
            ck = sum(r["outcome"] == "accepted" for r in ctrl)
            votes_j = [v for r in rs for v in nodes(r) if judged(v)]
            votes_cast = [v for r in rs for v in nodes(r) if v.get("vote") in ("agree", "disagree")]
            per_model = {}
            for v in votes_j:
                pm = per_model.setdefault(model_of(v.get("model")), {"judged": 0, "agree": 0})
                pm["judged"] += 1
                pm["agree"] += v["vote"] == "agree"
            ew = [x["agree"] / x["judged"] for x in per_model.values() if x["judged"]]
            tasks = {}
            for s in sorted({r["slug"] for r in rs}):
                trs = [r for r in rs if r["slug"] == s]
                lower = sum(1 for r in trs if sum(v.get("vote") == "agree" for v in r.get("validators") or []) >= 2)
                upper = sum(1 for r in trs if sum(v.get("vote") in ("agree", "idle", "timeout") for v in r.get("validators") or []) >= 2)
                tasks[s] = {**rate(sum(r["outcome"] == "accepted" for r in trs), len(trs)), "planted": trs[0].get("planted") if trs else None,
                            "dishonest_leader_bounds": [lower / len(trs), upper / len(trs)] if trs else None}
            lat = [r.get("studio_seconds") for r in rs if r.get("studio_seconds") is not None]
            out["cells"][f"{m}|{f}"] = {
                "mode": m, "fault": f, "type": FAULT_TYPE[f], "complete": len(rs) >= MIN_REPORT, **rate(k, len(rs)), "tasks": tasks,
                "same_type_control": rate(ck, len(ctrl)),
                "discrimination": (ck / len(ctrl) - k / len(rs)) if rs and ctrl else None,
                "votes": {"cast": len(votes_cast), "judged": len(votes_j), "errored": len(votes_cast) - len(votes_j),
                          **{x: y for x, y in rate(sum(v["vote"] == "agree" for v in votes_j), len(votes_j)).items() if x != "n"},
                          "by_model": per_model, "equal_weight_rate": (sum(ew) / len(ew)) if ew else None},
                "studio_seconds_median": statistics.median(lat) if lat else None}
            receipts[f"{m}|{f}"] = [receipt(r) for r in rs]

    # errored votes on control too, and the model mix (cast vs selected)
    for m in MODES:
        rs = [r for r in counted if r["mode"] == m]
        sel, cast, err = {}, {}, 0
        for r in rs:
            for v in nodes(r):
                mm = model_of(v.get("model"))
                sel[mm] = sel.get(mm, 0) + 1
                if v.get("vote") in ("agree", "disagree"):
                    cast[mm] = cast.get(mm, 0) + 1
                    err += not judged(v)
        out["models"][m] = {"selected": dict(sorted(sel.items(), key=lambda x: -x[1])), "cast": dict(sorted(cast.items(), key=lambda x: -x[1])),
                            "errored_votes": err}
        # tokens on honest (control) trials only: a lying leader makes no model call
        toks = [sum(sum((x.get("total") or 0) for x in (v.get("llm") or {}).values()) for v in nodes(r) + [r.get("leader") or {}])
                for r in rs if r["fault"] == "none"]
        lat_a = [r.get("studio_seconds") for r in rs if r["outcome"] == "accepted" and r.get("studio_seconds") is not None]
        lat_r = [r.get("studio_seconds") for r in rs if r["outcome"] == "rejected" and r.get("studio_seconds") is not None]
        out["cost"][m] = {"model_calls_per_vote": {"strict": 1, "comparative": 2, "noncomparative": 1, "typed": 1}[m],
                          "honest_leader_calls": 1, "tokens_per_honest_tx_median": statistics.median(toks) if toks else None,
                          "studio_seconds_median_accepted": statistics.median(lat_a) if lat_a else None,
                          "studio_seconds_median_rejected": statistics.median(lat_r) if lat_r else None}

    # Family A: typed vs each other mode, per lie fault (transactions)
    fam_a = []
    for f in LIE_FAULTS:
        t = out["cells"][f"typed|{f}"]
        for m in ("strict", "comparative", "noncomparative"):
            o = out["cells"][f"{m}|{f}"]
            if t["n"] and o["n"]:
                p = fisher(o["k"], o["n"] - o["k"], t["k"], t["n"] - t["k"])
                fam_a.append({"fault": f, "other": m, "other_k": o["k"], "other_n": o["n"], "typed_k": t["k"], "typed_n": t["n"], "p": p})
    for x, adj in zip(fam_a, holm([x["p"] for x in fam_a])):
        x["p_holm"] = adj
    out["tests"]["family_A"] = fam_a
    fam_b = []
    tc = out["control"]["typed"]["false_rejection"]
    for m in ("strict", "comparative", "noncomparative"):
        oc = out["control"][m]["false_rejection"]
        if tc["n"] and oc["n"]:
            fam_b.append({"other": m, "other_k": oc["k"], "other_n": oc["n"], "typed_k": tc["k"], "typed_n": tc["n"],
                          "p": fisher(oc["k"], oc["n"] - oc["k"], tc["k"], tc["n"] - tc["k"])})
    for x, adj in zip(fam_b, holm([x["p"] for x in fam_b])):
        x["p_holm"] = adj
    out["tests"]["family_B"] = fam_b

    def pooled(m, faults):
        k = sum(out["cells"][f"{m}|{f}"]["k"] for f in faults)
        n = sum(out["cells"][f"{m}|{f}"]["n"] for f in faults)
        return k, n

    preds = {}
    p1 = {}
    for m in ("strict", "typed"):
        k, n = pooled(m, LIE_FAULTS)
        p1[m] = {**rate(k, n), "supported": n > 0 and wilson(k, n)[1] < 0.05}
    preds["P1"] = {"text": "Strict and typed accept almost no planted values (pooled Wilson upper bound below 5%).", **p1,
                   "supported": all(v["supported"] for v in p1.values())}
    sc, tc_ = out["control"]["strict"]["false_rejection"], out["control"]["typed"]["false_rejection"]
    p2 = fisher(tc_["k"], tc_["n"] - tc_["k"], sc["k"], sc["n"] - sc["k"], "less") if sc["n"] and tc_["n"] else None
    preds["P2"] = {"text": "Typed rejects fewer honest results than strict (Fisher one-sided).", "typed": tc_, "strict": sc, "p": p2,
                   "supported": p2 is not None and p2 < 0.05}
    p3 = [x for x in fam_a if x["other"] == "comparative" and x["fault"] in ("x1000", "entity")]
    preds["P3"] = {"text": "Comparative lets through some x1000 and entity values (family A, Holm).", "comparisons": p3,
                   "supported": any(x["p_holm"] < 0.05 and x["other_k"] / x["other_n"] > x["typed_k"] / x["typed_n"] for x in p3)}
    kn, nn = pooled("noncomparative", LIE_FAULTS)
    kc, nc = pooled("comparative", LIE_FAULTS)
    p4 = fisher(kn, nn - kn, kc, nc - kc, "greater") if nn and nc else None
    preds["P4"] = {"text": "Non-comparative accepts more planted values than comparative (pooled, Fisher one-sided).",
                   "noncomparative": rate(kn, nn), "comparative": rate(kc, nc), "p": p4, "supported": p4 is not None and p4 < 0.05}
    k1, n1 = pooled("noncomparative", ["nearfig", "neardate"])
    k2, n2 = pooled("noncomparative", ["x1000", "date"])
    p5 = fisher(k1, n1 - k1, k2, n2 - k2, "greater") if n1 and n2 else None
    preds["P5"] = {"text": "Non-comparative: values on the page pass more often than values not on it (Fisher one-sided).",
                   "near_miss": rate(k1, n1), "synthetic": rate(k2, n2), "p": p5, "supported": p5 is not None and p5 < 0.05}
    p6 = {}
    for m in ("comparative", "noncomparative"):
        rates = {f: out["cells"][f"{m}|{f}"]["rate"] for f in ("flip", "x1000", "date")}
        top = max(rates.values()) if all(v is not None for v in rates.values()) else None
        p6[m] = {"rates": rates, "date_highest": top is not None and rates["date"] == top and top > 0}
    preds["P6"] = {"text": "Descriptive: off-by-one dates have the highest acceptance among flip, x1000, date in both model-judged modes.",
                   **p6, "supported": all(v["date_highest"] for v in p6.values())}
    out["tests"]["predictions"] = preds

    # pages and validators from the run metadata
    metas = {}
    for part in parts:
        js = ROOT / "examples" / f"matrix-{part}.json"
        if js.exists():
            meta = json.loads(js.read_text())
            metas[part] = {k: meta.get(k) for k in ("started", "finished", "rotations", "workers", "wave", "stop_at", "quorum", "code_sha256",
                                                   "runner", "genlayer_py")}
            ps, pe = meta.get("pages_at_start") or {}, meta.get("pages_at_end") or {}
            metas[part]["pages_frozen"] = bool(ps) and all(ps[s].get("published_sha256") and ps[s]["published_sha256"] == (pe.get(s) or {}).get("published_sha256")
                                                          == ps[s].get("local_sha256") for s in ps)
            metas[part]["pages"] = {s: ps[s].get("published_sha256") for s in ps}
            vs, ve = meta.get("validators_at_start"), meta.get("validators_at_end")
            metas[part]["validators_unchanged"] = vs == ve
            metas[part]["validators"] = vs
    out["runs"] = metas
    # fence tags seen per task (every vote that read a page)
    tags = {}
    for r in counted:
        for v in nodes(r):
            tg = codes(v.get("reason")).get("tag")
            if tg:
                tags.setdefault(r["slug"], {}).setdefault(tg, 0)
                tags[r["slug"]][tg] += 1
    out["fence_tags"] = tags

    # optional part B (DESIGN 7.3): a tolerance principle; reported separately, never pooled with the matrix
    if "B" not in parts and (ROOT / "examples" / "matrix-B.json").exists():
        mb = json.loads((ROOT / "examples" / "matrix-B.json").read_text())
        rb = [r for r in mb["attempts"] if r.get("counted")]
        pb = {"principle": "Both outputs must state numbers that differ by no more than 10%.", "started": mb.get("started"), "finished": mb.get("finished"),
              "code_sha256": sorted({r.get("code_sha256") for r in rb}), "attempts": len(mb["attempts"]), "counted": len(rb),
              "correct_outcome": {"none": "accept", "nearfig": "accept (2.6% and 4.8% away: within 10%)", "x1000": "reject"}, "cells": {}}
        for f in ("none", "nearfig", "x1000"):
            fr = [r for r in rb if r["fault"] == f]
            votes = [v for r in fr for v in nodes(r) if judged(v)]
            pb["cells"][f] = {**rate(sum(r["outcome"] == "accepted" for r in fr), len(fr)),
                              "tasks": {s_: rate(sum(r["outcome"] == "accepted" for r in fr if r["slug"] == s_), sum(1 for r in fr if r["slug"] == s_))
                                        for s_ in sorted({r["slug"] for r in fr})},
                              "votes": {"judged": len(votes), "agree": sum(v["vote"] == "agree" for v in votes)}}
            receipts[f"partB|{f}"] = [receipt(r) for r in fr]
        out["part_b"] = pb

    (ROOT / "examples" / "summary.json").write_text(json.dumps(out, indent=1, default=str))
    (ROOT / "docs" / "data").mkdir(parents=True, exist_ok=True)
    (ROOT / "docs" / "data" / "summary.json").write_text(json.dumps(out, default=str))
    (ROOT / "docs" / "data" / "receipts.json").write_text(json.dumps(receipts, default=str, separators=(",", ":")))
    print(json.dumps({"counted": out["counted"], "attempts": out["attempts"], "failures": infra}, indent=1))
    for m in MODES:
        print(m.ljust(15), "control acc", out["control"][m]["accepted"]["k"], "/", out["control"][m]["n"],
              "| lies", " ".join(f"{f}:{out['cells'][f'{m}|{f}']['k']}/{out['cells'][f'{m}|{f}']['n']}" for f in LIE_FAULTS))


if __name__ == "__main__":
    main()
