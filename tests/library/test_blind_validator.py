"""blind_validator / blind_consensus with a stand-in for gl.vm (the real one is exercised in
the direct-mode consumer tests)."""

import dataclasses

import pytest

from tests.library.conftest import LIB as L


@dataclasses.dataclass
class Return:
    calldata: object


@dataclasses.dataclass
class UserError:
    message: str


class VM:
    Return = Return

    def __init__(self):
        self.calls = []

    def run_nondet_unsafe(self, leader_fn, validator_fn):
        res = leader_fn()
        self.calls.append(validator_fn)
        return res


@pytest.fixture
def vm(monkeypatch):
    v = VM()
    monkeypatch.setattr(L, "_vm", lambda: v)
    return v


def test_validator_derives_first_and_blind(vm):
    order = []

    def derive():
        order.append("derive")
        return "48,213"

    class Spy(Return):
        @property
        def calldata(self):
            order.append("looked at leader")
            return "48213"

        @calldata.setter
        def calldata(self, v):
            pass

    v = L.blind_validator(derive, L.IntExact())
    assert v(Spy("x")) is True
    assert order == ["derive", "looked at leader"]


@pytest.mark.parametrize("leader,mine,ok", [
    ("48213", "48,213", True), ("48213000", "48213", False), ("x", "48213", False), ("48213", "x", False), ("1284", "1284", True),
])
def test_validator_int(vm, leader, mine, ok):
    assert L.blind_validator(lambda: mine, L.IntExact())(Return(leader)) is ok


def test_validator_rejects_non_return(vm):
    assert L.blind_validator(lambda: "YES", L.YesNo())(UserError("boom")) is False
    assert L.blind_validator(lambda: "YES", L.YesNo())("YES") is False


def test_validator_rejects_anything_but_a_return_even_with_calldata(vm):
    class LooksLikeReturn:
        calldata = "YES"
    assert L.blind_validator(lambda: "YES", L.YesNo())(LooksLikeReturn()) is False


def test_validator_rejects_when_derivation_fails(vm):
    def bad():
        raise RuntimeError("render failed")
    assert L.blind_validator(bad, L.YesNo())(Return("YES")) is False

    def refused():
        raise L.Refused("no JSON")
    assert L.blind_validator(refused, L.YesNo())(Return("YES")) is False


def test_validator_rejects_odd_leader_values(vm):
    v = L.blind_validator(lambda: "2031-03-15", L.DateExact())
    for odd in (None, 20310315, ["2031-03-15"], {"a": 1}, True, "2031-03-16", "15/03/2031"):
        assert v(Return(odd)) is False
    assert v(Return("15 March 2031")) is True


def test_validator_label_negation(vm):
    v = L.blind_validator(lambda: "suspended", L.EnumLabel(["suspended", "maintained"]))
    assert v(Return("not suspended")) is False and v(Return("Suspended")) is True


def test_validator_entity(vm):
    v = L.blind_validator(lambda: "Tidewell Engineering Limited", L.EntityName())
    assert v(Return("Tidewell Engineering Ltd")) is True and v(Return("Tidewell Holdings plc")) is False


def test_consensus_leader_returns_canonical(vm):
    assert L.blind_consensus(lambda: "1,284", L.IntExact()) == "1284"
    assert L.blind_consensus(lambda: "15 March 2031", L.DateExact()) == "2031-03-15"
    assert L.blind_consensus(lambda: "yes", L.YesNo()) == "YES"
    assert L.blind_consensus(lambda: "The dividend was suspended", L.EnumLabel(["suspended", "maintained"])) == "suspended"
    validator = vm.calls[0]
    assert validator(Return("1284")) is True and validator(Return("1284000")) is False


def test_consensus_leader_refusal_propagates(vm):
    with pytest.raises(L.Refused):
        L.blind_consensus(lambda: "not a number", L.IntExact())
