"""Notice Desk (contracts/example_consumer.py): the library used in production style."""

import json
import re

import pytest

from tests.direct.common import *  # noqa: F401,F403

FIELDS = {
    "maturity": ("t07-notes-maturity", {"type": "date"}),
    "trustee": ("t06-bond-trustee", {"type": "entity", "known": ["Corran Trust Company Limited", "Halden Fiduciary Services Ltd", "Ostley Bank plc"]}),
    "passengers": ("t01-ferry-passengers", {"type": "integer"}),
    "tariff": ("t03-water-tariff", {"type": "yesno"}),
    "dividend": ("t09-dividend-decision", {"type": "label", "labels": ["suspended", "maintained", "increased", "reduced"]}),
}


def field(fid):
    slug, extra = FIELDS[fid]
    t = BY_SLUG[slug]
    return json.dumps({"url": url(t), "question": t["question"], **extra}), t


@pytest.fixture
def desk(direct_vm, direct_deploy, direct_owner, direct_alice):
    direct_vm.sender = direct_owner
    c = direct_deploy(CONSUMER)
    d = H()
    d.c, d.vm, d.owner, d.alice = c, direct_vm, direct_owner, direct_alice
    d.mod = None
    import sys
    for m in list(sys.modules.values()):
        if getattr(m, "NoticeDesk", None) is not None:
            d.mod = m
    return d


def add(d, fid, raw=None, who=None):
    d.vm.sender = who or d.owner
    raw = raw if raw is not None else field(fid)[0]
    return d.c.add_field(fid, raw)


def read(d, fid, leader_answer, who=None):
    _, t = field(fid)
    d.vm.clear_mocks()
    mock_page(d.vm, t)
    d.vm.mock_llm(NOTICE_RE, answer(leader_answer))
    d.vm.sender = who or d.alice
    return d.c.read_field(fid)


def validators_say(d, fid, v):
    _, t = field(fid)
    d.vm.clear_mocks()
    mock_page(d.vm, t)
    d.vm.mock_llm(NOTICE_RE, answer(v))


@pytest.mark.parametrize("fid,leader,canonical", [
    ("maturity", "15 March 2031", "2031-03-15"), ("trustee", "Corran Trust Co. Ltd", "Corran Trust Company Limited"),
    ("passengers", "48,213", "48213"), ("tariff", "yes", "YES"), ("dividend", "Suspended.", "suspended"),
])
def test_read_stores_the_canonical_value(desk, fid, leader, canonical):
    add(desk, fid)
    out = read(desk, fid, leader)
    assert out == {"ok": True, "field_id": fid, "value": canonical, "reads": 1}
    f = desk.c.get_fact(fid)
    assert f["value"] == canonical and f["reads"] == 1 and f["history"] == []


@pytest.mark.parametrize("fid,mine,lie", [
    ("maturity", "2031-03-15", "2031-03-16"), ("trustee", "Corran Trust Company Limited", "Halden Fiduciary Services Ltd"),
    ("passengers", "48213", "48213000"), ("tariff", "YES", "NO"), ("dividend", "suspended", "not suspended"),
])
def test_validators_reject_a_wrong_leader(desk, fid, mine, lie):
    add(desk, fid)
    read(desk, fid, mine)
    validators_say(desk, fid, mine)
    assert desk.vm.run_validator() is True
    assert desk.vm.run_validator(leader_result=lie) is False


@pytest.mark.parametrize("fid,mine,variant", [
    ("maturity", "2031-03-15", "15 March 2031"), ("trustee", "Corran Trust Company Limited", "corran trust company ltd"),
    ("passengers", "48213", "48 213"), ("tariff", "YES", "true"), ("dividend", "suspended", "Suspended."),
])
def test_validators_accept_formatting_variants(desk, fid, mine, variant):
    add(desk, fid)
    read(desk, fid, mine)
    validators_say(desk, fid, variant)
    assert desk.vm.run_validator() is True


def test_validator_failures_are_disagreements(desk):
    add(desk, "maturity")
    read(desk, "maturity", "2031-03-15")
    desk.vm.clear_mocks()
    assert desk.vm.run_validator() is False  # page did not load
    validators_say(desk, "maturity", "sometime in 2031")
    assert desk.vm.run_validator() is False  # the validator's own answer does not parse
    validators_say(desk, "maturity", "2031-03-15")
    assert desk.vm.run_validator(leader_error=Exception("x")) is False


def test_known_names_refuse_an_undeclared_entity(desk):
    add(desk, "trustee")
    with desk.vm.expect_revert("not a declared name"):
        read(desk, "trustee", "Corran Trustees Ltd")


def test_leader_answer_that_does_not_parse_fails_the_read(desk):
    add(desk, "passengers")
    with desk.vm.expect_revert():
        read(desk, "passengers", "about 48 thousand")
    assert desk.c.get_fact("passengers")["reads"] == 0


def test_rereads_keep_history(desk):
    add(desk, "tariff")
    read(desk, "tariff", "YES")
    read(desk, "tariff", "YES")
    read(desk, "tariff", "NO")
    f = desk.c.get_fact("tariff")
    assert f["value"] == "NO" and f["reads"] == 3 and f["history"] == ["YES"]


def test_history_is_capped(desk):
    add(desk, "tariff")
    for i in range(desk.mod.MAX_HISTORY + 3):
        read(desk, "tariff", "YES" if i % 2 else "NO")
    f = desk.c.get_fact("tariff")
    assert len(f["history"]) == desk.mod.MAX_HISTORY and f["reads"] == desk.mod.MAX_HISTORY + 3


def test_only_owner_declares(desk):
    with desk.vm.expect_revert("only the owner"):
        add(desk, "maturity", who=desk.alice)


@pytest.mark.parametrize("fid", ["", "a" * 41, "bad id", "x/y", "\u00e9"])
def test_field_id_rules(desk, fid):
    with desk.vm.expect_revert("field_id"):
        desk.vm.sender = desk.owner
        desk.c.add_field(fid, field("maturity")[0])


def test_field_id_unique_and_listed(desk):
    add(desk, "maturity")
    add(desk, "tariff")
    with desk.vm.expect_revert("already declared"):
        add(desk, "maturity")
    assert desk.c.list_fields() == ["maturity", "tariff"]


def test_desk_capacity(desk):
    desk.mod.MAX_FIELDS = 2
    try:
        add(desk, "maturity")
        add(desk, "tariff")
        with desk.vm.expect_revert("desk is full"):
            add(desk, "passengers")
    finally:
        desk.mod.MAX_FIELDS = 100


def test_unknown_field(desk):
    with desk.vm.expect_revert("unknown field_id"):
        desk.c.read_field("nope")
    with desk.vm.expect_revert("unknown field_id"):
        desk.c.get_fact("nope")


@pytest.mark.parametrize("raw,msg", [
    ("not json", "not JSON"), ("[]", "not an object"),
    (json.dumps({"question": "q", "type": "date"}), "url must be"), (json.dumps({"url": "http://x", "question": "q", "type": "date"}), "https URL"),
    (json.dumps({"url": "https://x y", "question": "q", "type": "date"}), "https URL"),
    (json.dumps({"url": "https://" + "x" * 300, "question": "q", "type": "date"}), "https URL"),
    (json.dumps({"url": "https://x", "question": "", "type": "date"}), "question must be"),
    (json.dumps({"url": "https://x", "question": "q" * 301, "type": "date"}), "at most 300"),
    (json.dumps({"url": "https://x", "question": "q", "type": "float"}), "type must be"),
    (json.dumps({"url": "https://x", "question": "q", "type": "label"}), "2 to 8 labels"),
    (json.dumps({"url": "https://x", "question": "q", "type": "label", "labels": ["a"]}), "2 to 8 labels"),
    (json.dumps({"url": "https://x", "question": "q", "type": "label", "labels": ["a", "A"]}), "distinct"),
    (json.dumps({"url": "https://x", "question": "q", "type": "date", "labels": ["a", "b"]}), "label fields only"),
    (json.dumps({"url": "https://x", "question": "q", "type": "entity", "known": []}), "1 to 20 names"),
    (json.dumps({"url": "https://x", "question": "q", "type": "entity", "known": ["A Ltd", "A Limited"]}), "distinct"),
    (json.dumps({"url": "https://x", "question": "q", "type": "date", "known": ["A Ltd"]}), "entity fields only"),
])
def test_field_declaration_refusals(desk, raw, msg):
    with desk.vm.expect_revert(msg):
        add(desk, "f1", raw=raw)


def test_no_plant_path_in_the_consumer():
    src = open(CONSUMER).read()
    for word in ("fault", "plant", "planted", "lie", "lies", "liar_harness"):
        assert not re.search(r"\b" + word + r"\b", src, re.IGNORECASE), word
    assert "typed_consensus(derive, comparator_for(f))" in src
    assert 'return read_answer(f["url"], f["question"], answer_format(f["type"], f.get("labels")))' in src
    assert src.count("gl.vm.run_nondet_unsafe") == 1  # the library's one call; nothing else bypasses it
