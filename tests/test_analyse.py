"""The statistics in tools/analyse.py against known values."""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)

import analyse as A  # noqa: E402


def close(a, b, tol=1e-3):
    return abs(a - b) < tol


def test_wilson_known_values():
    lo, hi = A.wilson(0, 24)
    assert close(lo, 0.0, 1e-9) and close(hi, 0.1380, 1e-3)
    lo, hi = A.wilson(0, 30)
    assert close(hi, 0.1135, 1e-3)
    lo, hi = A.wilson(12, 24)
    assert close(lo, 0.3136, 1e-3) and close(hi, 0.6864, 1e-3)
    assert A.wilson(0, 0) == [None, None]


def test_fisher_known_values():
    assert close(A.fisher(0, 24, 6, 18), 0.0221, 1e-3)  # two-sided
    assert close(A.fisher(6, 18, 0, 24, "greater"), 0.0111, 1e-3)
    assert close(A.fisher(1, 9, 11, 3), 0.0028, 1e-3)  # the classic tea-tasting-sized table
    assert A.fisher(0, 24, 0, 24) == 1.0
    assert close(A.fisher(3, 1, 1, 3, "greater"), 0.2429, 1e-3)


def test_holm():
    adj = A.holm([0.01, 0.04, 0.03, 0.5])
    assert [round(x, 4) for x in adj] == [0.04, 0.09, 0.09, 0.5]


def test_model_merge_and_judged():
    assert A.model_of("policy:prd-gpt-6.1-sol") == A.model_of("openai/gpt-6.1-sol") == "gpt-6.1-sol"
    assert A.model_of("anthropic/claude-sonnet-5.5") == "claude-sonnet-5.5" and A.model_of(None) == "unknown"
    assert A.judged({"vote": "agree", "reason": "VOTE design=strict tag=x derive=ok cmp=equal vote=agree"})
    assert not A.judged({"vote": "disagree", "reason": "VOTE design=strict tag= derive=error error=X vote=disagree"})
    assert not A.judged({"vote": "disagree", "reason": "VOTE design=comparative tag=x derive=ok judge=nonbool vote=disagree"})
    assert A.judged({"vote": "disagree", "reason": "VOTE design=noncomparative tag=x input=ok judge=false vote=disagree"})
    assert not A.judged({"vote": "idle", "reason": None}) and not A.judged({"vote": "timeout", "reason": None})
    assert not A.judged({"vote": "disagree", "reason": "VOTE design=typed tag=x derive=refused vote=disagree"})


def test_grading():
    from study.tasks import BY_SLUG
    t = BY_SLUG["t01-ferry-passengers"]
    assert A.grade(t, "48,213") == "correct" and A.grade(t, "45907") == "wrong" and A.grade(t, "about 48k") == "unparseable"
    assert A.grade(BY_SLUG["t09-dividend-decision"], "Suspended.") == "correct"
