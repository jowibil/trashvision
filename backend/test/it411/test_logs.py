"""IT411 module: Logs (trash log aggregates, dashboard summary)."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.it411(module="Logs", type="Functional")


def test_trash_log_list_is_public(http, live_base):
    """SCENARIO: The admin TrashLogs page loads without signing in.
    INPUT: GET /logs/
    EXPECTED: HTTP 200 with a list of aggregated trash-log rows.
    """
    response = http.get(f"{live_base}/logs/", timeout=60)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    if body:
        assert {"log_id", "waste_type", "detection_count", "report_count", "area_id"} <= set(body[0])


def test_dashboard_summary_contract(http, live_base):
    """SCENARIO: The dashboard asks for every headline metric in one call.
    INPUT: GET /logs/summary
    EXPECTED: HTTP 200 with total_detections, most_frequent_type,
              most_affected_area, weekly_trends, area_cci, waste_composition
              and hotspot_zones.
    """
    response = http.get(f"{live_base}/logs/summary", timeout=60)
    assert response.status_code == 200
    body = response.json()
    assert {
        "total_detections",
        "most_frequent_type",
        "most_affected_area",
        "weekly_trends",
        "area_cci",
        "waste_composition",
        "hotspot_zones",
    } <= set(body)
    assert isinstance(body["total_detections"], int)
    assert isinstance(body["hotspot_zones"], list)


def test_summary_weekly_trends_has_seven_days(http, live_base):
    """SCENARIO: The mobile home screen renders a Mon-Sun activity chart.
    INPUT: GET /logs/summary -> weekly_trends
    EXPECTED: exactly 7 non-negative integers.
    """
    trends = http.get(f"{live_base}/logs/summary", timeout=60).json()["weekly_trends"]
    assert len(trends) == 7
    assert all(isinstance(value, int) and value >= 0 for value in trends)


def test_summary_composition_sums_to_one_hundred(http, live_base):
    """SCENARIO: The composition donut must add up to a full circle.
    INPUT: GET /logs/summary -> waste_composition percentages
    EXPECTED: the percentages sum to 100.0 (+-0.5 for rounding).
    """
    body = http.get(f"{live_base}/logs/summary", timeout=60).json()
    if body["total_detections"] == 0:
        pytest.skip("no detections to compose")
    total = sum(item["percentage"] for item in body["waste_composition"])
    assert abs(total - 100.0) <= 0.5


def test_summary_area_cci_window_is_reported(http, live_base):
    """SCENARIO: The density panel needs the window its numbers describe.
    INPUT: GET /logs/summary -> area_cci
    EXPECTED: a window with year, month, label and latest_survey_date, plus
              per-area rows sorted densest first with a numeric or null CCI.
    """
    body = http.get(f"{live_base}/logs/summary", timeout=60).json()
    snapshot = body["area_cci"]
    if snapshot.get("window") is None:
        pytest.skip("no survey window in the deployed dataset")
    assert {"year", "month", "label", "latest_survey_date"} <= set(snapshot["window"])
    for area in snapshot["areas"]:
        assert area["cci"] is None or area["cci"] >= 0


def test_logs_by_area_returns_only_that_area(http, live_base, live_areas):
    """SCENARIO: An operator filters the trash log to one sector.
    INPUT: GET /logs/{area_id} for the first deployed area
    EXPECTED: HTTP 200 and every row belongs to that area.
    """
    area_id = live_areas[0]["area_id"]
    response = http.get(f"{live_base}/logs/{area_id}", timeout=60)
    assert response.status_code == 200
    assert all(str(row["area_id"]) == area_id for row in response.json())


def test_logs_by_area_rejects_malformed_uuid(anon_client):
    """SCENARIO: A malformed area id is used in the trash-log path.
    INPUT: GET /logs/not-a-uuid against the app router
    EXPECTED: HTTP 400 "Invalid area ID" (a client error, not a server error).

    SOLUTION: routes/logs.py parses area ids through _parse_area_uuid(), which
    raises HTTPException(400, "Invalid area ID") on ValueError, in both
    get_trash_logs() and get_logs_by_area().
    """
    response = anon_client.get("/logs/not-a-uuid")
    assert response.status_code == 400, f"expected 400, got {response.status_code}"
    assert response.json()["detail"] == "Invalid area ID"


def test_update_trash_logs_creates_a_row_for_a_new_group():
    """SCENARIO: Stage B finishes a flight and the log rollup runs.
    INPUT: 3 plastic detections and 1 verified plastic report for one area
    EXPECTED: one new TrashLog is added with detection_count=3,
              report_count=1, and the transaction is committed.
    """
    from unittest.mock import MagicMock

    from models.trash_log import TrashLog
    from services.log_service import update_trash_logs

    area_id = uuid.uuid4()
    start = datetime(2026, 11, 1, tzinfo=timezone.utc)
    end = start + timedelta(hours=3)

    det_row = MagicMock(waste_type="plastic", area_id=area_id, det_count=3,
                        oldest_det=start, newest_det=end)
    rep_row = MagicMock(waste_type="plastic", area_id=area_id, rep_count=1,
                        oldest_rep=start, newest_rep=end)

    detection_query = MagicMock()
    detection_query.group_by.return_value.all.return_value = [det_row]
    report_query = MagicMock()
    report_query.filter.return_value.group_by.return_value.all.return_value = [rep_row]
    log_query = MagicMock()
    log_query.filter.return_value.first.return_value = None

    db = MagicMock()
    db.query.side_effect = [detection_query, report_query, log_query]

    update_trash_logs(db)

    db.add.assert_called_once()
    created = db.add.call_args[0][0]
    assert isinstance(created, TrashLog)
    assert created.detection_count == 3
    assert created.report_count == 1
    assert created.period_start == start
    assert created.period_end == end
    db.commit.assert_called_once()


def test_update_trash_logs_updates_an_existing_row():
    """SCENARIO: The rollup runs again for a group that already has a log row.
    INPUT: an existing TrashLog for (plastic, area) and 5 fresh detections
    EXPECTED: the existing row is updated in place (no duplicate insert).
    """
    from unittest.mock import MagicMock

    from services.log_service import update_trash_logs

    area_id = uuid.uuid4()
    now = datetime(2026, 11, 20, tzinfo=timezone.utc)
    det_row = MagicMock(waste_type="plastic", area_id=area_id, det_count=5,
                        oldest_det=now, newest_det=now)

    detection_query = MagicMock()
    detection_query.group_by.return_value.all.return_value = [det_row]
    report_query = MagicMock()
    report_query.filter.return_value.group_by.return_value.all.return_value = []
    existing = MagicMock()
    log_query = MagicMock()
    log_query.filter.return_value.first.return_value = existing

    db = MagicMock()
    db.query.side_effect = [detection_query, report_query, log_query]

    update_trash_logs(db)

    assert existing.detection_count == 5
    assert existing.report_count == 0
    db.add.assert_not_called()
    db.commit.assert_called_once()


def test_trash_log_excel_export_is_wired_to_the_xlsx_library():
    """SCENARIO: An admin exports the trash log to a spreadsheet.
    INPUT: the TrashLogs page and its export service
    EXPECTED: the page calls exportTrashLogsExcel, which lazily imports the
              xlsx library and writes a TrashVision_TrashLogs_<date>.xlsx file.
    """
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    page = (root / "web" / "src" / "pages" / "TrashLogs.tsx").read_text(encoding="utf-8")
    exporter = (root / "web" / "src" / "services" / "exportTrashLogsExcel.ts").read_text(
        encoding="utf-8"
    )
    assert "exportTrashLogsExcel" in page
    assert 'await import("xlsx")' in exporter
    assert "TrashVision_TrashLogs_" in exporter
    assert "writeFile" in exporter or "download" in exporter
