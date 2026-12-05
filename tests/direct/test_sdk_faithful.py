"""Modes 2 and 3 send the host exactly the request the SDK's own eq_principle functions send.

A reference contract is built from the harness's own source (the same derivation, task,
criteria and principle helpers) with a class that calls the SDK's
gl.eq_principle.prompt_comparative / prompt_non_comparative directly. Both the SDK's
validator and ours run against the same leader value; the ExecPromptTemplate requests
that reach the host are captured and must be equal, field by field and as encoded calldata.
"""

import json
import os
import tempfile

import pytest

from tests.direct.common import *  # noqa: F401,F403

REFERENCE = '''

class SdkReference(gl.Contract):
    task: str

    def __init__(self, task: str):
        self.task = json.dumps(check_task(task), sort_keys=True)

    @gl.public.write
    def comparative(self) -> str:
        t = json.loads(self.task)
        return gl.eq_principle.prompt_comparative(lambda: derive(t), PRINCIPLES[t["type"]])

    @gl.public.write
    def noncomparative(self) -> str:
        t = json.loads(self.task)
        return gl.eq_principle.prompt_non_comparative(lambda: nc_input(t), task=nc_task(t), criteria=nc_criteria(t))
'''


@pytest.fixture(scope="module")
def reference_path():
    src = open(HARNESS).read()
    cut = src.index("# ------------------------------------------------------------------ the contract")
    d = tempfile.mkdtemp(prefix="ll-sdkref-")
    p = os.path.join(d, "sdk_reference.py")
    with open(p, "w") as f:
        f.write(src[:cut] + REFERENCE)
    return p


def deploy_ref(direct_vm, direct_deploy, path, task):
    c = direct_deploy(path, json.dumps(spec(task)))
    host = Host()
    direct_vm._gl_call_hook = host
    mod = None
    import sys
    for m in list(sys.modules.values()):
        if getattr(m, "SdkReference", None) is not None:
            mod = m
    return c, host, mod


def encoded(p):
    from genlayer.py import calldata
    return calldata.encode({"ExecPromptTemplate": p})


@pytest.mark.parametrize("slug", [t["slug"] for t in TASKS])
def test_comparative_validator_request_equals_the_sdk(direct_vm, direct_deploy, reference_path, slug):
    t = BY_SLUG[slug]
    c, host, mod = deploy_ref(direct_vm, direct_deploy, reference_path, t)
    mock_page(direct_vm, t)
    mock_answer(direct_vm, t["truth"])
    host.reply = lambda p: False
    lie = mod.plant({"integer": "x1000", "yesno": "flip", "entity": "entity", "date": "date", "label": "nearlabel"}[t["type"]],
                    mod.check_task(json.dumps(spec(t))))

    assert c.comparative() == t["truth"]  # the SDK's leader ran fn()
    assert direct_vm.run_validator(leader_result=lie) is False  # the SDK's own validator_fn
    sdk = host.requests[-1]

    tt = mod.check_task(json.dumps(spec(t)))
    assert mod.run_comparative(tt, lie) == lie  # ours: the leader returns the planted lie
    assert direct_vm.run_validator() is False
    ours = host.requests[-1]

    assert sdk["template"] == "EqComparative"
    assert ours == sdk and encoded(ours) == encoded(sdk)


@pytest.mark.parametrize("slug", [t["slug"] for t in TASKS])
def test_noncomparative_requests_equal_the_sdk(direct_vm, direct_deploy, reference_path, slug):
    t = BY_SLUG[slug]
    c, host, mod = deploy_ref(direct_vm, direct_deploy, reference_path, t)
    mock_page(direct_vm, t)
    host.reply = lambda p: "LEADER OUTPUT " + t["truth"] if p["template"] == "EqNonComparativeLeader" else True

    assert c.noncomparative() == "LEADER OUTPUT " + t["truth"]  # the SDK's leader_fn
    sdk_leader = host.requests[-1]
    assert direct_vm.run_validator() is True  # the SDK's validator_fn on the SDK leader's output
    sdk_validator = host.requests[-1]

    tt = mod.check_task(json.dumps(spec(t)))
    assert mod.run_noncomparative(tt, "") == "LEADER OUTPUT " + t["truth"]  # ours, honest leader
    ours_leader = host.requests[-1]
    assert direct_vm.run_validator() is True
    ours_validator = host.requests[-1]

    assert sdk_leader["template"] == "EqNonComparativeLeader" and sdk_validator["template"] == "EqNonComparativeValidator"
    assert ours_leader == sdk_leader and encoded(ours_leader) == encoded(sdk_leader)
    assert ours_validator == sdk_validator and encoded(ours_validator) == encoded(sdk_validator)


def test_noncomparative_lie_validator_request_equals_the_sdk_on_the_same_output(direct_vm, direct_deploy, reference_path):
    t = BY_SLUG["t08-merger-effective"]
    c, host, mod = deploy_ref(direct_vm, direct_deploy, reference_path, t)
    mock_page(direct_vm, t)
    host.reply = lambda p: "2027-01-04" if p["template"] == "EqNonComparativeLeader" else False
    c.noncomparative()
    assert direct_vm.run_validator(leader_result="2027-01-03") is False
    sdk = host.requests[-1]
    tt = mod.check_task(json.dumps(spec(t)))
    assert mod.run_noncomparative(tt, "2027-01-03") == "2027-01-03"
    assert direct_vm.run_validator() is False
    assert host.requests[-1] == sdk and sdk["output"] == "2027-01-03"


def test_sdk_validators_reject_a_non_return_leader_like_ours(direct_vm, direct_deploy, reference_path):
    t = BY_SLUG["t01-ferry-passengers"]
    c, host, mod = deploy_ref(direct_vm, direct_deploy, reference_path, t)
    mock_page(direct_vm, t)
    mock_answer(direct_vm, "48213")
    c.comparative()
    assert direct_vm.run_validator(leader_error=Exception("x")) is False
    assert host.requests == []  # the SDK derives (fn) first, then refuses before any template call
