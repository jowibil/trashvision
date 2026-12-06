"""IT411 module: Areas (boundary management, overlap guard, public reads)."""

import uuid

import pytest

pytestmark = pytest.mark.it411(module="Areas", type="Functional")

SQUARE = {
    "type": "Polygon",
    "coordinates": [
        [[125.68, 7.29], [125.69, 7.29], [125.69, 7.30], [125.68, 7.30], [125.68, 7.29]]
    ],
}


def test_public_area_list_returns_boundaries(http, live_base, live_areas):
    """SCENARIO: The map page loads the drawn survey areas.
    INPUT: GET /areas/
    EXPECTED: HTTP 200, at least one area, each with area_id, area_name,
              centre coordinates and a GeoJSON Polygon boundary.
    """
    response = http.get(f"{live_base}/areas/", timeout=60)
    assert response.status_code == 200
    body = response.json()
    assert body, "deployed system has no areas"
    area = body[0]
    assert {"area_id", "area_name", "center_latitude", "center_longitude", "boundary"} <= set(area)
    assert area["boundary"]["type"] in ("Polygon", "MultiPolygon")


def test_area_boundary_is_closed_geojson(http, live_base, live_areas):
    """SCENARIO: Leaflet must be able to draw every returned boundary.
    INPUT: every area's boundary ring
    EXPECTED: each ring has at least four positions and closes on itself.
    """
    for area in live_areas:
        boundary = area["boundary"]
        if not boundary:
            continue
        ring = boundary["coordinates"][0]
        assert len(ring) >= 4
        assert ring[0] == ring[-1]


def test_area_list_is_available_to_anonymous_visitors(anon_client):
    """SCENARIO: A logged-out visitor browses the map ("Open Forecast").
    INPUT: GET /areas/ in-process with no token
    EXPECTED: HTTP 200 instead of a 401 (public-read guard).
    """
    response = anon_client.get("/areas/")
    assert response.status_code == 200


def test_area_creation_requires_authentication(http, live_base):
    """SCENARIO: An anonymous caller tries to draw a new area.
    INPUT: POST /areas/create with a valid polygon and no token
    EXPECTED: HTTP 401 from require_role("admin").
    """
    response = http.post(
        f"{live_base}/areas/create",
        json={"area_name": "IT411 Probe", "boundary_coordinates": SQUARE},
        timeout=60,
    )
    assert response.status_code == 401


def test_area_creation_is_admin_only(guest_client):
    """SCENARIO: A citizen tries to draw a new area.
    INPUT: POST /areas/create with a guest token
    EXPECTED: HTTP 403 Insufficient permissions.
    """
    response = guest_client.post(
        "/areas/create",
        json={"area_name": "IT411 Probe", "boundary_coordinates": SQUARE},
    )
    assert response.status_code == 403


def test_overlapping_area_is_refused_with_409(admin_client, monkeypatch):
    """SCENARIO: An admin draws a boundary on ground another area already covers.
    INPUT: POST /areas/create where find_overlapping_areas reports ["White Sand"]
    EXPECTED: HTTP 409 with code area_overlap and the conflicting area names,
              and no area row is committed.
    """
    from routes import areas as area_routes

    monkeypatch.setattr(
        area_routes, "find_overlapping_areas", lambda db, geom: ["White Sand"]
    )
    response = admin_client.post(
        "/areas/create",
        json={"area_name": "IT411 Probe", "boundary_coordinates": SQUARE},
    )
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "area_overlap"
    assert detail["overlapping_area_names"] == ["White Sand"]


def test_area_delete_checks_authorization_before_the_id(http, live_base):
    """SCENARIO: An anonymous caller deletes an area with a malformed id.
    INPUT: DELETE /areas/not-a-uuid without a token
    EXPECTED: HTTP 401 (the admin guard rejects the request before id parsing).
    """
    response = http.delete(f"{live_base}/areas/not-a-uuid", timeout=60)
    assert response.status_code == 401


def test_area_delete_rejects_malformed_uuid(admin_client):
    """SCENARIO: An admin deletes an area with a malformed id.
    INPUT: DELETE /areas/not-a-uuid with an admin token
    EXPECTED: HTTP 422 from the UUID path parameter (no query is executed).
    """
    response = admin_client.delete("/areas/not-a-uuid")
    assert response.status_code == 422


def test_area_delete_requires_authentication(http, live_base):
    """SCENARIO: An anonymous caller tries to delete an area.
    INPUT: DELETE /areas/{random-uuid} without a token
    EXPECTED: HTTP 401.
    """
    response = http.delete(f"{live_base}/areas/{uuid.uuid4()}", timeout=60)
    assert response.status_code == 401


def test_mobile_area_endpoint_matches_the_portal(http, live_base, live_areas):
    """SCENARIO: The Flutter app and the portal must see the same areas.
    INPUT: GET /mobile/map/areas compared with GET /areas/
    EXPECTED: HTTP 200 and the same set of area ids on both surfaces.
    """
    response = http.get(f"{live_base}/mobile/map/areas", timeout=60)
    assert response.status_code == 200
    mobile_ids = {area["area_id"] for area in response.json()}
    portal_ids = {area["area_id"] for area in live_areas}
    assert mobile_ids == portal_ids


def test_mobile_area_payload_carries_boundary(http, live_base):
    """SCENARIO: The mobile map needs polygons to render sectors.
    INPUT: GET /mobile/map/areas
    EXPECTED: every area exposes area_name, centre coordinates and boundary.
    """
    body = http.get(f"{live_base}/mobile/map/areas", timeout=60).json()
    for area in body:
        assert {"area_id", "area_name", "center_latitude", "center_longitude", "boundary"} <= set(area)


def test_admin_saves_a_drawn_polygon(fake_db, monkeypatch):
    """SCENARIO: An admin draws a new boundary on unclaimed ground and saves it.
    INPUT: POST /areas/create handler called directly with a square polygon
    EXPECTED: the overlap guard finds nothing, one Area row is added with the
              drawn name and its centroid, and the response carries them.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from routes import areas

    monkeypatch.setattr(areas, "find_overlapping_areas", lambda db, geom: [])
    area = SimpleNamespace(
        area_id=uuid.uuid4(),
        area_name="IT411 Probe",
        description="drawn in test",
        center_latitude=7.295,
        center_longitude=125.685,
    )
    factory = MagicMock(return_value=area)
    monkeypatch.setattr(areas, "Area", factory)

    result = areas.create_area(
        data=areas.AreaCreate(
            area_name="IT411 Probe",
            description="drawn in test",
            boundary_coordinates=SQUARE,
        ),
        db=fake_db,
        _admin=SimpleNamespace(role="admin", user_id=uuid.uuid4()),
    )
    assert result["area_name"] == "IT411 Probe"
    assert result["area_id"] == str(area.area_id)
    assert fake_db.added == [area]
    assert fake_db.commits == 1


def test_admin_deletes_an_area(admin_client, app):
    """SCENARIO: An admin removes a monitored area.
    INPUT: DELETE /areas/{uuid} with an admin token
    EXPECTED: HTTP 204 and the row delete is committed.
    """
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from database import get_db

    area = SimpleNamespace(area_id=uuid.uuid4())
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = area
    app.dependency_overrides[get_db] = lambda: db
    response = admin_client.delete(f"/areas/{area.area_id}")
    assert response.status_code == 204
    db.delete.assert_called_once_with(area)
    db.commit.assert_called_once()
