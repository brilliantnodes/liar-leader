#!/usr/bin/env python3
"""Copy library/typed_validator.py's body (BEGIN to END lines) into every contract that
carries the same marker lines, so each contract holds exactly the library code.

    python3 tools/sync_library.py          # write (only where the CODE differs)
    python3 tools/sync_library.py --check  # exit 1 if any copy's code differs

"Code" means the block with comments and docstrings ignored (compared as a Python syntax
tree). After the run, the library's docstrings were clarified; the contracts keep the
exact bytes that ran on Studio, and their code is identical to the library's.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "library" / "typed_validator.py"
BEGIN, END = "# ---- BEGIN typed_validator ----\n", "# ---- END typed_validator ----\n"
TARGETS = [ROOT / "contracts" / "liar_harness.py", ROOT / "contracts" / "example_consumer.py"]


def block(text: str) -> str:
    a, b = text.index(BEGIN), text.index(END)
    return text[a:b + len(END)]


def code_of(text: str) -> str:
    """The syntax tree of a block without docstrings (comments are not in the tree)."""
    import ast
    tree = ast.parse(text)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                and isinstance(body[0].value.value, str):
            node.body = body[1:] or [ast.Pass()]
    return ast.dump(tree)


def same_code(a: str, b: str) -> bool:
    return code_of(a) == code_of(b)


def main() -> int:
    lib = block(LIB.read_text())
    bad = []
    for t in TARGETS:
        if not t.exists():
            continue
        src = t.read_text()
        new = src.replace(block(src), lib)
        if not same_code(block(src), lib):
            bad.append(t.name)
            if "--check" not in sys.argv:
                t.write_text(new)
    if "--check" in sys.argv and bad:
        print("out of sync:", ", ".join(bad))
        return 1
    print("synced" if bad else "in sync", ", ".join(bad))
    return 0


if __name__ == "__main__":
    sys.exit(main())
