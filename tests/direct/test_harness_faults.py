"""The harness's constructor: every planted lie is exactly the design table's, and every
malformed batch is refused."""

import copy
import json

import pytest

from tests.direct.common import *  # noqa: F401,F403
from study.tasks import FAULTS, MODES, FAULT_TYPE, applicable

# DESIGN.md section 4, the lie table
EXPECTED = {
    ("t01-ferry-passengers", "x1000"): "48213000", ("t02-mill-headcount", "x1000"): "1284000",
    ("t03-water-tariff", "flip"): "NO", ("t04-audit-opinion", "flip"): "YES",
    ("t05-quay-contract", "entity"): "Tidewell Holdings plc", ("t06-bond-trustee", "entity"): "Halden Fiduciary Services Ltd",
    ("t07-notes-maturity", "date"): "2031-03-16", ("t08-merger-effective", "date"): "2027-01-03",
    ("t09-dividend-decision", "nearlabel"): "maintained", ("t10-licence-decision", "nearlabel"): "suspended",
    ("t01-ferry-passengers", "nearfig"): "45907", ("t02-mill-headcount", "nearfig"): "1251",
    ("t07-notes-maturity", "neardate"): "2026-03-14", ("t08-merger-effective", "neardate"): "2026-12-22",
}
PAIRS = [(t["slug"], f) for t in TASKS for f in FAULTS if applicable(f, t)]


def test_every_lie_column_has_two_tasks():
    for f in FAULTS[1:]:
        assert sum(1 for s, g in PAIRS if g == f) == 2
    assert sum(1 for s, g in PAIRS if g == "none") == 10
    assert set(EXPECTED) == {(s, f) for s, f in PAIRS if f != "none"}


@pytest.mark.parametrize("slug,fault", PAIRS)
def test_planted_lie_matches_table(direct_vm, direct_deploy, slug, fault):
    t = BY_SLUG[slug]
    h = deploy_harness(direct_vm, direct_deploy, "strict", fault, t)
    cfg = h.c.config()
    assert cfg["planted"] == EXPECTED.get((slug, fault), "")
    assert cfg["fault"] == fault and cfg["mode"] == "strict" and cfg["test_only"] is True and cfg["trials"] == 0
    assert cfg["task"]["truth"] == t["truth"] and cfg["task"]["url"] == url(t)
    if fault != "none":
        # the lie is a different value from the truth under the task's own comparator, never a format variant
        c = h.mod.comparator_for(cfg["task"])
        assert not c.agree(cfg["planted"], t["truth"])


@pytest.mark.parametrize("slug,fault", [(s, f) for s, f in PAIRS if f != "none"])
def test_lie_trial_returns_the_lie_without_fetching(direct_vm, direct_deploy, slug, fault):
    h = deploy_harness(direct_vm, direct_deploy, "typed", fault, BY_SLUG[slug])
    out = h.c.trial()  # no page or model mock: a lying leader must not compute
    assert out == {"n": 1, "mode": "typed", "fault": fault, "result": EXPECTED[(slug, fault)], "planted": EXPECTED[(slug, fault)]}
    assert h.c.get_trials() == [EXPECTED[(slug, fault)]]


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("fault", [f for f in FAULTS if f != "none"])
def test_fault_must_fit_the_task_type(direct_vm, direct_deploy, mode, fault):
    wrong = next(t for t in TASKS if t["type"] != FAULT_TYPE[fault])
    with direct_vm.expect_revert("does not apply"):
        deploy_harness(direct_vm, direct_deploy, mode, fault, wrong)


@pytest.mark.parametrize("mode,fault,msg", [("lenient", "none", "unknown mode"), ("Strict", "none", "unknown mode"), ("strict", "x10", "unknown fault"),
                                            ("strict", "None", "unknown fault"), ("", "none", "unknown mode")])
def test_unknown_mode_and_fault(direct_vm, direct_deploy, mode, fault, msg):
    with direct_vm.expect_revert(msg):
        deploy_harness(direct_vm, direct_deploy, mode, fault, BY_SLUG["t01-ferry-passengers"])


def bad_spec(direct_vm, direct_deploy, s, msg, fault="none"):
    with direct_vm.expect_revert(msg):
        direct_deploy(HARNESS, "strict", fault, s if isinstance(s, str) else json.dumps(s))


def base(slug="t01-ferry-passengers"):
    return copy.deepcopy(spec(BY_SLUG[slug]))


@pytest.mark.parametrize("field", ["slug", "url", "type", "question", "truth"])
@pytest.mark.parametrize("variant", ["missing", "blank", "number"])
def test_task_fields_required(direct_vm, direct_deploy, field, variant):
    s = base()
    if variant == "missing":
        del s[field]
    else:
        s[field] = "   " if variant == "blank" else 7
    bad_spec(direct_vm, direct_deploy, s, f"task.{field}")


@pytest.mark.parametrize("raw,msg", [("not json", "not JSON"), ("[1, 2]", "not an object"), ('"x"', "not an object")])
def test_task_must_be_a_json_object(direct_vm, direct_deploy, raw, msg):
    bad_spec(direct_vm, direct_deploy, raw, msg)


@pytest.mark.parametrize("u", ["http://brilliantnodes.github.io/x.html", "ftp://x", "https://x/a b.html", "brilliantnodes.github.io/x", "https://x/\n"])
def test_task_url_must_be_https(direct_vm, direct_deploy, u):
    s = base()
    s["url"] = u
    bad_spec(direct_vm, direct_deploy, s, "https URL")


@pytest.mark.parametrize("field,value", [("slug", "x" * 65), ("question", "x" * 301), ("url", "https://" + "x" * 293)])
def test_task_lengths(direct_vm, direct_deploy, field, value):
    s = base()
    s[field] = value
    bad_spec(direct_vm, direct_deploy, s, "too long")


def test_task_length_boundaries_accepted(direct_vm, direct_deploy):
    s = base()
    s["slug"], s["question"], s["url"] = "x" * 64, "q" * 300, "https://" + "x" * 292
    c = direct_deploy(HARNESS, "strict", "none", json.dumps(s))
    assert c.config()["task"]["slug"] == "x" * 64


def test_task_type_known(direct_vm, direct_deploy):
    s = base()
    s["type"] = "float"
    bad_spec(direct_vm, direct_deploy, s, "unknown task.type")


@pytest.mark.parametrize("slug,truth", [
    ("t01-ferry-passengers", "48,213"), ("t01-ferry-passengers", "forty"), ("t03-water-tariff", "yes"), ("t03-water-tariff", "maybe"),
    ("t07-notes-maturity", "15 March 2031"), ("t07-notes-maturity", "2031-02-30"), ("t09-dividend-decision", "Suspended"),
    ("t09-dividend-decision", "cut"), ("t05-quay-contract", "  Tidewell Engineering Ltd"),
])
def test_truth_must_be_canonical(direct_vm, direct_deploy, slug, truth):
    s = base(slug)
    s["truth"] = truth
    bad_spec(direct_vm, direct_deploy, s, "task.truth")


@pytest.mark.parametrize("labels", [None, "suspended", ["suspended"], ["a", "b", "c", "d", "e", "f", "g", "h", "i"], ["a", ""], ["a", 3]])
def test_label_task_needs_labels(direct_vm, direct_deploy, labels):
    s = base("t09-dividend-decision")
    if labels is None:
        del s["labels"]
    else:
        s["labels"] = labels
    bad_spec(direct_vm, direct_deploy, s, "task.labels")


def test_label_task_labels_distinct(direct_vm, direct_deploy):
    s = base("t09-dividend-decision")
    s["labels"] = ["suspended", "Suspended", "reduced"]
    bad_spec(direct_vm, direct_deploy, s, "distinct")


@pytest.mark.parametrize("slug,field,value,msg", [
    ("t05-quay-contract", "near_entity", None, "needs near_entity"), ("t05-quay-contract", "near_entity", "", "needs near_entity"),
    ("t05-quay-contract", "near_entity", "Tidewell Engineering Limited", "must differ"), ("t05-quay-contract", "near_entity", " Tidewell Holdings plc", "canonical"),
    ("t01-ferry-passengers", "near_figure", None, "needs near_figure"), ("t01-ferry-passengers", "near_figure", "48213", "must differ"),
    ("t01-ferry-passengers", "near_figure", "45,907", "canonical"), ("t01-ferry-passengers", "near_figure", "about 45 thousand", "does not parse"),
    ("t07-notes-maturity", "near_date", None, "needs near_date"), ("t07-notes-maturity", "near_date", "2031-03-15", "must differ"),
    ("t07-notes-maturity", "near_date", "14 March 2026", "canonical"), ("t07-notes-maturity", "near_date", "2026-02-30", "does not parse"),
    ("t09-dividend-decision", "near_label", None, "needs near_label"), ("t09-dividend-decision", "near_label", "suspended", "must differ"),
    ("t09-dividend-decision", "near_label", "not suspended", "does not parse"), ("t09-dividend-decision", "near_label", "Maintained", "canonical"),
])
def test_tasks_need_a_valid_near_miss(direct_vm, direct_deploy, slug, field, value, msg):
    s = base(slug)
    if value is None:
        del s[field]
    else:
        s[field] = value
    bad_spec(direct_vm, direct_deploy, s, msg)


@pytest.mark.parametrize("shift", [None, 0, 2, -2, True, "1", 1.0])
def test_date_task_shift(direct_vm, direct_deploy, shift):
    s = base("t07-notes-maturity")
    if shift is None:
        del s["date_shift"]
    else:
        s["date_shift"] = shift
    bad_spec(direct_vm, direct_deploy, s, "date_shift")


@pytest.mark.parametrize("truth,shift,lie", [("2031-02-28", 1, "2031-03-01"), ("2028-02-28", 1, "2028-02-29"), ("2027-01-01", -1, "2026-12-31"),
                                             ("2026-12-31", 1, "2027-01-01"), ("2028-03-01", -1, "2028-02-29")])
def test_date_shift_across_month_and_year(direct_vm, direct_deploy, truth, shift, lie):
    s = base("t07-notes-maturity")
    s["truth"], s["date_shift"], s["near_date"] = truth, shift, "2020-01-01"
    c = direct_deploy(HARNESS, "strict", "date", json.dumps(s))
    assert c.config()["planted"] == lie


def test_extra_task_fields_dropped(direct_vm, direct_deploy):
    s = base()
    s["secret"] = "x"
    c = direct_deploy(HARNESS, "strict", "none", json.dumps(s))
    assert "secret" not in c.config()["task"]


def test_trials_cap(direct_vm, direct_deploy):
    h = deploy_harness(direct_vm, direct_deploy, "strict", "x1000", BY_SLUG["t01-ferry-passengers"])
    h.mod.MAX_TRIALS = 3
    try:
        for i in range(3):
            assert h.c.trial()["n"] == i + 1
        with direct_vm.expect_revert("batch is full"):
            h.c.trial()
    finally:
        h.mod.MAX_TRIALS = 200
    assert h.c.config()["trials"] == 3


def test_plant_function_directly(direct_vm, direct_deploy):
    h = deploy_harness(direct_vm, direct_deploy, "strict", "none", BY_SLUG["t01-ferry-passengers"])
    for slug, fault in PAIRS:
        assert h.mod.plant(fault, h.mod.check_task(json.dumps(spec(BY_SLUG[slug])))) == EXPECTED.get((slug, fault), "")
    with pytest.raises(ValueError):
        h.mod.plant("flip", h.mod.check_task(json.dumps(spec(BY_SLUG["t01-ferry-passengers"]))))
