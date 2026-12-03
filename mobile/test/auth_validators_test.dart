import 'package:flutter_test/flutter_test.dart';
import 'package:TrashVision/utils/auth_validators.dart';

void main() {
  group('isValidEmail', () {
    test('accepts a normal address', () {
      expect(isValidEmail('juan@example.com'), isTrue);
    });

    test('accepts surrounding whitespace the form trims', () {
      expect(isValidEmail('  juan@example.com  '), isTrue);
    });

    test('rejects a missing dot, matching the API rule', () {
      // The app used to accept this and the server answered
      // "Invalid email format." with a different message.
      expect(isValidEmail('juan@example'), isFalse);
    });

    test('rejects an address with no @', () {
      expect(isValidEmail('juan.example.com'), isFalse);
    });

    test('rejects spaces inside the address', () {
      expect(isValidEmail('juan @example.com'), isFalse);
    });
  });

  group('validatePassword', () {
    test('accepts the minimum length', () {
      expect(validatePassword('123456'), isNull);
    });

    test('rejects one character below the minimum', () {
      expect(validatePassword('12345'), contains('at least'));
    });

    test('accepts the maximum length', () {
      expect(validatePassword('x' * maxPasswordLength), isNull);
    });

    test('rejects one character above the maximum', () {
      expect(validatePassword('x' * (maxPasswordLength + 1)), contains('at most'));
    });

    test('counts leading and trailing spaces as characters', () {
      expect(validatePassword(' 1234 '), isNull);
    });
  });

  group('validateRegistration', () {
    test('returns null for a valid form', () {
      expect(
        validateRegistration(
          name: 'Juan',
          email: 'juan@example.com',
          password: 'secret123',
          acceptedTerms: true,
        ),
        isNull,
      );
    });

    test('requires every field', () {
      expect(
        validateRegistration(
          name: ' ',
          email: 'juan@example.com',
          password: 'secret123',
          acceptedTerms: true,
        ),
        'All fields are required.',
      );
    });

    test('requires the terms checkbox', () {
      expect(
        validateRegistration(
          name: 'Juan',
          email: 'juan@example.com',
          password: 'secret123',
          acceptedTerms: false,
        ),
        contains('Terms of Service'),
      );
    });

    test('rejects a name longer than the backend allows', () {
      expect(
        validateRegistration(
          name: 'x' * (maxNameLength + 1),
          email: 'juan@example.com',
          password: 'secret123',
          acceptedTerms: true,
        ),
        contains('at most'),
      );
    });
  });

  group('validateLogin', () {
    test('requires both fields', () {
      expect(validateLogin(email: '', password: ''), 'Email and password are required.');
    });

    test('rejects a malformed email', () {
      expect(
        validateLogin(email: 'juan@example', password: 'secret123'),
        'Please enter a valid email address.',
      );
    });

    test('accepts valid credentials', () {
      expect(
        validateLogin(email: 'juan@example.com', password: 'secret123'),
        isNull,
      );
    });
  });
}
