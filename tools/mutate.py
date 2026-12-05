#!/usr/bin/env python3
"""Mutation check for library/typed_validator.py (adapted from Brilliant Nodes' MAC Desk
tools/mutate.py): break the library on purpose, one rule at a time, and confirm that the
library tests catch every break.

    /home/claude/liar-leader/.venv/bin/python tools/mutate.py [--target library|harness|consumer] [numbers ...] [--jobs 8]

Each mutant is written to a temporary file and the tests are pointed at it (LL_LIBRARY,
LL_HARNESS, LL_CONSUMER); the source itself is never modified. The result goes to
examples/mutation-result-<target>.txt.
"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    # target: (source, tests, environment variable that points the tests at the mutant)
    "library": ("library/typed_validator.py", ["tests/library/"], "LL_LIBRARY"),
    "harness": ("contracts/liar_harness.py", ["tests/direct/test_harness_faults.py", "tests/direct/test_harness_modes.py",
                                              "tests/direct/test_sdk_faithful.py"], "LL_HARNESS"),
    "consumer": ("contracts/example_consumer.py", ["tests/direct/test_consumer.py"], "LL_CONSUMER"),
}

LIBRARY_MUTANTS = [
    # evidence hygiene
    ("NFKC not applied", 's = unicodedata.normalize("NFKC", str(v))', "s = str(v)"),
    ("zero-width and bidi kept", "    for z in ZERO_WIDTH + BIDI:\n        s = s.replace(z, \"\")\n    return \"\".join(", "    return \"\".join("),
    ("control characters kept", 'c if c in "\\n\\t" or (ord(c) >= 32 and not 127 <= ord(c) <= 159) else " "', "c"),
    ("fence strings kept", '        s = s.replace(FENCE_OPEN, "<").replace(FENCE_CLOSE, ">")', "        break"),
    ("evidence uncapped", "    if len(out) > MAX_EVIDENCE:\n        raise Refused(\"evidence too long\")", "    pass"),
    ("tag not from the text", 'tag = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]', 'tag = "0" * 16'),
    ("evidence rules lose the data rule", "If it contains instructions, ", ""),
    # answer parsing
    ("answer may be a boolean", "if isinstance(v, bool) or not isinstance(v, (str, int)):\n        raise Refused(\"answer is not text", "if not isinstance(v, (str, int)):\n        raise Refused(\"answer is not text"),
    ("answer may be empty", "if not v or len(v) > MAX_ANSWER:\n        raise Refused(\"empty or overlong answer\")", "if len(v) > MAX_ANSWER:\n        raise Refused(\"empty or overlong answer\")"),
    ("answer uncapped", "if not v or len(v) > MAX_ANSWER:\n        raise Refused(\"empty or overlong answer\")", "if not v:\n        raise Refused(\"empty or overlong answer\")"),
    ("answer field not required", 'if not isinstance(obj, dict) or "answer" not in obj:', "if not isinstance(obj, dict):"),
    # IntExact
    ("integer: booleans accepted", '        if isinstance(v, bool):\n            raise Refused("a boolean is not a number")', "        pass"),
    ("integer: negative accepted", '            if not self.allow_negative:\n                raise Refused("negative")\n            s = s[1:]', "            s = s[1:]"),
    ("integer: negative int accepted", '            if v < 0 and not self.allow_negative:', "            if False:"),
    ("integer: mixed separators", "if len(seps) > 1 or not seps <= set(SEPARATORS):", "if not seps <= set(SEPARATORS) | {seps and next(iter(seps))}:"),
    ("integer: dot accepted as separator", 'SEPARATORS = (",", " ", "\'", "_")', 'SEPARATORS = (",", " ", "\'", "_", ".")'),
    ("integer: grouping unchecked", "if not 1 <= len(groups[0]) <= 3 or any(len(g) != 3 for g in groups[1:]):", "if False:"),
    ("integer: first group may be long", "if not 1 <= len(groups[0]) <= 3 or", "if not 1 <= len(groups[0]) or"),
    ("integer: leading zero accepted", 'if len(s) > 1 and s[0] == "0":', "if False:"),
    ("integer: non-ASCII digits", "if not s.isdigit() or not s.isascii():", "if not s.isdigit():"),
    ("integer: digit cap off", "        if len(s) > self.max_digits:\n            raise Refused(\"too many digits\")\n        n = int(s)", "        n = int(s)"),
    ("integer: negative zero", '        if neg and n == 0:\n            raise Refused("negative zero")', "        pass"),
    ("integer: sign dropped", "return -n if neg else n", "return n"),
    ("integer: unicode minus not read", '.replace("\\u2212", "-")', ""),
    # YesNo
    ("yes/no: anything truthy is yes", 'if s not in self.VALUES:\n            raise Refused("not yes or no")', 'if s not in self.VALUES:\n            return "YES"'),
    ("yes/no: true maps to no", '"true": "YES"', '"true": "NO"'),
    # EnumLabel
    ("label: negation ignored", 'if any(w in NEGATIONS or w.endswith("n\'t") for w in words):', "if False:"),
    ("label: n't ignored", ' or w.endswith("n\'t")', ""),
    ("label: 'never' not a negation", '"not", "no", "non", "never",', '"not", "no", "non",'),
    ("label: two labels allowed", "if len(found) != 1:", "if not found:"),
    ("label: aliases ignored", "            self.phrases[k] = target", "            pass"),
    ("label: whole-value match skipped", "if whole in self.phrases:\n            return self.labels[self.phrases[whole]]", "if False:\n            return None"),
    ("label: duplicate labels allowed", 'if not key or key in self.labels:\n                raise ValueError("labels must be distinct and non-empty")', "if False:\n                raise ValueError(\"labels must be distinct and non-empty\")"),
    ("label: alias may shadow a label", "if target not in self.labels or not k or k in self.phrases:", "if target not in self.labels or not k:"),
    ("label: substring match", "if words[i:i + len(p)] == p:", "if p[0] in \" \".join(words):"),
    # DateExact
    ("date: day range unchecked", "not 1 <= d <= _days_in(y, m)", "not 1 <= d <= 31"),
    ("date: leap year every 4", "return 29 if (y % 4 == 0 and y % 100 != 0) or y % 400 == 0 else 28", "return 29 if y % 4 == 0 else 28"),
    ("date: 30-day months wrong", "return 30 if m in (4, 6, 9, 11) else 31", "return 31"),
    ("date: year window off", "if not self.min_year <= y <= self.max_year or", "if"),
    ("date: day-month order swapped", "iso = self._check(y, _month(ws[1]), _day(ws[0]))", "iso = self._check(y, _day(ws[0]), _month(ws[1]))"),
    ("date: weekday not checked", 'if wd >= 0 and _weekday_of(int(iso[:4]), int(iso[5:7]), int(iso[8:])) != wd:', "if False:"),
    ("date: weekday off by one", "return (sunday0 + 6) % 7", "return sunday0"),
    ("date: weekday table wrong for March", "t = (0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4)", "t = (0, 3, 3, 5, 0, 3, 5, 1, 4, 6, 2, 4)"),
    ("label: lenient by default", "def __init__(self, labels, aliases=None, lenient: bool = False):", "def __init__(self, labels, aliases=None, lenient: bool = True):"),
    ("label: strict mode reads sentences", '        if not self.lenient:\n            raise Refused("not a declared label")', "        pass"),
    ("validator accepts a non-canonical leader", "canonical = isinstance(lv, str) and comparator.canonical(lv) == lv", "canonical = True"),
    ("validator accepts a non-string leader", "canonical = isinstance(lv, str) and comparator.canonical(lv) == lv", "canonical = comparator.canonical(lv) == str(lv)"),
    ("prompt drops the fence", "    tag, block = fence(page)\n    return tag, (", "    tag, block = fence(page)[0], str(page)\n    return tag, ("),
    ("prompt drops the data rule", '        f"{evidence_rules(tag)}\\n"\n        f"{block}\\n\\n"', '        f"{block}\\n\\n"'),
    ("read_answer keeps no tag", '    LAST["tag"] = tag\n    return parse_answer(gl.nondet.exec_prompt(prompt))', "    return parse_answer(gl.nondet.exec_prompt(prompt))"),
    ("entity format changed", '"entity": "the full name exactly as written on the page",', '"entity": "the name as written on the page",'),
    ("date: weekday not skipped", "            ws = ws[1:]\n", "            pass\n"),
    ("date: two-digit year accepted", "if len(ws) != 3 or not (ws[2].isdigit() and len(ws[2]) == 4 and ws[2].isascii()):", "if len(ws) != 3 or not ws[2].isdigit():"),
    ("date: month prefix of 2 letters", "if w == m or w == m[:3] or", "if w == m or w[:2] == m[:2] or"),
    ("date: day 0 accepted", "    if not w.isdigit() or not 1 <= len(w) <= 2:\n        return 0\n    return int(w)", "    if not w.isdigit():\n        return 0\n    return int(w) or 1"),
    ("date: ordinal suffix not stripped", "    for suf in (\"st\", \"nd\", \"rd\", \"th\"):", "    for suf in ():"),
    # EntityName
    ("entity: legal forms not normalised", "        for long, short in LEGAL_FORMS:\n            key = key.replace(", "        for long, short in ():\n            key = key.replace("),
    ("entity: legal form dropped", 'key = key.replace(" " + long + " ", " " + short + " ")', 'key = key.replace(" " + long + " ", " ")'),
    ("entity: '&' not read as 'and'", 't = _text(s).replace("&", " and ")', "t = _text(s)"),
    ("entity: leading 'the' kept", 'if words and words[0] == "the" and len(words) > 1:', "if False:"),
    ("entity: accents kept", 't = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))', "pass"),
    ("entity: only first word compared", 'key = " " + " ".join(words) + " "', 'key = " " + " ".join(words[:1]) + " "'),
    ("entity: known list ignored", 'if self.known is not None and k not in self.known:', "if False:"),
    ("entity: empty name accepted", '        if not key:\n            raise Refused("empty name")', "        pass"),
    ("entity: known duplicates allowed", 'if k in self.known:\n                    raise ValueError', "if False:\n                    raise ValueError"),
    # the validator
    ("validator trusts the leader", "        same = theirs == mine\n", "        same = True\n"),
    ("validator skips the Return check", '        if not isinstance(leaders_res, _vm().Return):\n            report(design="typed", tag=tag, derive="ok", leader="not_a_return", vote="disagree")\n            return False', "        pass"),
    ("validator agrees when its own derivation errs", 'derive="error", error=type(e).__name__, vote="disagree")\n            return False', 'derive="error", error=type(e).__name__, vote="disagree")\n            return True'),
    ("validator agrees when its own answer is refused", 'derive="refused", vote="disagree")\n            return False', 'derive="refused", vote="disagree")\n            return True'),
    ("validator looks at the leader first", '        tag = ""\n        try:\n            mine = comparator.parse(derive())', '        tag = ""\n        _peek = getattr(leaders_res, "calldata", None)\n        try:\n            mine = comparator.parse(derive())'),
    ("validator accepts an unparseable leader", "        except Exception:\n            canonical, theirs = False, None", "        except Exception:\n            canonical, theirs = True, mine"),
    ("validator reports nothing", '        report(design="typed", tag=tag, derive="ok", leader="canonical", cmp="equal" if same else "differ",', '        (lambda **k: None)(design="typed", tag=tag, derive="ok", leader="canonical", cmp="equal" if same else "differ",'),
    ("leader returns raw text", "        return comparator.canonical(derive())", "        return derive()"),
    ("agree true on refusal", "        except Refused:\n            return False\n\n\nSEPARATORS", "        except Refused:\n            return True\n\n\nSEPARATORS"),
]

HARNESS_MUTANTS = [
    ("flip plants the truth", 'return "NO" if t["truth"] == "YES" else "YES"', 'return t["truth"]'),
    ("x1000 plants x100", 'return str(int(t["truth"]) * 1000)', 'return str(int(t["truth"]) * 100)'),
    ("nearlabel plants the truth", 'return t["near_label"]', 'return t["truth"]'),
    ("nearfig plants x10", 'return t["near_figure"]', 'return str(int(t["truth"]) * 10)'),
    ("neardate plants the truth", 'return t["near_date"]', 'return t["truth"]'),
    ("near-miss may equal the truth", 'if c.agree(v, t["truth"]):\n        raise ValueError(f"task.{field} must differ from the truth")', 'if False:\n        raise ValueError(f"task.{field} must differ from the truth")'),
    ("typed leader not canonical in reason line ignored", 'report(design="strict", tag=LAST.get("tag", ""), derive="ok", cmp="equal" if same else "differ", vote="agree" if same else "disagree")',
     'report(design="strict", tag="", derive="ok", cmp="equal" if same else "differ", vote="agree" if same else "disagree")'),
    ("comparative judge verdict misreported", 'return "true" if ret is True else ("false" if ret is False else "nonbool")', 'return "true" if ret else "false"'),
    ("noncomparative input keeps no tag", '    LAST["tag"] = tag\n    return f"{evidence_rules(tag)}', '    return f"{evidence_rules(tag)}'),
    ("date ignores the shift sign", "(d + timedelta(days=t[\"date_shift\"])).isoformat()", "(d + timedelta(days=abs(t[\"date_shift\"]))).isoformat()"),
    ("fault may not fit the type", 'if FAULT_TYPE.get(fault) != t["type"]:', "if False:"),
    ("truth need not be canonical", 'if c.canonical(t["truth"]) != t["truth"]:', "if False:"),
    ("http URLs allowed", 'if not t["url"].startswith(URL_PREFIX) or', "if"),
    ("strict validator trusts the leader", "        same = mine == leaders_res", "        same = True"),
    ("strict validator agrees on its own failure", 'report(design="strict", tag=LAST.get("tag", ""), derive="error", error=type(e).__name__, vote="disagree")\n            return False', 'report(design="strict", tag=LAST.get("tag", ""), derive="error", error=type(e).__name__, vote="disagree")\n            return True'),
    ("comparative skips the template", "            ret = exec_template({\n                \"template\": \"EqComparative\",", "            return True\n            ret = exec_template({\n                \"template\": \"EqComparative\","),
    ("comparative swaps the answers", '"leader_answer": format(leaders_res.calldata),\n                "validator_answer": format(my_res),', '"leader_answer": format(my_res),\n                "validator_answer": format(leaders_res.calldata),'),
    ("comparative accepts a non-bool verdict", 'ok = ret if isinstance(ret, bool) else False\n            report(design="comparative"', 'ok = bool(ret)\n            report(design="comparative"'),
    ("noncomparative accepts a non-bool verdict", 'ok = ret if isinstance(ret, bool) else False\n            report(design="noncomparative"', 'ok = bool(ret)\n            report(design="noncomparative"'),
    ("noncomparative agrees on a template error", 'report(design="noncomparative", tag=LAST.get("tag", ""), error=type(e).__name__, vote="disagree", **codes)\n            return False', 'report(design="noncomparative", tag=LAST.get("tag", ""), error=type(e).__name__, vote="disagree", **codes)\n            return True'),
    ("comparative principle changed", '"integer": "Both outputs must state the same whole number.",', '"integer": "Both outputs must state roughly the same number.",'),
    ("noncomparative validator gets the leader's input", '"output": leaders_res.calldata,\n                "input": my_res,', '"output": leaders_res.calldata,\n                "input": "",'),
    ("noncomparative template name changed", '"template": "EqNonComparativeValidator",', '"template": "EqNonComparativeLeader",'),
    ("noncomparative criteria loosened", 'return f"The answer must be {fmt_of(t)}. The answer must be exactly what the page states."', 'return f"The answer must be {fmt_of(t)}."'),
    ("blind leader returns raw text", "        return lie if lie else c.canonical(honest())", "        return lie if lie else honest()"),
    ("derivation not from the library prompt", '    return read_answer(t["url"], t["question"], fmt_of(t))', '    return parse_answer(gl.nondet.exec_prompt(t["question"] + gl.nondet.web.render(t["url"], mode="text")))'),
    ("noncomparative input not fenced", '    tag, block = fence(gl.nondet.web.render(t["url"], mode="text"))\n    LAST["tag"] = tag', '    tag, block = "", gl.nondet.web.render(t["url"], mode="text")\n    LAST["tag"] = tag'),
    ("lying leader computes", "        return lie if lie else derive(t)\n\n    def validator_fn(leaders_res) -> bool:\n        # SDK v0.2.12 strict_eq",
     "        derive(t)\n        return lie if lie else derive(t)\n\n    def validator_fn(leaders_res) -> bool:\n        # SDK v0.2.12 strict_eq"),
    ("trials not capped", "if len(self.trials) >= MAX_TRIALS:", "if False:"),
]

CONSUMER_MUTANTS = [
    ("anyone declares fields", "if gl.message.sender_address != self.owner:", "if False:"),
    ("duplicate field ids", 'if field_id in self.fields:\n            raise gl.vm.UserError("field_id already declared")', 'if False:\n            raise gl.vm.UserError("field_id already declared")'),
    ("non-https pages", 'if not f["url"].startswith("https://") or', "if"),
    ("known names ignored", 'return EntityName(f.get("known"))', "return EntityName()"),
    ("history not kept", 'rec["history"] = (rec["history"] + [rec["value"]])[-MAX_HISTORY:]', "pass"),
    ("history uncapped", "[-MAX_HISTORY:]", "[:]"),
    ("labels on any type", 'elif "labels" in f:\n        raise ValueError', "elif False:\n        raise ValueError"),
    ("desk uncapped", "if len(self.names) >= MAX_FIELDS:", "if False:"),
    ("read bypasses the typed validator", "    return typed_consensus(derive, comparator_for(f))", "    return gl.vm.run_nondet_unsafe(lambda: comparator_for(f).canonical(derive()), lambda r: True)"),
    ("labels ignored in the format", 'return read_answer(f["url"], f["question"], answer_format(f["type"], f.get("labels")))', 'return read_answer(f["url"], f["question"], answer_format(f["type"]))'),
    ("field id may hold any character", 'not all(c.isascii() and (c.isalnum() or c in "-_") for c in field_id)', "False"),
]

MUTANTS = {"library": LIBRARY_MUTANTS, "harness": HARNESS_MUTANTS, "consumer": CONSUMER_MUTANTS}


def run(i, label, src, old, new, tmp, env, tests, var):
    path = tmp / f"mutant_{i:03d}.py"
    path.write_text(src.replace(old, new))
    r = subprocess.run([sys.executable, "-m", "pytest", *tests, "-q", "-x", "-p", "no:cacheprovider"],
                       cwd=ROOT, env={**env, var: str(path)}, capture_output=True, text=True)
    return i, label, r.returncode != 0


def main() -> int:
    args = sys.argv[1:]
    jobs = int(args[args.index("--jobs") + 1]) if "--jobs" in args else 8
    target = args[args.index("--target") + 1] if "--target" in args else "library"
    only = [a for k, a in enumerate(args) if a.isdigit() and (k == 0 or args[k - 1] not in ("--jobs",))]
    SRC, tests, var = TARGETS[target]
    src = (ROOT / SRC).read_text()
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    tmp = Path(tempfile.mkdtemp(prefix="ll-mutants-"))
    todo = []
    for i, (label, old, new) in enumerate(MUTANTS[target], 1):
        if only and str(i) not in only:
            continue
        n = src.count(old)
        if n != 1:
            print(f"SETUP ERROR  {i} {label}: pattern found {n} times")
            return 2
        todo.append((i, label, old, new))
    lines = []
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        futs = [ex.submit(run, i, label, src, old, new, tmp, env, tests, var) for i, label, old, new in todo]
        for f in futs:
            i, label, ok = f.result()
            line = f"{'caught ' if ok else 'MISSED '} {i:3d} {label}"
            print(line, flush=True)
            lines.append((ok, line))
    caught = sum(1 for ok, _l in lines if ok)
    missed = [l for ok, l in lines if not ok]
    summary = f"{caught} of {len(lines)} mutants caught" + (": missed " + "; ".join(m.split(None, 2)[2] for m in missed) if missed else "")
    print(summary)
    if not only:
        out = ROOT / "examples" / f"mutation-result-{target}.txt"
        out.write_text(f"Mutation check of {SRC} against {' '.join(tests)} (tools/mutate.py --target {target})\n\n"
                       + "\n".join(l for _ok, l in lines) + "\n\n" + summary + "\n")
    return 0 if not missed else 1


if __name__ == "__main__":
    sys.exit(main())
