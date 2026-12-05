#!/usr/bin/env python3
"""Copy library/typed_validator.py's body (BEGIN to END lines) into every contract that
carries the same marker lines, so each contract holds exactly the library code.

    python3 tools/sync_library.py          # write
    python3 tools/sync_library.py --check  # exit 1 if any copy differs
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


def main() -> int:
    lib = block(LIB.read_text())
    bad = []
    for t in TARGETS:
        if not t.exists():
            continue
        src = t.read_text()
        new = src.replace(block(src), lib)
        if new != src:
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
