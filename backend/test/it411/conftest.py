"""Shared fixtures for the IT411 system test suite.

Two execution modes:

  * in-process -- the real FastAPI app from ``main`` with ``get_db`` and the
    auth dependencies overridden, so routing, request schemas, role guards and
    error handling are exercised without touching the database.
  * live       -- read-only HTTP calls against the deployed Railway API
    (override the base URL with ``TV_API_URL``).

Every test carries its IT411 log-sheet fields in the docstring
(SCENARIO / INPUT / EXPECTED / SOLUTION) plus an ``it411`` marker naming the
module and test type. The pytest hooks at the bottom dump those fields and the
real outcome to ``_results.json``, which
``docs/it411/build_test_log_xlsx.py`` turns into the Excel log sheet.
"""

import json
import os
import re
import sys
from pathlib import Path

import pytest

from docx_cases import case_ids_for

HERE = Path(__file__).resolve().parent
BACKEND_DIR = HERE.parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
for _path in (str(BACKEND_DIR), str(PROJECT_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

# The app starts a weekly sweep thread and the temp-file reaper at import
# time. Tests must not spawn either.
os.environ["SWEEP_ENABLED"] = "false"
os.environ["TEMP_CLEANER_ENABLED"] = "false"

LIVE_API = os.environ.get(
    "TV_API_URL", "https://trashvision-api-production-ba07.up.railway.app"
).rstrip("/")
RESULTS_FILE = HERE / "_results.json"

LIVE_TIMEOUT = 60


# ---------------------------------------------------------------------------
# In-process helpers
# ---------------------------------------------------------------------------
class _EmptyQuery:
    """Chainable query stub whose every terminal call returns "no rows"."""

    def __getattr__(self, name):  # filter/order_by/limit/offset/outerjoin/...
        return self._chain

    def _chain(self, *args, **kwargs):
        return self

    def first(self):
        return None

    def one(self):
        return None

    def one_or_none(self):
        return None

    def all(self):
        return []

    def scalar(self):
        return None

    def count(self):
        return 0

    def delete(self, *args, **kwargs):
        return 0


class FakeSession:
    """Minimal SQLAlchemy Session stand-in: empty reads, recorded writes."""

    def __init__(self):
        self.added = []
        self.commits = 0
        self.closed = False

    def query(self, *args, **kwargs):
        return _EmptyQuery()

    def execute(self, *args, **kwargs):
        return _EmptyQuery()

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def refresh(self, obj):
        pass

    def get(self, *args, **kwargs):
        return None

    def close(self):
        self.closed = True


def _make_user(role):
    from types import SimpleNamespace
    import uuid

    return SimpleNamespace(
        user_id=uuid.uuid4(),
        name="IT411 Tester",
        email="it411.tester@example.com",
        role=role,
        is_verified=True,
    )


@pytest.fixture(scope="session")
def app():
    import main

    return main.app


@pytest.fixture
def fake_db():
    return FakeSession()


def _client(app, db, role, monkeypatch):
    """TestClient over the real app with auth + DB dependencies replaced.

    ``role=None`` -> no Authorization header behaviour: authenticated
    dependencies raise 401 and optional ones resolve to anonymous.
    """
    from fastapi import HTTPException
    from fastapi.testclient import TestClient

    from database import get_db
    from dependency import get_current_user, get_optional_user, limiter

    monkeypatch.setattr(limiter, "enabled", False)
    app.dependency_overrides[get_db] = lambda: db

    if role is None:
        def _denied():
            raise HTTPException(
                status_code=401, detail="Could not validate credentials"
            )

        app.dependency_overrides[get_current_user] = _denied
        app.dependency_overrides[get_optional_user] = lambda: None
        user = None
    else:
        user = _make_user(role)
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_optional_user] = lambda: user

    return TestClient(app), user


@pytest.fixture
def anon_client(app, fake_db, monkeypatch):
    client, _ = _client(app, fake_db, None, monkeypatch)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def guest_client(app, fake_db, monkeypatch):
    client, _ = _client(app, fake_db, "guest", monkeypatch)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def community_client(app, fake_db, monkeypatch):
    client, _ = _client(app, fake_db, "community", monkeypatch)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def admin_client(app, fake_db, monkeypatch):
    client, user = _client(app, fake_db, "admin", monkeypatch)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Live helpers
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def http():
    import requests

    session = requests.Session()
    session.headers["Accept"] = "application/json"
    return session


@pytest.fixture(scope="session")
def live_base():
    return LIVE_API


@pytest.fixture(scope="session")
def live_areas(http, live_base):
    response = http.get(f"{live_base}/areas/", timeout=LIVE_TIMEOUT)
    assert response.status_code == 200, response.text[:200]
    return response.json()


@pytest.fixture(scope="session")
def live_primary_area(live_areas):
    assert live_areas, "the deployed system has no drawn areas"
    return live_areas[0]


# ---------------------------------------------------------------------------
# Result collection for the Excel log sheet
# ---------------------------------------------------------------------------
_META: dict[str, dict] = {}
_OUTCOMES: dict[str, dict] = {}
_UNMAPPED: list[str] = []
_FIELD_RE = re.compile(r"^(SCENARIO|INPUT|EXPECTED|SOLUTION):\s*(.*)$")


def _parse_docstring(doc: str | None) -> dict:
    """Turn a test docstring into log-sheet fields.

    Fields start with ``KEY:`` and may wrap onto following lines; inspect
    .cleandoc removes the docstring's common indentation first.
    """
    import inspect

    if not doc:
        return {}
    fields: dict[str, str] = {}
    current = None
    for line in inspect.cleandoc(doc).splitlines():
        match = _FIELD_RE.match(line)
        if match:
            current = match.group(1).lower()
            fields[current] = match.group(2).strip()
        elif current and line.strip():
            fields[current] = (fields[current] + " " + line.strip()).strip()
    return fields


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "it411(module=..., type=...): IT411 log-sheet metadata"
    )


def pytest_collection_modifyitems(config, items):
    for item in items:
        marker = item.get_closest_marker("it411")
        meta = dict(marker.kwargs) if marker else {}
        doc = getattr(getattr(item, "function", None), "__doc__", "")
        meta.update(_parse_docstring(doc))
        meta.setdefault("module", "Unassigned")
        meta.setdefault("type", "Functional")
        case_ids = case_ids_for(item.nodeid)
        if not case_ids:
            _UNMAPPED.append(item.nodeid)
        meta["case_ids"] = case_ids
        _META[item.nodeid] = meta


def pytest_runtest_logreport(report):
    entry = _OUTCOMES.setdefault(report.nodeid, {"status": None, "duration": 0.0})
    entry["duration"] += report.duration
    if report.failed:
        entry["status"] = "ERROR" if report.when != "call" else "FAILED"
        crash = getattr(report.longrepr, "reprcrash", None)
        entry["error"] = (
            crash.message
            if crash is not None
            else str(report.longrepr).strip().splitlines()[-1]
        )[:300]
    elif report.when == "call":
        entry["status"] = "PASSED"
    elif report.skipped and entry["status"] is None:
        entry["status"] = "SKIPPED"
        entry["error"] = str(report.longrepr[2])[:300] if report.longrepr else ""


def pytest_sessionfinish(session, exitstatus):
    rows = []
    for nodeid, meta in _META.items():
        outcome = _OUTCOMES.get(nodeid)
        if outcome is None or outcome["status"] is None:
            continue
        rows.append(
            {
                "nodeid": nodeid,
                "case_ids": meta.get("case_ids", []),
                "module": meta.get("module", "Unassigned"),
                "type": meta.get("type", "Functional"),
                "scenario": meta.get("scenario", ""),
                "case": meta.get("case", ""),
                "input": meta.get("input", ""),
                "expected": meta.get("expected", ""),
                "solution": meta.get("solution", ""),
                "status": outcome["status"],
                "error": outcome.get("error", ""),
                "duration": round(outcome["duration"], 3),
            }
        )
    rows.sort(key=lambda r: (r["module"], r["nodeid"]))
    RESULTS_FILE.write_text(json.dumps(rows, indent=2), encoding="utf-8")

    if _UNMAPPED:
        print(
            "\nWARNING: tests without an IT411 test-case id in docx_cases.py:\n  "
            + "\n  ".join(sorted(_UNMAPPED))
        )
