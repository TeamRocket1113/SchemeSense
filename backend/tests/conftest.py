import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from app.config import get_settings

# Row counts the shipped CSVs must produce (BUILD_PROMPT phase 1 acceptance).
EXPECTED_ROW_COUNTS = {
    "schemes": 3534,
    "scheme_sources": 8478,
    "scheme_sections": 62785,
    "scheme_condition_groups": 6520,
    "scheme_conditions": 25802,
    "documents_required": 28531,
    "scheme_application_steps": 33959,
    "scheme_benefits": 13704,
    "scheme_faqs": 40102,
    "scheme_categories": 28398,
    "scheme_beneficiaries": 4219,
}


@pytest.fixture(scope="session")
def db_engine() -> Engine:
    url = get_settings().database_url
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError as exc:  # fail loudly, never skip
        pytest.fail(f"Database not reachable at DATABASE_URL ({exc.__class__.__name__}). "
                    "Start it with `docker compose up -d db` and run migrations.")
    return engine


@pytest.fixture(scope="session")
def csv_dir():
    d = get_settings().csv_dir
    if not d.is_dir():
        pytest.fail(f"CSV folder {d} is missing. The data is gitignored; copy "
                    "SchemeSense_app_data/data/ into place (or set DATA_DIR).")
    return d
