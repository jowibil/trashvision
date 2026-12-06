"""IT411 module: Insights (CCI severity, alert copy, acknowledge guard)."""

import uuid

import pytest

pytestmark = pytest.mark.it411(module="Insights", type="Integration")

VALID_SEVERITIES = {"Low", "Medium", "High", "Critical"}


def test_active_insights_contract(http, live_base):
    """SCENARIO: The dashboard banner and mobile alert card load alerts.
    INPUT: GET /insights/
    EXPECTED: HTTP 200 with an alerts list and a digest key (null when none).
    """
    response = http.get(f"{live_base}/insights/", timeout=60)
    assert response.status_code == 200
    body = response.json()
    assert "alerts" in body and "digest" in body
    assert isinstance(body["alerts"], list)


def test_alert_payload_fields_and_severity(http, live_base):
    """SCENARIO: An alert row must be renderable and use the map's severity scale.
    INPUT: GET /insights/ -> alerts
    EXPECTED: each alert carries insight_id, area_name, severity in
              {Low, Medium, High, Critical} and a message ending in a period.
    """
    alerts = http.get(f"{live_base}/insights/", timeout=60).json()["alerts"]
    for alert in alerts:
        assert {"insight_id", "area_id", "area_name", "severity", "detection_count", "message"} <= set(alert)
        assert alert["severity"] in VALID_SEVERITIES
        assert alert["message"].endswith(".")


def test_severity_bands_follow_the_cci_scale():
    """SCENARIO: Alert severity must be the same ruler as the map's CCI chip.
    INPUT: CCI values 0, 2, 5, 10, 20, 20.1
    EXPECTED: Low, Low, Low, Medium, High, Critical.
    """
    from services.insights_service import severity_from_cci

    assert severity_from_cci(0) == "Low"
    assert severity_from_cci(2) == "Low"
    assert severity_from_cci(5) == "Low"
    assert severity_from_cci(10) == "Medium"
    assert severity_from_cci(20) == "High"
    assert severity_from_cci(20.1) == "Critical"


def test_area_without_boundary_is_never_critical():
    """SCENARIO: An area has detections but no drawn boundary (no denominator).
    INPUT: severity_from_cci(None)
    EXPECTED: "Low" -- no density can be claimed without an area size.
    """
    from services.insights_service import severity_from_cci

    assert severity_from_cci(None) == "Low"


def test_alert_message_covers_the_documented_edge_cases():
    """SCENARIO: The templated alert copy must never invent facts.
    INPUT: zero detections; a High area with CCI and top type; a +25% change
    EXPECTED: zero says "0 detections"; a normal alert prints the CCI, the top
              type share and the signed monthly change, and recommends a sweep.
    """
    from services.insights_service import build_alert_message

    empty = build_alert_message("White Sand", "Low", 0, None, None, None, None)
    assert "0 detections" in empty

    full = build_alert_message(
        "Cagangohan", "Critical", 76, 21.53, "plastic", 92.1, 25.0
    )
    assert "Cagangohan is now Critical" in full
    assert "CCI 21.53" in full
    assert "mostly plastic (92.1%)" in full
    assert "+25% vs last month" in full
    assert "cleanup sweep is recommended" in full


def test_previous_month_rolls_over_the_year():
    """SCENARIO: A January digest compares against the previous December.
    INPUT: _previous_month(2027, 1) and _previous_month(2026, 11)
    EXPECTED: (2026, 12) and (2026, 10).
    """
    from services.insights_service import _previous_month

    assert _previous_month(2027, 1) == (2026, 12)
    assert _previous_month(2026, 11) == (2026, 10)


def test_acknowledge_requires_authentication(http, live_base):
    """SCENARIO: An anonymous visitor tries to dismiss an alert.
    INPUT: POST /insights/{uuid}/acknowledge without a token
    EXPECTED: HTTP 401.
    """
    response = http.post(
        f"{live_base}/insights/{uuid.uuid4()}/acknowledge", timeout=60
    )
    assert response.status_code == 401


def test_acknowledge_is_admin_only(guest_client):
    """SCENARIO: A citizen tries to dismiss a city-wide alert.
    INPUT: POST /insights/{uuid}/acknowledge with a guest token
    EXPECTED: HTTP 403 Insufficient permissions.
    """
    response = guest_client.post(f"/insights/{uuid.uuid4()}/acknowledge")
    assert response.status_code == 403


def test_acknowledge_rejects_malformed_uuid(admin_client):
    """SCENARIO: A malformed insight id reaches the acknowledge route.
    INPUT: POST /insights/not-a-uuid/acknowledge as admin
    EXPECTED: HTTP 400 Invalid insight UUID format.
    """
    response = admin_client.post("/insights/not-a-uuid/acknowledge")
    assert response.status_code == 400
    assert "Invalid insight UUID" in response.json()["detail"]


def test_acknowledge_returns_404_for_unknown_insight(admin_client):
    """SCENARIO: An admin dismisses an alert that another admin already purged.
    INPUT: POST /insights/{random-uuid}/acknowledge as admin
    EXPECTED: HTTP 404 Insight not found.
    """
    response = admin_client.post(f"/insights/{uuid.uuid4()}/acknowledge")
    assert response.status_code == 404


def test_admin_acknowledges_an_active_insight(admin_client, app):
    """SCENARIO: An admin dismisses a city-wide alert after dispatching a sweep.
    INPUT: POST /insights/{uuid}/acknowledge where the row is still active
    EXPECTED: HTTP 200 {status: acknowledged}, acknowledged_at stamped and the
              row kept (audit trail), then committed.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from database import get_db

    insight = SimpleNamespace(acknowledged_at=None, acknowledged_by=None)
    db = MagicMock()
    db.get.return_value = insight
    app.dependency_overrides[get_db] = lambda: db
    insight_id = uuid.uuid4()
    response = admin_client.post(f"/insights/{insight_id}/acknowledge")
    assert response.status_code == 200
    assert response.json()["status"] == "acknowledged"
    assert insight.acknowledged_at is not None
    db.commit.assert_called_once()


def test_weekly_sweep_is_scheduled_and_guarded_by_the_env_flag():
    """SCENARIO: The background sweep must run exactly once per deployment.
    INPUT: insights_service sweep constants and main.py's start guard
    EXPECTED: a 7-day interval and a SWEEP_ENABLED guard around the thread.
    """
    from pathlib import Path

    from services import insights_service

    assert insights_service.SWEEP_INTERVAL_SECONDS == 7 * 24 * 60 * 60
    assert callable(insights_service.evaluate_all_areas)
    main_source = (Path(__file__).resolve().parents[2] / "main.py").read_text(
        encoding="utf-8"
    )
    assert "SWEEP_ENABLED" in main_source
