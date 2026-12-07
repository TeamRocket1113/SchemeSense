import importlib.util
import sys

import pytest

from app.config import get_settings
from app.eligibility import EligibilityEngine, load_rulebook


@pytest.fixture(scope="session")
def reference_engine(csv_dir):
    """reference/engine.py imported as-is (never modified), reading the shipped CSVs."""
    path = get_settings().data_dir / "reference" / "engine.py"
    if not path.is_file():
        pytest.fail(f"Reference engine not found at {path}")
    spec = importlib.util.spec_from_file_location("schemesense_reference_engine", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.Engine(str(csv_dir))


@pytest.fixture(scope="session")
def port_engine(db_engine) -> EligibilityEngine:
    """The production engine, loaded from Postgres."""
    return EligibilityEngine(load_rulebook(db_engine))
