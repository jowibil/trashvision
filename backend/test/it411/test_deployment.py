"""IT411 module: Deployment (CI pipelines, release migrations, CORS, health).

The workflow files are parsed as configuration, then the deployed origin is
probed live: a pipeline that exists only on paper does not pass.
"""

import pathlib

import pytest

pytestmark = pytest.mark.it411(module="Deployment", type="Integration")

ROOT = pathlib.Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"


def _read(path: pathlib.Path) -> str:
    assert path.exists(), f"missing deployment file: {path}"
    return path.read_text(encoding="utf-8", errors="replace")


def test_backend_pipeline_builds_the_image_and_migrates():
    """SCENARIO: A backend change merges to main.
    INPUT: .github/workflows/deploy-main.yml and railway.toml
    EXPECTED: the backend job triggers on backend/**, ml/**, Dockerfile and
              railway.toml, deploys with the Railway CLI, and the release
              command runs alembic upgrade head against the unpooled URL
              before the container serves traffic.
    """
    deploy = _read(WORKFLOWS / "deploy-main.yml")
    railway = _read(ROOT / "railway.toml")
    dockerfile = _read(ROOT / "Dockerfile")

    backend_job = deploy.split("\n  web:")[0]
    for trigger in ("'backend/**'", "'ml/**'", "'Dockerfile'", "'railway.toml'"):
        assert trigger in backend_job, f"backend pipeline ignores {trigger}"
    assert "railway up --service trashvision-api" in backend_job
    assert "releaseCommand" in railway and "alembic upgrade head" in railway
    assert "DATABASE_URL_UNPOOLED" in railway
    assert "healthcheckPath = \"/\"" in railway
    assert "uvicorn main:app" in dockerfile and "--workers 1" in dockerfile


def test_portal_pipeline_builds_with_the_api_url_and_publishes_pages():
    """SCENARIO: A portal change merges to main.
    INPUT: the web job in deploy-main.yml
    EXPECTED: it runs npm ci, builds with VITE_API_URL pointed at the Railway
              API, and publishes dist/ with wrangler pages deploy.
    """
    deploy = _read(WORKFLOWS / "deploy-main.yml")
    web_job = deploy.split("\n  web:")[1]

    assert "'web/**'" in web_job
    assert "npm ci" in web_job
    assert "npm run build" in web_job
    assert "VITE_API_URL: https://trashvision-api-production-ba07.up.railway.app" in web_job
    assert "wrangler" in web_job and "pages deploy dist" in web_job
    assert "CLOUDFLARE_API_TOKEN" in web_job


def test_cors_preflight_allows_the_portal_origin(http, live_base):
    """SCENARIO: The portal's browser sends a CORS preflight to the API.
    INPUT: OPTIONS /reports/ with Origin https://trashvision.pages.dev
    EXPECTED: HTTP 200 and Access-Control-Allow-Origin echoing the portal.
    """
    response = http.options(
        f"{live_base}/reports/",
        headers={
            "Origin": "https://trashvision.pages.dev",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
        timeout=60,
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "https://trashvision.pages.dev"


def test_release_runs_before_the_new_container_serves_and_health_passes(http, live_base):
    """SCENARIO: A deploy ships a new Alembic revision.
    INPUT: railway.toml release phase plus GET / on the deployed origin
    EXPECTED: the release command applies migrations before the swap, the
              healthcheck path is the API root, and it answers 200 with the
              service banner.
    """
    railway = _read(ROOT / "railway.toml")

    assert "[deploy]" in railway
    release_line = next(
        line for line in railway.splitlines() if "releaseCommand" in line
    )
    assert "alembic upgrade head" in release_line
    assert "healthcheckPath" in railway and "healthcheckTimeout" in railway

    health = http.get(f"{live_base}/", timeout=60)
    assert health.status_code == 200
    assert health.json().get("message") == "TrashVision API is running"


def test_branch_checks_gate_the_merge():
    """SCENARIO: A pull request targets dev/main before a production deploy.
    INPUT: .github/workflows/branch-checks.yml
    EXPECTED: the pull_request workflow fails on tracked env files, imports the
              backend app, runs the upload contract test and builds the portal.
    """
    checks = _read(WORKFLOWS / "branch-checks.yml")

    assert "pull_request:" in checks
    assert "environment file is tracked" in checks
    assert "import main" in checks
    assert "test_upload_contract.py" in checks
    assert "npm run build" in checks
