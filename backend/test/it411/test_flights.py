"""IT411 module: Flights (flight logs, upload contract, Stage A clustering)."""

import uuid
from datetime import date

import pytest

pytestmark = pytest.mark.it411(module="Flights", type="Functional")


def test_flight_list_requires_authentication(http, live_base):
    """SCENARIO: An anonymous visitor requests the drone flight log.
    INPUT: GET /flights/ without a token
    EXPECTED: HTTP 401 (flight logs are internal operations data).
    """
    response = http.get(f"{live_base}/flights/", timeout=60)
    assert response.status_code == 401


def test_flight_list_returns_logs(guest_client):
    """SCENARIO: A signed-in guest opens the flight log list.
    INPUT: GET /flights/ with a guest token against an empty table
    EXPECTED: HTTP 200 and an empty JSON list (no error, no rows).
    """
    response = guest_client.get("/flights/")
    assert response.status_code == 200
    assert response.json() == []


def test_flight_detail_rejects_malformed_uuid(guest_client):
    """SCENARIO: A malformed flight id reaches the detail route.
    INPUT: GET /flights/not-a-uuid
    EXPECTED: HTTP 400 Invalid flight UUID format.
    """
    response = guest_client.get("/flights/not-a-uuid")
    assert response.status_code == 400
    assert "Invalid flight UUID" in response.json()["detail"]


def test_flight_detail_returns_404_for_unknown_flight(guest_client):
    """SCENARIO: A stale link points at a flight that no longer exists.
    INPUT: GET /flights/{random-uuid}
    EXPECTED: HTTP 404 Flight not found.
    """
    response = guest_client.get(f"/flights/{uuid.uuid4()}")
    assert response.status_code == 404


def test_flight_detail_reports_pipeline_stats(guest_client, app, monkeypatch):
    """SCENARIO: The upload result page reloads and asks what happened to a flight.
    INPUT: GET /flights/{uuid} where the flight has 3 images (2 done, 1 pending)
           and 7 detections
    EXPECTED: HTTP 200 with flight_details plus stats.images_total=3,
              images_done=2, images_pending=1, detections_total=7.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from database import get_db

    flight_id = uuid.uuid4()
    flight = SimpleNamespace(
        flight_id=flight_id,
        flight_date=date(2026, 11, 3),
        pilot_name="Pilot A",
        area_covered=None,
        notes=None,
        area_id=None,
        images=[],
    )
    counts = SimpleNamespace(
        images_total=3,
        images_done=2,
        images_pending=1,
        images_skipped=0,
        images_failed=0,
        last_capture_at=None,
    )
    db = MagicMock()
    flight_query = MagicMock()
    flight_query.filter.return_value.first.return_value = flight
    counts_query = MagicMock()
    counts_query.filter.return_value.one.return_value = counts
    detections_query = MagicMock()
    detections_query.filter.return_value.scalar.return_value = 7
    db.query.side_effect = [flight_query, counts_query, detections_query]

    app.dependency_overrides[get_db] = lambda: db
    response = guest_client.get(f"/flights/{flight_id}?include_images=false")
    stats = response.json()["stats"]
    assert response.status_code == 200
    assert stats["images_total"] == 3
    assert stats["images_done"] == 2
    assert stats["images_pending"] == 1
    assert stats["detections_total"] == 7


def test_flight_creation_is_admin_only(guest_client):
    """SCENARIO: A citizen tries to create a drone flight log.
    INPUT: POST /flights/ with a guest token and a valid body
    EXPECTED: HTTP 403 Insufficient permissions.
    """
    response = guest_client.post(
        "/flights/",
        json={"flight_date": "2026-11-03", "pilot_name": "Pilot A"},
    )
    assert response.status_code == 403


def test_upload_batch_requires_authentication(http, live_base):
    """SCENARIO: An anonymous caller tries to push drone frames.
    INPUT: POST /flights/upload-batch without a token
    EXPECTED: HTTP 401 before any file is written or flight row created.
    """
    response = http.post(
        f"{live_base}/flights/upload-batch",
        data={"flight_date": "2026-11-03", "pilot_name": "Pilot A", "notes": "n"},
        files={"files": ("frame.jpg", b"\xff\xd8\xff", "image/jpeg")},
        timeout=60,
    )
    assert response.status_code == 401


def test_upload_batch_requires_files(admin_client):
    """SCENARIO: The upload form posts metadata but no frames.
    INPUT: POST /flights/upload-batch with form fields only
    EXPECTED: HTTP 422 (files is a required multipart field).
    """
    response = admin_client.post(
        "/flights/upload-batch",
        data={"flight_date": "2026-11-03", "pilot_name": "Pilot A", "notes": "n"},
    )
    assert response.status_code == 422


def test_upload_cap_error_shape_is_renderable():
    """SCENARIO: An over-cap upload must return a machine-readable rejection.
    INPUT: _cap_error("too_many_files", ...) with limit=250, received=300
    EXPECTED: HTTP 413 whose detail carries error, limit and received.
    """
    from routes import flights

    error = flights._cap_error(
        "too_many_files", "too many frames", limit=250, received=300
    )
    assert error.status_code == 413
    assert error.detail == {
        "error": "too_many_files",
        "message": "too many frames",
        "limit": 250,
        "received": 300,
    }


def test_stage_a_clustering_singletons_frames_without_gps():
    """SCENARIO: A batch mixes geotagged and EXIF-less frames.
    INPUT: three frames, one without GPS
    EXPECTED: the EXIF-less frame becomes its own singleton cluster and every
              frame appears exactly once across the clusters.
    """
    from routes import flights

    frames = [
        {"id": "a", "lat": 7.30, "lng": 125.68},
        {"id": "b", "lat": 7.3000001, "lng": 125.6800001},
        {"id": "c", "lat": None, "lng": None},
    ]
    clusters = flights._cluster_frames(frames)
    members = [m["id"] for cluster in clusters for m in cluster["members"]]
    assert sorted(members) == ["a", "b", "c"]
    singletons = [
        cluster for cluster in clusters
        if cluster["member_count"] == 1 and cluster["members"][0]["id"] == "c"
    ]
    assert singletons and singletons[0]["cluster_id"].startswith("nogps_")


def test_admin_records_a_flight(fake_db):
    """SCENARIO: An admin records a completed drone flight.
    INPUT: routes.flights.create_flight() with area, date and notes (handler
           called directly so no production row is written)
    EXPECTED: one DroneFlightLog row is added with the submitted values and
              the area id parsed to a UUID, then committed.
    """
    import uuid as _uuid

    from routes import flights
    from routes.helper.utils import FlightCreate

    class Admin:
        user_id = _uuid.uuid4()
        role = "admin"

    area_id = _uuid.uuid4()
    flight = flights.create_flight(
        data=FlightCreate(
            flight_date=date(2026, 11, 3),
            pilot_name="Pilot A",
            area_covered="White Sand",
            notes="Morning survey",
            area_id=str(area_id),
        ),
        db=fake_db,
        _admin=Admin(),
    )
    assert flight.area_id == area_id
    assert flight.pilot_name == "Pilot A"
    assert flight.notes == "Morning survey"
    assert fake_db.added and fake_db.added[0] is flight
    assert fake_db.commits == 1


def test_admin_deletes_a_flight(admin_client, app):
    """SCENARIO: An admin removes a flight that was logged by mistake.
    INPUT: DELETE /flights/{uuid} with an admin token
    EXPECTED: HTTP 200 "Flight log deleted" and the row delete is committed.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from database import get_db

    flight = SimpleNamespace(flight_id=uuid.uuid4())
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = flight
    app.dependency_overrides[get_db] = lambda: db
    response = admin_client.delete(f"/flights/{flight.flight_id}")
    assert response.status_code == 200
    assert response.json()["message"] == "Flight log deleted"
    db.delete.assert_called_once_with(flight)
    db.commit.assert_called_once()


def test_batch_upload_pipeline_extracts_frames_and_clusters_them():
    """SCENARIO: An admin uploads a batch of geotagged drone frames.
    INPUT: two JPEGs with EXIF GPS 2 m apart through _extract_frames_sync
    EXPECTED: both frames are read with their GPS fix and image bytes, and
              Stage A groups the neighbouring frames into one cluster.
    """
    import io

    import piexif
    from PIL import Image
    from starlette.datastructures import UploadFile

    from routes import flights

    def rational(value: float):
        degrees = int(value)
        minutes = int((value - degrees) * 60)
        seconds = round(((value - degrees) * 60 - minutes) * 60 * 10000)
        return ((degrees, 1), (minutes, 1), (seconds, 10000))

    def geotagged_jpeg(lat: float, lng: float) -> bytes:
        exif = {
            "GPS": {
                piexif.GPSIFD.GPSLatitudeRef: b"N",
                piexif.GPSIFD.GPSLatitude: rational(lat),
                piexif.GPSIFD.GPSLongitudeRef: b"E",
                piexif.GPSIFD.GPSLongitude: rational(lng),
            }
        }
        buffer = io.BytesIO()
        Image.new("RGB", (16, 16), (30, 30, 30)).save(
            buffer, "JPEG", exif=piexif.dump(exif)
        )
        return buffer.getvalue()

    uploads = [
        UploadFile(filename="a.jpg", file=io.BytesIO(geotagged_jpeg(7.30, 125.68))),
        UploadFile(filename="b.jpg", file=io.BytesIO(geotagged_jpeg(7.300008, 125.680008))),
    ]
    frames, total_bytes = flights._extract_frames_sync(uploads)
    try:
        assert total_bytes > 0
        assert len(frames) == 2
        assert all(frame["lat"] is not None for frame in frames)
        assert abs(frames[0]["lat"] - 7.30) < 0.001
        assert all(frame["temp_path"] and frame["content_hash"] for frame in frames)

        clusters = flights._cluster_frames(frames)
        assert len(clusters) == 1
        assert clusters[0]["member_count"] == 2
    finally:
        import os

        for frame in frames:
            if os.path.exists(frame["temp_path"]):
                os.remove(frame["temp_path"])
