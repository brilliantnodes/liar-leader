"""Load library/typed_validator.py (or the file named by LL_LIBRARY, for mutation runs)."""

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATH = os.environ.get("LL_LIBRARY", os.path.join(ROOT, "library", "typed_validator.py"))


def _load():
    spec = importlib.util.spec_from_file_location("typed_validator_under_test", PATH)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


LIB = _load()


@pytest.fixture
def lib():
    return LIB
