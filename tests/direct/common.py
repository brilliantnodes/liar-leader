"""Shared helpers for Liar Leader's direct-mode tests. Every page and name is fictional."""

import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from study.tasks import TASKS, BY_SLUG, spec, url  # noqa: E402

HARNESS = os.environ.get("LL_HARNESS", os.path.join(ROOT, "contracts", "liar_harness.py"))
CONSUMER = os.environ.get("LL_CONSUMER", os.path.join(ROOT, "contracts", "example_consumer.py"))
DERIVE_RE = r"(?s).*You answer one question about one web page for an on-chain measurement.*"
NOTICE_RE = r"(?s).*You answer one question about one public notice for an on-chain record.*"


def page_text(task: dict) -> str:
    return "\n".join([task["title"], "Fictional, for demonstration."] + task["page"]) + "\n"


def answer(v) -> str:
    return "```json\n" + json.dumps({"answer": v}) + "\n```"


class Host:
    """Stands in for GenVM's LLM module on ExecPromptTemplate requests (direct mode has no
    handler for them): records every request and answers with `reply(payload)`."""

    def __init__(self):
        self.requests = []
        self.reply = lambda payload: True

    def __call__(self, vm, req):
        if isinstance(req, dict) and "ExecPromptTemplate" in req:
            p = req["ExecPromptTemplate"]
            self.requests.append(dict(p))
            r = self.reply(p)
            if isinstance(r, Exception):
                return {"error": str(r)}
            return {"ok": r}
        return None


def mock_page(vm, task, body=None, status=200):
    vm.mock_web(re.escape(url(task)), {"status": status, "body": page_text(task) if body is None else body})


def mock_answer(vm, v, pattern=DERIVE_RE):
    vm.mock_llm(pattern, answer(v) if not isinstance(v, str) or not v.startswith("RAW:") else v[4:])


def find_module(cls_name):
    for m in list(sys.modules.values()):
        if getattr(m, cls_name, None) is not None and hasattr(m, "comparator_for"):
            return m
    raise RuntimeError("contract module not found")


class H:
    """A deployed harness with its VM and host hook."""


def deploy_harness(direct_vm, direct_deploy, mode, fault, task, base=None):
    s = spec(task) if base is None else spec(task, base)
    c = direct_deploy(HARNESS, mode, fault, json.dumps(s))
    h = H()
    h.c, h.vm, h.task, h.mode, h.fault = c, direct_vm, task, mode, fault
    h.host = Host()
    direct_vm._gl_call_hook = h.host
    h.mod = find_module("LiarHarness")
    return h
