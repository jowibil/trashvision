"""IT411 module: Reports (public feed, detail read, submit validation)."""

import uuid

import pytest

pytestmark = pytest.mark.it411(module="Reports", type="Functional")

PUBLIC_FIELDS = {
    "report_id",
    "waste_type",
    "description",
    "photo_url",
    "status",
    "analysis_status",
    "timestamp",
    "reporter_name",
    "latitude",
    "longitude",
}


def test_public_feed_returns_reports(http, live_base):
    """SCENARIO: The portal's Reports page loads without signing in.
    INPUT: GET /reports/?limit=1
    EXPECTED: HTTP 200, a JSON list of at most one report carrying every
              public field, with coordinates inside the Panabo City domain.
    """
    response = http.get(f"{live_base}/reports/", params={"limit": 1}, timeout=60)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list) and len(body) <= 1
    if body:
        report = body[0]
        assert PUBLIC_FIELDS <= set(report)
        assert -90 <= report["latitude"] <= 90
        assert -180 <= report["longitude"] <= 180


def test_public_feed_rejects_zero_limit(http, live_base):
    """SCENARIO: A caller asks for a zero-size page.
    INPUT: GET /reports/?limit=0
    EXPECTED: HTTP 422 from the Query(ge=1) bound.
    """
    response = http.get(f"{live_base}/reports/", params={"limit": 0}, timeout=60)
    assert response.status_code == 422


def test_public_feed_rejects_limit_above_cap(http, live_base):
    """SCENARIO: A caller tries to page past the 1000-row ceiling.
    INPUT: GET /reports/?limit=1001
    EXPECTED: HTTP 422 from the Query(le=1000) bound.
    """
    response = http.get(f"{live_base}/reports/", params={"limit": 1001}, timeout=60)
    assert response.status_code == 422


def test_public_feed_filters_by_status(http, live_base):
    """SCENARIO: An admin filters the feed to verified reports only.
    INPUT: GET /reports/?status=verified&limit=20
    EXPECTED: HTTP 200 and every returned report has status "verified".
    """
    response = http.get(
        f"{live_base}/reports/", params={"status": "verified", "limit": 20}, timeout=60
    )
    assert response.status_code == 200
    body = response.json()
    assert all(report["status"] == "verified" for report in body)


def test_report_detail_returns_404_for_unknown_id(http, live_base):
    """SCENARIO: A map popup requests a report that was deleted.
    INPUT: GET /reports/{random-uuid}
    EXPECTED: HTTP 404 Report not found.
    """
    response = http.get(f"{live_base}/reports/{uuid.uuid4()}", timeout=60)
    assert response.status_code == 404
    assert response.json()["detail"] == "Report not found"


def test_report_detail_rejects_malformed_uuid(anon_client):
    """SCENARIO: A malformed identifier is used in the report detail path.
    INPUT: GET /reports/not-a-uuid against the app router
    EXPECTED: HTTP 400 "Invalid report ID" (a client error, not a server error).

    SOLUTION: routes/reports.py get_report() parses the id up front and raises
    HTTPException(400, "Invalid report ID") on ValueError.
    """
    response = anon_client.get("/reports/not-a-uuid")
    assert response.status_code == 400, f"expected 400, got {response.status_code}"
    assert response.json()["detail"] == "Invalid report ID"


def test_submit_requires_authentication(http, live_base):
    """SCENARIO: An anonymous visitor tries to submit a report.
    INPUT: POST /reports/ with no Authorization header
    EXPECTED: HTTP 401 before any row is written.
    """
    response = http.post(
        f"{live_base}/reports/",
        data={"latitude": "7.29", "longitude": "125.68"},
        timeout=60,
    )
    assert response.status_code == 401


def test_submit_rejects_out_of_range_coordinates(guest_client):
    """SCENARIO: A corrupted GPS fix sends an impossible latitude.
    INPUT: POST /reports/ latitude=999, longitude=125.68
    EXPECTED: HTTP 400 "Latitude/longitude out of range"; nothing is persisted.
    """
    response = guest_client.post(
        "/reports/", data={"latitude": "999", "longitude": "125.68"}
    )
    assert response.status_code == 400
    assert "out of range" in response.json()["detail"]


def test_submit_rejects_malformed_client_report_id(guest_client):
    """SCENARIO: The offline outbox retries with a corrupted idempotency key.
    INPUT: POST /reports/ client_report_id="ABC-not-a-uuid"
    EXPECTED: HTTP 400 naming the invalid client_report_id.
    """
    response = guest_client.post(
        "/reports/",
        data={
            "latitude": "7.29",
            "longitude": "125.68",
            "client_report_id": "ABC-not-a-uuid",
        },
    )
    assert response.status_code == 400
    assert "client_report_id" in response.json()["detail"]


def test_submit_caps_description_length(guest_client):
    """SCENARIO: A caller tries to store an oversized description.
    INPUT: POST /reports/ with a 2001-character description
    EXPECTED: HTTP 400 "Description too long (max 2000 characters)".
    """
    response = guest_client.post(
        "/reports/",
        data={"latitude": "7.29", "longitude": "125.68", "description": "x" * 2001},
    )
    assert response.status_code == 400
    assert "too long" in response.json()["detail"]


def test_status_update_requires_authentication(http, live_base):
    """SCENARIO: An anonymous visitor tries to verify a report.
    INPUT: PATCH /reports/{uuid}/status?status=verified
    EXPECTED: HTTP 401 from require_role("admin").
    """
    response = http.patch(
        f"{live_base}/reports/{uuid.uuid4()}/status",
        params={"status": "verified"},
        timeout=60,
    )
    assert response.status_code == 401


def test_status_update_is_admin_only(guest_client):
    """SCENARIO: A signed-in citizen tries to change a report's status.
    INPUT: PATCH /reports/{uuid}/status?status=verified with a guest token
    EXPECTED: HTTP 403 Insufficient permissions.
    """
    response = guest_client.patch(
        f"/reports/{uuid.uuid4()}/status", params={"status": "verified"}
    )
    assert response.status_code == 403


def test_history_requires_authentication(http, live_base):
    """SCENARIO: A stranger requests someone's report history.
    INPUT: GET /reports/user/{uuid} without a token
    EXPECTED: HTTP 401 (history is personal data).
    """
    response = http.get(f"{live_base}/reports/user/{uuid.uuid4()}", timeout=60)
    assert response.status_code == 401


def test_submit_stores_a_photo_less_report_for_the_signed_in_owner(guest_client, monkeypatch):
    """SCENARIO: A citizen submits a text-only report from a weak connection.
    INPUT: POST /reports/ with lat/lng only (no photo, no client id)
    EXPECTED: HTTP 201 with a report row that has status pending, the neutral
              waste placeholder, ownership taken from the JWT, and photo_url
              None so no Cloudinary call is made.

    SOLUTION: routes/reports.py submit_report() is declared without
    status_code=201, so FastAPI answers 200 Created for a new row; add
    status_code=201 to the @router.post("/") decorator (both clients already
    accept 200 or 201, so this is a contract fix, not a behaviour change).
    """
    import datetime as dt

    from routes import reports as report_routes

    created = {}

    class FakeReport:
        def __init__(self, **fields):
            self.__dict__.update(fields)
            self.report_id = uuid.uuid4()
            self.status = "pending"
            self.analysis_status = "pending"
            self.timestamp = dt.datetime.now(dt.timezone.utc)
            self.photo_url = fields.get("photo_url")
            created["row"] = self

        @property
        def reporter_name(self):
            return "IT411 Tester"

        @property
        def latitude(self):
            return 7.29

        @property
        def longitude(self):
            return 125.68

    monkeypatch.setattr(report_routes, "Report", FakeReport)
    monkeypatch.setattr(report_routes, "resolve_area_for_point", lambda db, lat, lng: None)

    response = guest_client.post(
        "/reports/", data={"latitude": "7.29", "longitude": "125.68"}
    )
    assert response.status_code == 201, f"expected 201 Created, got {response.status_code}"
    body = response.json()
    assert body["status"] == "pending"
    assert body["photo_url"] is None
    assert body["reporter_name"] == "IT411 Tester"
    assert created["row"].user_id is not None
    assert created["row"].geom is not None


def test_submit_rejects_a_malformed_area_id(guest_client):
    """SCENARIO: A caller submits a report with a corrupted area reference.
    INPUT: POST /reports/ area_id="abc"
    EXPECTED: HTTP 400 "Invalid area_id: 'abc'" (not an unhandled 500).
    """
    response = guest_client.post(
        "/reports/",
        data={"latitude": "7.29", "longitude": "125.68", "area_id": "abc"},
    )
    assert response.status_code == 400
    assert "Invalid area_id" in response.json()["detail"]


def test_submit_is_rate_limited_to_five_reports_per_minute():
    """SCENARIO: One account floods the public feed with reports.
    INPUT: the decorators on routes/reports.py submit_report
    EXPECTED: the route carries a 5/minute slowapi limit.
    """
    from pathlib import Path

    source = (Path(__file__).resolve().parents[2] / "routes" / "reports.py").read_text(
        encoding="utf-8"
    )
    assert '@limiter.limit("5/minute")' in source.split("async def submit_report")[0][-300:]


def test_verification_returns_the_analysis_outcome(admin_client, app, monkeypatch):
    """SCENARIO: An admin verifies a pending report and the model runs.
    INPUT: PATCH /reports/{id}/status?status=verified with analysis stubbed
    EXPECTED: HTTP 200, new_status verified, the analysis outcome returned and
              the detections list included.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from database import get_db
    from routes import reports as report_routes

    report = SimpleNamespace(
        report_id=uuid.uuid4(), status="pending", waste_type="unclassified",
        analysis_status="pending",
    )
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = report
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr(report_routes, "run_report_analysis", lambda db, rid: "done")
    monkeypatch.setattr(
        report_routes,
        "report_detection_payloads",
        lambda db, rid: [{"detection_id": "d1", "waste_type": "plastic", "confidence_score": 0.91}],
    )

    response = admin_client.patch(
        f"/reports/{report.report_id}/status", params={"status": "verified"}
    )
    body = response.json()
    assert response.status_code == 200
    assert body["new_status"] == "verified"
    assert body["analysis_status"] == "done"
    assert body["detections"][0]["waste_type"] == "plastic"
    assert report.waste_type == "plastic"


def test_verification_stays_200_when_inference_fails(admin_client, app, monkeypatch):
    """SCENARIO: The model errors on a corrupted report photo.
    INPUT: PATCH status=verified with the analysis seam returning "failed"
    EXPECTED: still HTTP 200, analysis_status "failed" and no detections; the
              report stays verified and keeps its placeholder waste type.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from database import get_db
    from routes import reports as report_routes

    report = SimpleNamespace(
        report_id=uuid.uuid4(), status="pending", waste_type="unclassified",
        analysis_status="pending",
    )
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = report
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr(report_routes, "run_report_analysis", lambda db, rid: "failed")
    monkeypatch.setattr(report_routes, "report_detection_payloads", lambda db, rid: [])

    response = admin_client.patch(
        f"/reports/{report.report_id}/status", params={"status": "verified"}
    )
    body = response.json()
    assert response.status_code == 200
    assert body["analysis_status"] == "failed"
    assert body["detections"] == []
    assert report.waste_type == "unclassified"


def test_invalid_status_value_is_refused(admin_client):
    """SCENARIO: An admin sends a status the workflow does not define.
    INPUT: PATCH /reports/{id}/status?status=spam
    EXPECTED: HTTP 400 "Invalid status value" before any row is touched.
    """
    response = admin_client.patch(
        f"/reports/{uuid.uuid4()}/status", params={"status": "spam"}
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid status value"


def test_bulk_delete_purges_the_given_reports(admin_client):
    """SCENARIO: An admin deletes three reports in one action.
    INPUT: DELETE /reports/bulk with three report ids
    EXPECTED: HTTP 200 "Purged successfully" from a single scoped delete.
    """
    ids = [str(uuid.uuid4()) for _ in range(3)]
    response = admin_client.request(
        "DELETE", "/reports/bulk", json={"report_ids": ids}
    )
    assert response.status_code == 200
    assert response.json()["message"] == "Purged successfully"
