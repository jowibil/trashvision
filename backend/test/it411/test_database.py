"""IT411 module: Database (connectivity, schema, constraints, migration state).

Every query here is read-only: SELECT 1, catalog lookups and COUNT(*).
"""

import re
from pathlib import Path

import pytest
from sqlalchemy import text

from config import settings
from database import SessionLocal, engine, get_db

pytestmark = pytest.mark.it411(module="Database", type="Integration")

BACKEND_DIR = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = BACKEND_DIR / "migrations" / "versions"

def _model_tables() -> set[str]:
    """Every table the ORM declares (importing the models registers them)."""
    import database
    import models  # noqa: F401  (import side effect: all models registered)

    return set(database.Base.metadata.tables)


def _revision_graph() -> tuple[dict[str, Path], set[str]]:
    revisions: dict[str, Path] = {}
    parents: set[str] = set()
    for path in MIGRATIONS_DIR.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        match = re.search(
            r"^revision(?:\s*:\s*str)?\s*=\s*['\"]([^'\"]+)['\"]", source, re.M
        )
        if match:
            revisions[match.group(1)] = path
        down = re.search(r"^down_revision[^=]*=\s*(.+)$", source, re.M)
        if down:
            parents.update(re.findall(r"['\"]([0-9a-z]{8,})['\"]", down.group(1)))
    return revisions, parents


def test_database_accepts_a_connection():
    """SCENARIO: The API opens a pooled connection to the PostgreSQL/PostGIS DB.
    INPUT: SELECT 1 on settings.DATABASE_URL
    EXPECTED: the server answers 1 without error.
    """
    with engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar() == 1


def test_postgis_extension_is_installed():
    """SCENARIO: Spatial features (hexbins, area boundaries) need PostGIS.
    INPUT: SELECT extversion FROM pg_extension WHERE extname='postgis'
    EXPECTED: one PostGIS version row is returned.
    """
    with engine.connect() as connection:
        version = connection.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
        ).scalar()
    assert version, "PostGIS extension is not installed"


def test_all_model_tables_exist_in_the_database():
    """SCENARIO: The deployed schema must contain every table the ORM declares.
    INPUT: Base.metadata.tables compared with information_schema.tables
    EXPECTED: no model table is missing from the live database.

    SOLUTION: Apply the pending migration (alembic upgrade head with the
    unpooled DATABASE_URL). Revision d2f4a8c61b70 creates email_verifications,
    so until it is applied every verification-code insert fails and account
    sign-up silently sends no code.
    """
    with engine.connect() as connection:
        present = {
            row[0]
            for row in connection.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public'"
                )
            )
        }
    missing = _model_tables() - present
    assert not missing, f"missing tables: {sorted(missing)}"


def test_users_table_has_the_consent_columns():
    """SCENARIO: Registration records the accepted Terms/Privacy version.
    INPUT: information_schema.columns for users
    EXPECTED: accepted_terms_at and accepted_terms_version both exist.

    SOLUTION: Same pending migration (d2f4a8c61b70) adds both columns; apply
    it before the next deploy, otherwise register_user's INSERT references
    columns the database does not have.
    """
    with engine.connect() as connection:
        columns = {
            row[0]
            for row in connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'users'"
                )
            )
        }
    missing = {"accepted_terms_at", "accepted_terms_version"} - columns
    assert not missing, f"users is missing consent columns: {sorted(missing)}"


def test_stamped_revision_is_a_known_migration():
    """SCENARIO: The live database is stamped with a revision this repo defines.
    INPUT: alembic_version.version_num compared with migrations/versions/*.py
    EXPECTED: the stamped revision exists in a repository revision file.
    """
    with engine.connect() as connection:
        head = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert head, "alembic_version is empty"
    revisions, _ = _revision_graph()
    assert head in revisions, f"stamped revision {head} has no migration file"
    assert len(revisions) >= 20, f"only {len(revisions)} migration revisions found"


def test_database_is_at_the_repository_head_revision():
    """SCENARIO: Deploys must run the whole migration chain, not part of it.
    INPUT: alembic_version.version_num vs the repository's head revision
    EXPECTED: the stamped revision equals the migration no other revises.

    SOLUTION: Run `DATABASE_URL=<unpooled-url> alembic upgrade head` and gate
    the backend deploy on it (railway.toml / CI), so a merged migration can
    never ship while production lags one revision behind.
    """
    with engine.connect() as connection:
        stamped = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    revisions, parents = _revision_graph()
    heads = [revision for revision in revisions if revision not in parents]
    assert len(heads) == 1, f"migration graph has several heads: {heads}"
    assert stamped == heads[0], f"database is stamped {stamped}, repository head is {heads[0]}"


def test_core_tables_hold_expected_data():
    """SCENARIO: The production dataset is present and countable.
    INPUT: COUNT(*) on areas, detections, drone_flight_logs, reports
    EXPECTED: every count is a non-negative integer and areas/detections are non-empty.
    """
    with engine.connect() as connection:
        counts = {
            table: connection.execute(text(f"SELECT count(*) FROM {table}")).scalar()
            for table in ("areas", "detections", "drone_flight_logs", "reports")
        }
    assert all(isinstance(value, int) and value >= 0 for value in counts.values())
    assert counts["areas"] > 0
    assert counts["detections"] > 0


def test_user_email_uniqueness_is_enforced():
    """SCENARIO: Two accounts must never share an email address.
    INPUT: GROUP BY email HAVING count(*) > 1 on users
    EXPECTED: zero duplicate rows.
    """
    with engine.connect() as connection:
        duplicates = connection.execute(
            text("SELECT count(*) FROM (SELECT email FROM users GROUP BY email HAVING count(*) > 1) d")
        ).scalar()
    assert duplicates == 0


def test_report_idempotency_index_exists():
    """SCENARIO: Offline report retries rely on a unique idempotency key.
    INPUT: pg_indexes lookup for ux_reports_client_report_id
    EXPECTED: the unique index created by migration 9d2e4f6a8b0c exists.
    """
    with engine.connect() as connection:
        definition = connection.execute(
            text(
                "SELECT indexdef FROM pg_indexes "
                "WHERE tablename = 'reports' AND indexname = 'ux_reports_client_report_id'"
            )
        ).scalar()
    assert definition and "UNIQUE" in definition.upper()


def test_connection_pool_recycles_idle_sockets():
    """SCENARIO: Neon closes idle connections; the pool must not hand them out.
    INPUT: inspect the engine pool configuration
    EXPECTED: pool_pre_ping is on and pool_recycle is below the 5-minute cutoff.
    """
    assert engine.pool._pre_ping is True
    assert 0 < engine.pool._recycle <= 300
    assert "postgres" in settings.DATABASE_URL


def test_get_db_closes_its_session():
    """SCENARIO: The request-scoped session dependency always releases the session.
    INPUT: consume one get_db() generator to completion
    EXPECTED: exactly one session was created and closed.
    """
    created = []
    original = SessionLocal

    def tracking_factory():
        session = original()
        created.append(session)
        return session

    import database as database_module

    database_module.SessionLocal = tracking_factory
    try:
        generator = get_db()
        next(generator)
        with pytest.raises(StopIteration):
            next(generator)
    finally:
        database_module.SessionLocal = original

    assert len(created) == 1
    assert created[0].get_transaction() is None
