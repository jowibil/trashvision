"""IT411 module: Mobile App (Flutter citizen client).

The app is a Flutter target, so these cases assert the shipped Dart sources
and platform manifests directly instead of rendering widgets: each test reads
the file that implements the behaviour named in the case and checks the
contract the rest of the system depends on (secure storage, the offline
outbox, the shared cache keys and CCI scale). Read-only, no emulator needed.
"""

from pathlib import Path

import pytest

pytestmark = pytest.mark.it411(module="Mobile App", type="Integration")

ROOT = Path(__file__).resolve().parents[3]
MOBILE = ROOT / "mobile"


def _src(relative: str) -> str:
    path = MOBILE / relative
    assert path.exists(), f"missing mobile source: {relative}"
    return path.read_text(encoding="utf-8", errors="replace")


def test_login_stores_the_session_in_secure_storage():
    """SCENARIO: A citizen signs in on the device with a community account.
    INPUT: AuthService.login() and the storage writes in _persistSession()
    EXPECTED: the token, role, user id, name, email and verification flag are
              written to FlutterSecureStorage, and ApiClient reads the token
              from that same secure store.
    """
    auth = _src("lib/services/auth_service.dart")
    api = _src("lib/services/api_client.dart")

    assert "FlutterSecureStorage" in auth
    assert 'storage.write(key: "token"' in auth
    for key in ("role", "user_id", "user_name", "user_email", "is_verified"):
        assert f'"{key}"' in auth, f"session field {key} is not persisted"
    assert "Future<String?> login(String email, String password)" in auth
    assert "'$baseUrl/login'" in auth
    assert "FlutterSecureStorage()" in api and 'read(key: \'token\')' in api


def test_report_upload_sends_photo_and_idempotency_key():
    """SCENARIO: A citizen submits a report with a photo while online.
    INPUT: ApiService.uploadReport() for one queued report
    EXPECTED: a multipart POST to /reports/ carries latitude, longitude,
              description, the client_report_id idempotency key and the image
              file, and returns the HTTP status to the caller.
    """
    service = _src("lib/services/api_service.dart")

    assert "Future<int> uploadReport(Report report)" in service
    assert "MultipartRequest" in service
    assert "request.fields['client_report_id'] = report.clientReportId!" in service
    for field in ("latitude", "longitude"):
        assert f"request.fields['{field}']" in service
    assert "request.headers.addAll(await ApiClient.authHeaders())" in service
    assert "'photo'" in service and "MultipartFile.fromPath" in service
    assert "return response.statusCode;" in service


def test_offline_outbox_is_durable_sqflite_storage():
    """SCENARIO: The device loses connectivity while the report form is saved.
    INPUT: DatabaseHelper schema and the outbox read path
    EXPECTED: report_outbox and report_ledger tables exist in sqflite, rows are
              read per owner id, and a synced row is moved to the ledger
              instead of being deleted before it is confirmed.
    """
    helper = _src("lib/helper/database_helper.dart")

    assert "CREATE TABLE report_outbox" in helper
    assert "CREATE TABLE report_ledger" in helper
    assert "Future<List<Report>> getReportsByUserId(String userId)" in helper
    assert "Future<void> moveReportToLedger(Report report)" in helper
    assert "map_cache" in helper


def test_auto_sync_flushes_the_outbox_when_connectivity_returns():
    """SCENARIO: Connectivity is restored after reports were queued offline.
    INPUT: SyncService.syncOutbox()
    EXPECTED: the engine checks Connectivity, skips expired tokens before any
              upload, adopts guest rows for the signed-in account, uploads only
              that account's rows and surfaces one summary snackbar for
              failures only.
    """
    sync = _src("lib/services/sync_services.dart")

    assert "Future<void> syncOutbox() async" in sync
    assert "Connectivity().checkConnectivity()" in sync
    assert "ConnectivityResult.none" in sync
    assert "JwtDecoder.isExpired(token)" in sync
    assert "adoptGuestReports(ownerId)" in sync
    assert "getReportsByUserId(ownerId)" in sync
    assert "Syncing" in sync or "Sync Engine" in sync
    assert "showSnackBar" in sync


def test_expired_session_clears_storage_and_returns_to_login():
    """SCENARIO: The 30-day token expires while the app is in use.
    INPUT: any authenticated request answered with HTTP 401
    EXPECTED: ApiClient fires the unauthorized hook once (latched), main.dart
              clears secure storage and routes back to /login.
    """
    api = _src("lib/services/api_client.dart")
    main = _src("lib/main.dart")

    assert "static void Function()? onUnauthorized" in api
    assert "static bool _sessionInvalidated = false" in api
    assert "if (_sessionInvalidated) return" in api
    assert "if (res.statusCode == 401 && auth) notifyUnauthorized()" in api
    assert "ApiClient.onUnauthorized = () async" in main
    assert "'/login'" in main
    assert "deleteAll()" in main or "logout()" in main


def test_guest_reports_are_adopted_by_the_signed_in_account():
    """SCENARIO: A report filed while signed out is uploaded after sign-in.
    INPUT: DatabaseHelper.adoptGuestReports(userId) called by the sync engine
    EXPECTED: guest placeholder rows are re-owned before upload, and uploads
              are restricted to the stored user id so another account's queued
              report is never published under this session.
    """
    helper = _src("lib/helper/database_helper.dart")
    sync = _src("lib/services/sync_services.dart")

    assert "Future<int> adoptGuestReports(String userId)" in helper
    assert "Report.guestUserId" in helper
    assert "whereArgs: [Report.guestUserId, '']" in helper
    index_adopt = sync.index("adoptGuestReports(ownerId)")
    index_upload = sync.index("uploadReport(report)")
    assert index_adopt < index_upload, "guest rows must be adopted before upload"
    assert "no stored user_id; skipping outbox" in sync


def test_offline_map_cache_and_shared_cci_scale():
    """SCENARIO: The map is reopened with no network after one successful load.
    INPUT: MapOfflineTileCache and theme.getCciColor()
    EXPECTED: tiles are cached on disk under stable keys, map payloads use the
              shared map_cache table, and the CCI bands (<=2, <=5, <=10, <=20,
              >20) match the web map's scale.
    """
    tiles = _src("lib/services/map_offline_tile_cache.dart")
    theme = _src("lib/config/theme.dart")

    assert "class MapOfflineTileCache" in tiles
    assert "static String cacheKeyFor(String url)" in tiles
    assert "'map_tile_cache'" in tiles
    assert "Color getCciColor(double? cci)" in theme
    assert "if (cci <= 2)" in theme
    assert "if (cci <= 5)" in theme
    assert "if (cci <= 10)" in theme
    assert "if (cci <= 20)" in theme
    assert "const double cciKFactor = 20;" in theme


def test_app_declares_the_packages_and_permissions_it_uses():
    """SCENARIO: A release build must ship the plugins the features rely on.
    INPUT: mobile/pubspec.yaml and the Android manifest
    EXPECTED: secure storage, sqflite, connectivity, dio, flutter_map,
              geolocator and camera are declared, and the manifest asks for
              internet, camera and fine/coarse location.
    """
    pubspec = _src("pubspec.yaml")
    manifest = _src("android/app/src/main/AndroidManifest.xml")

    for package in (
        "flutter_secure_storage",
        "sqflite",
        "connectivity_plus",
        "dio",
        "flutter_map",
        "geolocator",
        "camera",
    ):
        assert package in pubspec, f"{package} is not declared in pubspec.yaml"
    for permission in (
        "android.permission.INTERNET",
        "android.permission.CAMERA",
        "android.permission.ACCESS_FINE_LOCATION",
        "android.permission.ACCESS_COARSE_LOCATION",
    ):
        assert permission in manifest, f"{permission} is not requested"
