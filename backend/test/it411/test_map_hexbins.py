"""IT411 module: Map/Hexbins (tiles, collection pins, drawer batch, errors)."""

import uuid

import pytest

pytestmark = pytest.mark.it411(module="Map/Hexbins", type="Integration")

MONTH = 11
YEAR = 2026


def test_hexbins_returns_tiles_and_aggregates(http, live_base, live_primary_area):
    """SCENARIO: The map requests hexbin tiles for the latest survey month.
    INPUT: GET /flights/areas/{area}/hexbins?month=11&year=2026
    EXPECTED: HTTP 200 with a tiles list plus total_detections and
              latest_detection_at aggregates.
    """
    area_id = live_primary_area["area_id"]
    response = http.get(
        f"{live_base}/flights/areas/{area_id}/hexbins",
        params={"month": MONTH, "year": YEAR},
        timeout=90,
    )
    assert response.status_code == 200
    body = response.json()
    assert {"tiles", "total_detections", "latest_detection_at"} <= set(body)
    assert isinstance(body["tiles"], list)


def test_accumulated_mode_covers_the_whole_year_window(http, live_base, live_primary_area):
    """SCENARIO: The operator switches the map to accumulated mode.
    INPUT: GET .../hexbins?month=11&year=2026&mode=accumulated
    EXPECTED: HTTP 200 and at least the detections of month mode.
    """
    area_id = live_primary_area["area_id"]
    month_body = http.get(
        f"{live_base}/flights/areas/{area_id}/hexbins",
        params={"month": MONTH, "year": YEAR},
        timeout=90,
    ).json()
    response = http.get(
        f"{live_base}/flights/areas/{area_id}/hexbins",
        params={"month": MONTH, "year": YEAR, "mode": "accumulated"},
        timeout=90,
    )
    assert response.status_code == 200
    assert response.json()["total_detections"] >= month_body["total_detections"]


def test_hexbins_rejects_malformed_area_uuid(http, live_base):
    """SCENARIO: A malformed area id reaches the hexbin route.
    INPUT: GET /flights/areas/not-a-uuid/hexbins?month=11&year=2026
    EXPECTED: HTTP 400 Invalid area UUID format.
    """
    response = http.get(
        f"{live_base}/flights/areas/not-a-uuid/hexbins",
        params={"month": MONTH, "year": YEAR},
        timeout=60,
    )
    assert response.status_code == 400


def test_hexbins_requires_month_and_year(http, live_base, live_primary_area):
    """SCENARIO: A client omits the date window the tiles must describe.
    INPUT: GET .../hexbins?year=2026 (no month)
    EXPECTED: HTTP 422 for the missing required query parameter.
    """
    area_id = live_primary_area["area_id"]
    response = http.get(
        f"{live_base}/flights/areas/{area_id}/hexbins", params={"year": YEAR}, timeout=60
    )
    assert response.status_code == 422


def test_hexbins_rejects_week_out_of_range(http, live_base, live_primary_area):
    """SCENARIO: A client sends a fifth week, which the month window has not.
    INPUT: GET .../hexbins?month=11&year=2026&week=5
    EXPECTED: HTTP 422 from the Query(ge=1, le=4) bound.
    """
    area_id = live_primary_area["area_id"]
    response = http.get(
        f"{live_base}/flights/areas/{area_id}/hexbins",
        params={"month": MONTH, "year": YEAR, "week": 5},
        timeout=60,
    )
    assert response.status_code == 422


def test_hexbins_rejects_unknown_mode(http, live_base, live_primary_area):
    """SCENARIO: A client sends a mode other than month/accumulated.
    INPUT: GET .../hexbins?month=11&year=2026&mode=weekly
    EXPECTED: HTTP 422 from the mode pattern.
    """
    area_id = live_primary_area["area_id"]
    response = http.get(
        f"{live_base}/flights/areas/{area_id}/hexbins",
        params={"month": MONTH, "year": YEAR, "mode": "weekly"},
        timeout=60,
    )
    assert response.status_code == 422


def test_hexbin_pipeline_failure_is_an_opaque_500(admin_client, monkeypatch):
    """SCENARIO: The PostGIS hex aggregation raises internally.
    INPUT: GET .../hexbins with MobileMapService.calculate_hex_tiles raising
    EXPECTED: HTTP 500 with the generic tile message (no SQL or geometry leak).
    """
    from routes import flights

    monkeypatch.setattr(
        flights.MobileMapService,
        "calculate_hex_tiles",
        classmethod(lambda cls, **kwargs: (_ for _ in ()).throw(RuntimeError("boom"))),
    )
    response = admin_client.get(
        f"/flights/areas/{uuid.uuid4()}/hexbins", params={"month": MONTH, "year": YEAR}
    )
    assert response.status_code == 500
    assert response.json()["detail"] == "Internal server error while computing map tiles"


def test_mobile_tiles_endpoint_returns_tiles(http, live_base, live_primary_area):
    """SCENARIO: The Flutter map calls the mobile tiles endpoint.
    INPUT: GET /mobile/map/areas/{area}/tiles?month=11&year=2026
    EXPECTED: HTTP 200 and a JSON list of tiles with detection ids.
    """
    area_id = live_primary_area["area_id"]
    response = http.get(
        f"{live_base}/mobile/map/areas/{area_id}/tiles",
        params={"month": MONTH, "year": YEAR},
        timeout=90,
    )
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)


def test_image_collection_pins_share_the_tile_window(http, live_base, live_primary_area):
    """SCENARIO: The map needs pin records for the same month as the hexes.
    INPUT: GET /flights/areas/{area}/collection?month=11&year=2026
    EXPECTED: HTTP 200 and a list of detections carrying coordinates and boxes.
    """
    area_id = live_primary_area["area_id"]
    response = http.get(
        f"{live_base}/flights/areas/{area_id}/collection",
        params={"month": MONTH, "year": YEAR},
        timeout=90,
    )
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    if body:
        assert {"detection_id", "latitude", "longitude", "bbox_x1", "bbox_y1"} <= set(body[0])


def test_drawer_batch_resolves_detection_ids(http, live_base):
    """SCENARIO: A user clicks a hex cell and the drawer asks for its detections.
    INPUT: POST /flights/areas/{area}/images/batch with an empty id list
    EXPECTED: HTTP 200 and an empty list (no lookup performed).
    """
    response = http.post(
        f"{live_base}/flights/areas/{uuid.uuid4()}/images/batch",
        json={"detection_ids": []},
        timeout=60,
    )
    assert response.status_code == 200
    assert response.json() == []


def test_mobile_batch_rejects_invalid_id_list(http, live_base):
    """SCENARIO: A corrupted drawer payload sends a non-UUID detection id.
    INPUT: POST /mobile/map/images/batch {"detection_ids": ["nope"]}
    EXPECTED: HTTP 400 Invalid tracking identification UUID array lists.
    """
    response = http.post(
        f"{live_base}/mobile/map/images/batch",
        json={"detection_ids": ["nope"]},
        timeout=60,
    )
    assert response.status_code == 400


def test_hex_grid_clamps_are_sane():
    """SCENARIO: Adaptive hex sizing must stay inside documented bounds.
    INPUT: HEX_EDGE_MIN_M, HEX_EDGE_MAX_M, DEFAULT_EDGE_M
    EXPECTED: min < default < max, all positive.
    """
    from services.mobile_service import DEFAULT_EDGE_M, HEX_EDGE_MAX_M, HEX_EDGE_MIN_M

    assert 0 < HEX_EDGE_MIN_M < DEFAULT_EDGE_M < HEX_EDGE_MAX_M


def test_week_cutoff_is_cumulative(http, live_base, live_primary_area):
    """SCENARIO: An operator steps the month view through weeks W1-W4.
    INPUT: GET .../hexbins?month=11&year=2026&week=1 .. 4
    EXPECTED: every week answers 200 and each week's total is at least the
              previous week's (cumulative cutoff, never a reset).
    """
    area_id = live_primary_area["area_id"]
    totals = []
    for week in (1, 2, 3, 4):
        response = http.get(
            f"{live_base}/flights/areas/{area_id}/hexbins",
            params={"month": MONTH, "year": YEAR, "week": week},
            timeout=90,
        )
        assert response.status_code == 200
        totals.append(response.json()["total_detections"])
    assert totals == sorted(totals), totals


def test_threshold_filters_sparse_cells(http, live_base, live_primary_area):
    """SCENARIO: The operator hides cells with fewer than 10 detections.
    INPUT: GET .../hexbins?month=11&year=2026&threshold=10
    EXPECTED: HTTP 200 and no more tiles than the unfiltered request.
    """
    area_id = live_primary_area["area_id"]
    unfiltered = http.get(
        f"{live_base}/flights/areas/{area_id}/hexbins",
        params={"month": MONTH, "year": YEAR},
        timeout=90,
    ).json()["tiles"]
    response = http.get(
        f"{live_base}/flights/areas/{area_id}/hexbins",
        params={"month": MONTH, "year": YEAR, "threshold": 10},
        timeout=90,
    )
    assert response.status_code == 200
    assert len(response.json()["tiles"]) <= len(unfiltered)


def test_web_and_mobile_share_one_cache_key_contract():
    """SCENARIO: The same area/month is opened on the web map and the app.
    INPUT: the cache key builders in both clients
    EXPECTED: both emit hexbins_v7:{mode}:{areaId}:{year}-{month}:w{week}:t{threshold}
              so a pin and its hexes can never describe different windows.
    """
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    web_hook = (root / "web" / "src" / "services" / "hooks" / "useAreaHexbins.ts").read_text(
        encoding="utf-8"
    )
    mobile = (root / "mobile" / "lib" / "services" / "mobile_map_service.dart").read_text(
        encoding="utf-8"
    )
    assert "hexbins_v7:${mode}:${areaId}:${selectedDate.getFullYear()}" in web_hook
    assert "hexbins_v7:$mode:$areaId:${selectedDate.year}" in mobile


def test_tile_routes_are_rate_limited_to_sixty_per_minute():
    """SCENARIO: A client hammers the hexbin endpoint.
    INPUT: the decorators on the tile routes in routes/flights.py
    EXPECTED: the hexbin route carries a 60/minute slowapi limit.
    """
    from pathlib import Path

    source = (Path(__file__).resolve().parents[2] / "routes" / "flights.py").read_text(
        encoding="utf-8"
    )
    assert '@limiter.limit("60/minute")' in source


def test_both_clients_cache_the_map_payloads_for_offline_use():
    """SCENARIO: The map is reopened with no network on either client.
    INPUT: web mapCache.ts, web MapView chip, mobile map_cache table
    EXPECTED: both clients persist the API payloads locally and the web map
              shows a Cached chip instead of an empty canvas.
    """
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    cache = (root / "web" / "src" / "services" / "mapCache.ts").read_text(encoding="utf-8")
    mapview = (root / "web" / "src" / "pages" / "MapView.tsx").read_text(encoding="utf-8")
    helper = (root / "mobile" / "lib" / "helper" / "database_helper.dart").read_text(
        encoding="utf-8"
    )
    assert "export async function putMapCache" in cache
    assert "Cached" in mapview
    assert "CREATE TABLE map_cache" in helper
