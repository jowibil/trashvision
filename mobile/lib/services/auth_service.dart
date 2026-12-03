import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import '../config/app_config.dart';
import 'api_client.dart';

// ApiException now lives in api_client.dart and is re-exported here for
// backwards compatibility (login_screen.dart imports it from this file).
export 'api_client.dart' show ApiException;

class AuthService {
  String get baseUrl => AppConfig.authBaseUrl;

  final storage = const FlutterSecureStorage();

  /// Persist a /register or /login payload.
  ///
  /// Both endpoints now return the same session shape (access_token + user),
  /// so the storage keys are written in exactly one place. `is_verified` is
  /// stored too: the screens use it to offer verification without an extra
  /// network round-trip.
  Future<String> _persistSession(
    Map<String, dynamic> data, {
    String? fallbackEmail,
  }) async {
    final token = data["access_token"] as String;
    final user = (data["user"] as Map).cast<String, dynamic>();

    // A fresh, valid session: re-arm the 401 latch so a future expiry can
    // trigger the logout-redirect flow again.
    ApiClient.markSessionValid();

    await storage.write(key: "token", value: token);
    await storage.write(key: "role", value: "${user["role"]}");
    await storage.write(key: "user_id", value: "${user["user_id"]}");
    // user_profile_screen.dart reads "user_name" / "user_email".
    await storage.write(key: "user_name", value: "${user["name"]}");
    await storage.write(
      key: "user_email",
      value: "${user["email"] ?? fallbackEmail ?? ""}",
    );
    await storage.write(
      key: "is_verified",
      value: (user["is_verified"] == true) ? "1" : "0",
    );

    return token;
  }

  /// Creates the account AND signs it in, returning the access token.
  ///
  /// Registration used to return nothing, which forced a second trip through
  /// the login form with the credentials just typed. `role` is no longer sent:
  /// the backend hardcodes "community" and the schema now rejects unknown
  /// fields instead of silently dropping them.
  Future<String?> register(
    String name,
    String email,
    String password, {
    required String acceptedTermsVersion,
  }) async {
    final res = await ApiClient.post(
      Uri.parse('$baseUrl/register'),
      auth: false,
      body: {
        "name": name,
        "email": email,
        "password": password,
        "accepted_terms_version": acceptedTermsVersion,
      },
    );
    final data = ApiClient.decodeJson(res) as Map<String, dynamic>;
    return _persistSession(data, fallbackEmail: email);
  }

  Future<String?> login(String email, String password) async {
    final res = await ApiClient.post(
      Uri.parse('$baseUrl/login'),
      auth: false,
      body: {"email": email, "password": password},
    );
    final data = ApiClient.decodeJson(res) as Map<String, dynamic>;
    return _persistSession(data, fallbackEmail: email);
  }

  Future<String?> getToken() async {
    return await storage.read(key: "token");
  }

  /// Whether the server has confirmed this account's email address. Unknown
  /// (pre-existing sessions written before the key existed) reads as false.
  Future<bool> isEmailVerified() async {
    return await storage.read(key: "is_verified") == "1";
  }

  Future<void> logout() async {
    await storage.deleteAll();
  }

  // Email verification
  Future<void> verifyEmail(String email, String code) async {
    final res = await ApiClient.post(
      Uri.parse('$baseUrl/verify-email'),
      auth: false,
      body: {"email": email, "code": code},
    );
    ApiClient.decodeJson(res);
    // The account is verified server-side; keep the local flag in step so the
    // prompt does not reappear on the next screen.
    await storage.write(key: "is_verified", value: "1");
  }

  Future<void> resendVerificationEmail() async {
    final res = await ApiClient.post(
      Uri.parse('$baseUrl/verify-email/resend'),
      body: const {},
    );
    ApiClient.decodeJson(res);
  }

  // Password Reset
  Future<void> requestPasswordReset(String email) async {
    final res = await ApiClient.post(
      Uri.parse('$baseUrl/forgot-password'),
      auth: false,
      body: {"email": email},
    );
    ApiClient.decodeJson(res);
  }

  Future<void> resetPassword(
    String email,
    String code,
    String newPassword,
  ) async {
    final res = await ApiClient.post(
      Uri.parse('$baseUrl/reset-password'),
      auth: false,
      body: {
        "email": email,
        "code": code,
        "new_password": newPassword,
      },
    );
    ApiClient.decodeJson(res);
  }
}
