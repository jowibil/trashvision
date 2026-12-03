import 'dart:async';
import 'package:flutter/material.dart';
import 'package:TrashVision/services/api_client.dart' show userMessage;
import 'package:TrashVision/services/auth_service.dart';
import '../config/theme.dart';

/// Confirms the address an account was created with.
///
/// Verification deliberately does NOT gate login or reporting: someone who
/// signed up on a phone with no mail app must still be able to file a report.
/// The flag is real server-side now (users.is_verified), so stricter gating is
/// a product decision away rather than a code change.
class VerifyEmailScreen extends StatefulWidget {
  final String email;

  const VerifyEmailScreen({super.key, required this.email});

  @override
  State<VerifyEmailScreen> createState() => _VerifyEmailScreenState();
}

class _VerifyEmailScreenState extends State<VerifyEmailScreen> {
  final _codeController = TextEditingController();
  final AuthService _authService = AuthService();

  bool _isLoading = false;
  int _resendCountdown = 0;
  Timer? _timer;

  @override
  void dispose() {
    _timer?.cancel();
    _codeController.dispose();
    super.dispose();
  }

  void _startTimer() {
    setState(() => _resendCountdown = 60);
    _timer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (_resendCountdown == 0) {
        timer.cancel();
      } else {
        setState(() => _resendCountdown--);
      }
    });
  }

  void _showStatus(String message, {bool isError = true}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: isError ? Colors.redAccent : successGreen,
        behavior: SnackBarBehavior.floating,
        margin: const EdgeInsets.all(16),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      ),
    );
  }

  void _handleVerify() async {
    final code = _codeController.text.trim();

    if (code.length != 6) {
      _showStatus("Enter the 6-digit code from the email.");
      return;
    }

    setState(() => _isLoading = true);
    try {
      await _authService.verifyEmail(widget.email, code);
      if (!mounted) return;
      _showStatus("Email verified!", isError: false);
      Navigator.pop(context, true);
    } catch (e) {
      debugPrint("Email verification error: $e");
      _showStatus(userMessage(e));
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  void _handleResend() async {
    setState(() => _isLoading = true);
    try {
      await _authService.resendVerificationEmail();
      if (!mounted) return;
      _startTimer();
      _showStatus("If verification is still needed, a new code is on its way.",
          isError: false);
    } catch (e) {
      debugPrint("Resend verification error: $e");
      _showStatus(userMessage(e));
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    const primaryColor = primaryBlue;

    return Scaffold(
      backgroundColor: Colors.white,
      appBar: AppBar(
        backgroundColor: Colors.white,
        elevation: 0,
        leading: IconButton(
          icon: const Icon(Icons.arrow_back_ios_new, color: primaryBlue, size: 20),
          onPressed: () => Navigator.pop(context),
        ),
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 32.0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SizedBox(height: 20),
              const Text(
                "Verify your email",
                style: TextStyle(
                  color: primaryColor,
                  fontSize: 28,
                  fontWeight: FontWeight.bold,
                  letterSpacing: -0.5,
                ),
              ),
              const SizedBox(height: 12),
              Text(
                "Enter the 6-digit code we sent to ${widget.email}.",
                style: TextStyle(
                  color: Colors.grey[600],
                  fontSize: 16,
                  height: 1.5,
                ),
              ),
              const SizedBox(height: 40),
              const Padding(
                padding: EdgeInsets.only(bottom: 8.0, left: 4.0),
                child: Text(
                  "Verification Code",
                  style: TextStyle(
                    fontWeight: FontWeight.w600,
                    fontSize: 14,
                    color: Colors.black87,
                  ),
                ),
              ),
              TextField(
                controller: _codeController,
                enabled: !_isLoading,
                keyboardType: TextInputType.number,
                maxLength: 6,
                textInputAction: TextInputAction.done,
                onSubmitted: (_) => _handleVerify(),
                decoration: InputDecoration(
                  prefixIcon: const Icon(Icons.lock_clock_outlined,
                      color: primaryBlue, size: 22),
                  filled: true,
                  fillColor: Colors.grey[50],
                  counterText: "",
                  contentPadding: const EdgeInsets.symmetric(vertical: 16),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                    borderSide: BorderSide(color: Colors.grey[200]!),
                  ),
                  focusedBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                    borderSide: const BorderSide(color: primaryBlue, width: 2),
                  ),
                  disabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                    borderSide: BorderSide(color: Colors.grey[100]!),
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Center(
                child: TextButton(
                  onPressed: (_resendCountdown == 0 && !_isLoading)
                      ? _handleResend
                      : null,
                  child: Text(
                    _resendCountdown > 0
                        ? "Resend code in ${_resendCountdown}s"
                        : "Resend code",
                    style: TextStyle(
                      color: _resendCountdown > 0 ? Colors.grey : primaryColor,
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 16),
              SizedBox(
                width: double.infinity,
                height: 56,
                child: ElevatedButton(
                  onPressed: _isLoading ? null : _handleVerify,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: primaryColor,
                    foregroundColor: Colors.white,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                    elevation: 0,
                  ),
                  child: _isLoading
                      ? const SizedBox(
                          height: 24,
                          width: 24,
                          child: CircularProgressIndicator(
                            color: Colors.white,
                            strokeWidth: 2,
                          ),
                        )
                      : const Text(
                          "Verify email",
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                ),
              ),
              const SizedBox(height: 20),
              Center(
                child: Text(
                  "You can keep using the app while unverified.",
                  style: TextStyle(color: Colors.grey[500], fontSize: 12.5),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
