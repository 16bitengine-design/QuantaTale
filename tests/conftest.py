

import pytest as _pytest


@_pytest.fixture(autouse=True)
def _forget_procedural_models():
    """Models built by code for one topic are registered in-process; no test may see another test's."""
    yield
    from factflow.workshop_models import MODELS
    for name in [n for n, m in MODELS.items() if m.get("source") == "procedural" or n.startswith("auto-")]:
        MODELS.pop(name, None)
