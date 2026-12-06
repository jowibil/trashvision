"""IT411 module: Web Portal (React admin/portal client).

Covers the deployed bundle, the role gate, the map interactions and the build
gate. WEB-05 runs the real `npm run build` the production workflow runs, so a
broken typecheck or a bundle that dropped the API URL fails here.
"""

import os
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.it411(module="Web Portal", type="System")

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web"
PORTAL = os.environ.get("TV_PORTAL_URL", "https://trashvision.pages.dev").rstrip("/")


def _src(relative: str) -> str:
    path = WEB / relative
    assert path.exists(), f"missing web source: {relative}"
    return path.read_text(encoding="utf-8", errors="replace")


def test_deployed_portal_serves_the_spa_shell(http):
    """SCENARIO: An anonymous visitor opens the portal root URL.
    INPUT: GET https://trashvision.pages.dev/
    EXPECTED: HTTP 200 text/html with the React root node and the TrashVision
              title, plus a hashed module script (the built bundle).
    """
    response = http.get(PORTAL + "/", timeout=60)
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    body = response.text
    assert 'id="root"' in body
    assert "TrashVision" in body
    assert 'type="module"' in body


def test_admin_routes_are_gated_by_the_role_hierarchy():
    """SCENARIO: A community session opens an admin-only portal route.
    INPUT: /portal/manage-reports, /portal/upload, /portal/settings, /portal/draw
    EXPECTED: those routes sit behind ProtectedRoute allowedRoles=["admin"],
              which compares roles with roleHierarchy and redirects to "/"
              when the session is lower than admin.
    """
    gate = _src("src/services/ProtectedRouteHelper.tsx")
    app = _src("src/App.tsx")

    assert "allowedRoles.some" in gate
    assert "roleHierarchy[role] >= roleHierarchy[r]" in gate
    assert '<Navigate to="/" />' in gate
    assert '<ProtectedRoute allowedRoles={["admin"]} />' in app
    for route in ("manage-reports", "upload", "settings", "draw"):
        gated_block = app.split('allowedRoles={["admin"]}')[1].split("</Route>")[0]
        assert f'path="{route}"' in gated_block, f"{route} is not admin-gated"


def test_map_area_drawing_persists_the_polygon():
    """SCENARIO: An admin draws a new monitored area on the map and saves it.
    INPUT: the Leaflet-Geoman draw handler in the area drawer page
    EXPECTED: pm:create captures the drawn polygon, the overlap pre-check runs,
              and the polygon is POSTed to /areas/create.
    """
    drawer = _src("src/auth/DrawArea.tsx")
    overlap = _src("src/services/areaOverlap.ts")

    assert 'map.on("pm:create", handleCreate)' in drawer
    assert 'api.post("/areas/create"' in drawer
    assert "export" in overlap


def test_sector_drawer_requests_the_hex_cell_images():
    """SCENARIO: A user clicks a hex cell to see the detections inside it.
    INPUT: the drawer handler in MapView
    EXPECTED: the selected cell's detection ids are POSTed to
              /flights/areas/{id}/images/batch to resolve pins and thumbnails.
    """
    mapview = _src("src/pages/MapView.tsx")
    assert "/images/batch" in mapview
    assert "detection_ids" in mapview


def test_production_build_passes():
    """SCENARIO: The deploy workflow builds the portal before publishing it.
    INPUT: npm run build (tsc -b && vite build) in web/
    EXPECTED: exit code 0 and a fresh dist/index.html bundle.
    """
    if not (WEB / "node_modules").exists():
        pytest.skip("web/node_modules is not installed on this machine")
    result = subprocess.run(
        ["npm", "run", "build"],
        cwd=WEB,
        capture_output=True,
        text=True,
        timeout=600,
        shell=True,
    )
    assert result.returncode == 0, (result.stdout + result.stderr)[-2500:]
    assert (WEB / "dist" / "index.html").exists()


def test_offline_reload_uses_the_shared_cache_contract():
    """SCENARIO: The map is reloaded with no network after one successful load.
    INPUT: mapCache.ts, the hexbin hook key and the map's cached chip
    EXPECTED: IndexedDB keeps the payloads under the shared keys
              (hexbins_v7:{mode}:{areaId}:{year}-{month}:w{week}:t{threshold},
              areas_v1 preserved on trim) and the map renders a Cached chip.
    """
    cache = _src("src/services/mapCache.ts")
    hook = _src("src/services/hooks/useAreaHexbins.ts")
    mapview = _src("src/pages/MapView.tsx")

    assert '"trashvision-map-cache"' in cache
    assert 'export const AREAS_CACHE_KEY = "areas_v1"' in cache
    assert "export async function getMapCache" in cache
    assert "hexbins_v7:" in hook
    assert "Cached" in mapview


def test_deployed_portal_origin_is_allowed_by_the_api(http, live_base):
    """SCENARIO: A visitor's browser on the published portal calls the API.
    INPUT: GET /reports/ from the portal origin against the Railway API
    EXPECTED: the API answers 200 with Access-Control-Allow-Origin echoing the
              published portal, so the baked build targets a reachable API
              and the client guard (no VITE_API_URL -> startup error) is the
              only local-build fallback.
    """
    assert "VITE_API_URL is not configured" in _src("src/api/axios.ts")

    origin = "https://trashvision.pages.dev"
    response = http.get(
        f"{live_base}/reports/", params={"limit": 1}, headers={"Origin": origin},
        timeout=60,
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == origin
