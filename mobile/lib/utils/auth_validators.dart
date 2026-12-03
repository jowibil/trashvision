/// Shared sign-up / sign-in validation.
///
/// These rules mirror the backend (`routes/helper/utils.py` +
/// `services/auth_service.validate_password`) so the app never accepts input
/// the API will reject with a different message. They live here rather than in
/// the screens so they can be unit-tested without pumping a widget tree.
library;

/// Backend policy: minimum 6, maximum 128 characters.
const int minPasswordLength = 6;
const int maxPasswordLength = 128;
const int maxNameLength = 80;

/// Same shape the API enforces (an "@" and a dot in the domain). The old
/// client check only looked for "@", so "a@b" passed the form and came back
/// from the server as "Invalid email format.".
final RegExp _emailPattern = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');

bool isValidEmail(String value) => _emailPattern.hasMatch(value.trim());

/// Client-side password check. Whitespace is significant and NOT trimmed.
String? validatePassword(String password) {
  if (password.length < minPasswordLength) {
    return "Password must be at least $minPasswordLength characters.";
  }
  if (password.length > maxPasswordLength) {
    return "Password must be at most $maxPasswordLength characters.";
  }
  return null;
}

/// Returns the first problem with a sign-up attempt, or null when it can be
/// sent. Empty fields are checked before format so the message matches what
/// the user sees on screen.
String? validateRegistration({
  required String name,
  required String email,
  required String password,
  required bool acceptedTerms,
}) {
  if (name.trim().isEmpty || email.trim().isEmpty || password.isEmpty) {
    return "All fields are required.";
  }
  if (name.trim().length > maxNameLength) {
    return "Name must be at most $maxNameLength characters.";
  }
  if (!isValidEmail(email)) {
    return "Please enter a valid email.";
  }
  final passwordError = validatePassword(password);
  if (passwordError != null) {
    return passwordError;
  }
  if (!acceptedTerms) {
    return "Please accept the Terms of Service and Privacy Policy to continue.";
  }
  return null;
}

String? validateLogin({required String email, required String password}) {
  if (email.trim().isEmpty || password.isEmpty) {
    return "Email and password are required.";
  }
  if (!isValidEmail(email)) {
    return "Please enter a valid email address.";
  }
  return null;
}
