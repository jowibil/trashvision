"""IT411 module: Detections (paged log reads, filtering, admin guards)."""

import uuid

import pytest

pytestmark = pytest.mark.it411(module="Detections", type="Functional")


def test_paged_read_returns_envelope(http, live_base):
    """SCENARIO: The TrashLogs table requests one page of detections.
    INPUT: GET /detections/?limit=5
    EXPECTED: HTTP 200 with items, total, limit, offset and pages; at most 5 items.
    """
    response = http.get(f"{live_base}/detections/", params={"limit": 5}, timeout=90)
    assert response.status_code == 200
    body = response.json()
    assert {"items", "total", "limit", "offset", "pages"} <= set(body)
    assert len(body["items"]) <= 5
    assert body["total"] >= len(body["items"])
    assert body["pages"] >= 1


def test_paged_item_carries_map_metadata(http, live_base):
    """SCENARIO: The map drawer needs coordinates and box geometry per detection.
    INPUT: GET /detections/?limit=1
    EXPECTED: the item exposes latitude, longitude, confidence and bounding boxes.
    """
    response = http.get(f"{live_base}/detections/", params={"limit": 1}, timeout=90)
    assert response.status_code == 200
    items = response.json()["items"]
    if not items:
        pytest.skip("deployed dataset currently holds no detections")
    item = items[0]
    assert {"detection_id", "waste_type", "latitude", "longitude", "confidence_score",
            "bounding_boxes", "image_url"} <= set(item)
    assert isinstance(item["bounding_boxes"], list)


def test_page_size_bounds_are_enforced(http, live_base):
    """SCENARIO: A caller requests an illegal page size.
    INPUT: GET /detections/?limit=0 then limit=1001
    EXPECTED: HTTP 422 for both requests.
    """
    assert http.get(f"{live_base}/detections/", params={"limit": 0}, timeout=60).status_code == 422
    assert http.get(f"{live_base}/detections/", params={"limit": 1001}, timeout=60).status_code == 422


def test_waste_type_filter(http, live_base):
    """SCENARIO: An operator filters the log to plastic only.
    INPUT: GET /detections/?waste_type=plastic&limit=10
    EXPECTED: HTTP 200 and every item has waste_type "plastic".
    """
    response = http.get(
        f"{live_base}/detections/", params={"waste_type": "plastic", "limit": 10}, timeout=90
    )
    assert response.status_code == 200
    items = response.json()["items"]
    assert all(item["waste_type"] == "plastic" for item in items)


def test_typo_tolerant_search(http, live_base):
    """SCENARIO: A user types "plastik" (one typo) into the log search box.
    INPUT: GET /detections/?q=plastik&limit=5
    EXPECTED: HTTP 200 with plastic detections instead of an empty page.
    """
    response = http.get(
        f"{live_base}/detections/", params={"q": "plastik", "limit": 5}, timeout=90
    )
    assert response.status_code == 200
    items = response.json()["items"]
    assert items, "fuzzy search returned no rows for a one-letter typo"
    assert all("plastic" in item["waste_type"].lower() for item in items)


def test_unknown_search_term_returns_empty_set(http, live_base):
    """SCENARIO: A search term matches no waste class or area name.
    INPUT: GET /detections/?q=zzzznotathing&limit=5
    EXPECTED: HTTP 200 with an empty items list (filtered, not unfiltered).
    """
    response = http.get(
        f"{live_base}/detections/", params={"q": "zzzznotathing", "limit": 5}, timeout=90
    )
    assert response.status_code == 200
    assert response.json()["items"] == []


def test_detail_rejects_malformed_uuid(http, live_base):
    """SCENARIO: A malformed detection id reaches the detail route.
    INPUT: GET /detections/not-a-uuid
    EXPECTED: HTTP 400 Invalid detection_id UUID format.
    """
    response = http.get(f"{live_base}/detections/not-a-uuid", timeout=60)
    assert response.status_code == 400
    assert "Invalid detection_id" in response.json()["detail"]


def test_detail_returns_404_for_unknown_id(http, live_base):
    """SCENARIO: A stale drawer link points at a removed detection.
    INPUT: GET /detections/{random-uuid}
    EXPECTED: HTTP 404 Detection not found.
    """
    response = http.get(f"{live_base}/detections/{uuid.uuid4()}", timeout=60)
    assert response.status_code == 404


def test_delete_requires_authentication(http, live_base):
    """SCENARIO: An anonymous visitor tries to remove detection data.
    INPUT: DELETE /detections/{random-uuid} without a token
    EXPECTED: HTTP 401 from require_role("admin").
    """
    response = http.delete(f"{live_base}/detections/{uuid.uuid4()}", timeout=60)
    assert response.status_code == 401


def test_delete_is_admin_only(guest_client):
    """SCENARIO: A citizen tries to delete a detection.
    INPUT: DELETE /detections/{uuid} with a guest token
    EXPECTED: HTTP 403 Insufficient permissions.
    """
    response = guest_client.delete(f"/detections/{uuid.uuid4()}")
    assert response.status_code == 403


def test_process_requires_flight_id(admin_client):
    """SCENARIO: An admin queues standalone inference without naming a flight.
    INPUT: POST /detections/process with one image and no flight_id
    EXPECTED: HTTP 400 "flight_id is required" before any inference runs.
    """
    response = admin_client.post(
        "/detections/process",
        files={"files": ("frame.jpg", b"\xff\xd8\xff", "image/jpeg")},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "flight_id is required"


def test_process_rejects_malformed_flight_id(admin_client):
    """SCENARIO: The admin form submits a corrupted flight identifier.
    INPUT: POST /detections/process flight_id="123"
    EXPECTED: HTTP 400 Invalid flight_id UUID format.
    """
    response = admin_client.post(
        "/detections/process",
        files={"files": ("frame.jpg", b"\xff\xd8\xff", "image/jpeg")},
        data={"flight_id": "123"},
    )
    assert response.status_code == 400
    assert "Invalid flight_id" in response.json()["detail"]


def test_fuzzy_matcher_tolerates_one_typo():
    """SCENARIO: The search scorer is fed a one-letter typo.
    INPUT: matched_values("plastik", ["plastic", "glass", "metal"])
    EXPECTED: "plastic" is the only matched value.
    """
    from services.fuzzy_search import matched_values

    assert matched_values("plastik", ["plastic", "glass", "metal"]) == ["plastic"]
    assert matched_values("zzz", ["plastic", "glass"]) == []


def test_batch_processing_is_admin_only(community_client):
    """SCENARIO: A community account tries to queue drone inference.
    INPUT: POST /detections/process with a community token
    EXPECTED: HTTP 403 Insufficient permissions.
    """
    response = community_client.post(
        "/detections/process",
        files={"files": ("frame.jpg", b"\xff\xd8\xff", "image/jpeg")},
        data={"flight_id": str(uuid.uuid4())},
    )
    assert response.status_code == 403


def test_stage_b_merges_overlapping_boxes_in_one_frame():
    """SCENARIO: One frame yields two boxes on the same object.
    INPUT: boxes [10,10,110,110] and [14,14,114,114] (IoU > 0.5) plus a
           distant box [400,400,500,500]
    EXPECTED: two clusters -- the overlapping pair is one object, the distant
              box is another -- and every box appears exactly once.
    """
    from services.dbscan_service import cluster_boxes

    detections = [
        {"classification": "plastic", "confidence_score": 0.9, "bounding_box": [10, 10, 110, 110]},
        {"classification": "foam cup", "confidence_score": 0.8, "bounding_box": [14, 14, 114, 114]},
        {"classification": "glass", "confidence_score": 0.7, "bounding_box": [400, 400, 500, 500]},
    ]
    clusters = cluster_boxes(detections)
    assert len(clusters) == 2
    assert sorted(c["member_count"] for c in clusters) == [1, 2]
    assert sum(c["member_count"] for c in clusters) == 3


def test_model_declares_the_five_trash_classes():
    """SCENARIO: The detector must label with the classes the app displays.
    INPUT: ml/data.yaml
    EXPECTED: nc = 5 and the composite/glass/metal/plastic/styrofoam names.
    """
    from pathlib import Path

    data_yaml = (Path(__file__).resolve().parents[3] / "ml" / "data.yaml").read_text(
        encoding="utf-8"
    )
    assert "nc: 5" in data_yaml
    for name in ("composite_packaging", "glass", "metal", "plastic", "styrofoam"):
        assert f"- {name}" in data_yaml


def test_cloudinary_upload_returns_the_secure_url(monkeypatch, tmp_path):
    """SCENARIO: A processed drone frame is archived to the image CDN.
    INPUT: upload_file_path() with the uploader stubbed to return secure_url
    EXPECTED: the secure URL is returned and the file was sent under the
              trashvision/detections folder.
    """
    from PIL import Image

    from services import cloudinary_service

    frame = tmp_path / "frame.jpg"
    Image.new("RGB", (8, 8), (20, 20, 20)).save(frame, "JPEG")

    captured = {}

    def fake_upload(path, **kwargs):
        captured["path"] = path
        captured["folder"] = kwargs.get("folder")
        return {"secure_url": "https://res.cloudinary.com/demo/image/upload/x.jpg"}

    monkeypatch.setattr(cloudinary_service.cloudinary.uploader, "upload", fake_upload)
    url = cloudinary_service.upload_file_path(str(frame))
    assert url.startswith("https://res.cloudinary.com/")
    assert captured["folder"] == "trashvision/detections"


def test_gps_is_read_from_the_frame_exif():
    """SCENARIO: A drone frame carries its own GPS fix in EXIF.
    INPUT: a JPEG tagged with 7.42N / 125.56E, and one untagged JPEG
    EXPECTED: (7.42, 125.56) for the tagged frame and (None, None) without EXIF.
    """
    import piexif
    from PIL import Image

    from services.gps_service import extract_gps

    def rational(value: float):
        degrees = int(value)
        minutes = int((value - degrees) * 60)
        seconds = round(((value - degrees) * 60 - minutes) * 60 * 10000)
        return ((degrees, 1), (minutes, 1), (seconds, 10000))

    exif = {
        "GPS": {
            piexif.GPSIFD.GPSLatitudeRef: b"N",
            piexif.GPSIFD.GPSLatitude: rational(7.42),
            piexif.GPSIFD.GPSLongitudeRef: b"E",
            piexif.GPSIFD.GPSLongitude: rational(125.56),
        }
    }
    import tempfile
    from pathlib import Path

    directory = Path(tempfile.mkdtemp())
    tagged = directory / "tagged.jpg"
    untagged = directory / "untagged.jpg"
    Image.new("RGB", (8, 8), (10, 10, 10)).save(
        tagged, "JPEG", exif=piexif.dump(exif)
    )
    Image.new("RGB", (8, 8), (10, 10, 10)).save(untagged, "JPEG")

    lat, lng = extract_gps(str(tagged))
    assert abs(lat - 7.42) < 0.001 and abs(lng - 125.56) < 0.001
    assert extract_gps(str(untagged)) == (None, None)
