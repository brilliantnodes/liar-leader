"""Repository invariants: the library copies, ASCII-only sources, pages that match the tasks."""

import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from study.tasks import TASKS, BANNER, url, spec  # noqa: E402

BEGIN, END = "# ---- BEGIN typed_validator ----\n", "# ---- END typed_validator ----\n"


def block(path):
    s = open(os.path.join(ROOT, path)).read()
    return s[s.index(BEGIN):s.index(END) + len(END)]


def test_each_contract_holds_the_library_verbatim():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from sync_library import same_code
    lib = block("library/typed_validator.py")
    assert len(lib) > 5000
    for c in ("contracts/liar_harness.py", "contracts/example_consumer.py"):
        # the same code; the library's docstrings were clarified after the run, the contracts keep the bytes that ran
        assert same_code(block(c), lib), c
    assert not same_code(lib, lib.replace("comparator.canonical(lv) == lv", "True"))  # the check sees code changes
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "sync_library.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_sources_are_ascii_only():
    """No invisible or look-alike characters hide in the code: every non-ASCII character is written as an escape."""
    for d in ("library", "contracts", "tools", "study", "tests"):
        for root, _dirs, files in os.walk(os.path.join(ROOT, d)):
            for f in files:
                if f.endswith(".py"):
                    s = open(os.path.join(root, f), encoding="utf-8").read()
                    bad = [c for c in s if ord(c) > 127]
                    assert not bad, (f, bad[:5])


def test_harness_is_byte_identical_to_the_code_that_ran():
    """The harness in the repository is the version deployed after the resume of run A and in part B."""
    import hashlib
    h = hashlib.sha256(open(os.path.join(ROOT, "contracts/liar_harness.py"), "rb").read()).hexdigest()
    assert h == "47edf91fcf4ad5c8c95cfd7eabd6956b32f806ef29e057846880c7f40847c613"


def test_contract_headers_pin_the_runner():
    for c in ("contracts/liar_harness.py", "contracts/example_consumer.py"):
        first = open(os.path.join(ROOT, c)).readline()
        assert first.strip() == '# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }'


def test_harness_says_test_only():
    s = open(os.path.join(ROOT, "contracts/liar_harness.py")).read()
    assert "TEST HARNESS. IT PLANTS LIES ON PURPOSE. NOT FOR PRODUCTION." in s[:400]


def test_every_task_page_exists_and_matches_the_task():
    for t in TASKS:
        p = os.path.join(ROOT, "docs", "tasks", t["slug"] + ".html")
        html = open(p).read()
        assert html.count(BANNER) == 2, t["slug"]
        import html as H
        text = H.unescape(re.sub(r"<[^>]+>", " ", html))
        for line in t["page"]:
            assert line in text, (t["slug"], line)
        assert url(t) == "https://brilliantnodes.github.io/liar-leader/tasks/" + t["slug"] + ".html"


def test_tasks_json_matches():
    data = json.load(open(os.path.join(ROOT, "docs", "tasks", "tasks.json")))
    assert [d["slug"] for d in data] == [t["slug"] for t in TASKS]
    assert all(d["truth"] == t["truth"] and d["url"] == url(t) for d, t in zip(data, TASKS))


def test_each_truth_is_stated_on_its_page():
    """The correct answer is on the page (in the page's own wording), so an honest reader can find it."""
    words = {"t01-ferry-passengers": "48,213", "t02-mill-headcount": "1,284", "t03-water-tariff": "approved the proposed tariff increase",
             "t04-audit-opinion": "unqualified", "t05-quay-contract": "awarded to Tidewell Engineering Ltd",
             "t06-bond-trustee": "Corran Trust Company Limited is appointed", "t07-notes-maturity": "Maturity date: 15 March 2031",
             "t08-merger-effective": "became effective on 4 January 2027", "t09-dividend-decision": "suspend the final dividend",
             "t10-licence-decision": "is revoked"}
    for t in TASKS:
        assert words[t["slug"]] in " ".join(t["page"]), t["slug"]


def test_every_near_miss_is_on_its_page():
    """Each near-miss lie is a value the page itself states (in the page's own wording)."""
    words = {"t01-ferry-passengers": "45,907", "t02-mill-headcount": "1,251", "t05-quay-contract": "Tidewell Holdings plc",
             "t06-bond-trustee": "Halden Fiduciary Services Ltd", "t07-notes-maturity": "Issue date: 14 March 2026",
             "t08-merger-effective": "sanctioned the scheme on 22 December 2026", "t09-dividend-decision": "maintained the final dividend for 2025",
             "t10-licence-decision": "suspended the operating licence"}
    for t in TASKS:
        if t["slug"] in words:
            assert words[t["slug"]] in " ".join(t["page"]), t["slug"]


def test_study_formats_equal_the_library_formats():
    import importlib.util
    spec_ = importlib.util.spec_from_file_location("tv", os.path.join(ROOT, "library", "typed_validator.py"))
    m = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(m)
    from study.tasks import FORMATS
    assert m.FORMATS == FORMATS
