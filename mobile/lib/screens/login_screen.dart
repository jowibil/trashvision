import 'package:flutter/material.dart';
import '../config/theme.dart';
import '../services/api_client.dart' show userMessage;
import '../services/auth_service.dart'; // also exports ApiException
import '../services/sync_services.dart';
import '../utils/auth_validators.dart';
import 'register_screen.dart';
import 'verify_email_screen.dart';
import 'home_shell.dart';
import 'password_reset_screen.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final emailController = TextEditingController();
  final passwordController = TextEditingController();
  final auth = AuthService();

  bool isLoading = false;
  bool obscurePassword = true;

  String? errorMessage;

  void handleLogin() async {
    // Guards the keyboard "done" path: the button is disabled while
    // loading, but onSubmitted can still fire.
    if (isLoading) return;

    setState(() {
      isLoading = true;
      errorMessage = null;
    });

    final email = emailController.text.trim();
    // Passwords are never trimmed: a leading/trailing space is part of the
    // credential (registration stores it untrimmed too).
    final password = passwordController.text;

    final validationError = validateLogin(email: email, password: password);
    if (validationError != null) {
      setState(() {
        isLoading = false;
        errorMessage = validationError;
      });
      return;
    }

    try {
      final token = await auth.login(email, password);

      if (!mounted) return;

      if (token != null) {
        // A session is finally available: anything queued in guest mode can
        // now be claimed and uploaded (SyncService adopts the 'guest' rows).
        // Fire-and-forget — login must not wait on the outbox.
        SyncService().syncOutbox();

        final navigator = Navigator.of(context);
        final messenger = ScaffoldMessenger.of(context);
        final verified = await auth.isEmailVerified();
        if (!mounted) return;

        messenger.showSnackBar(
          SnackBar(
            content: const Text("Login successful"),
            action: verified
                ? null
                : SnackBarAction(
                    label: "Verify",
                    onPressed: () => navigator.push(
                      MaterialPageRoute(
                        builder: (_) => VerifyEmailScreen(email: email),
                      ),
                    ),
                  ),
          ),
        );

        Navigator.pushAndRemoveUntil(
          context,
          MaterialPageRoute(builder: (context)=> const HomeShell()), (route) => false,
        );
      } else {
        setState(() {
          errorMessage = "Invalid email or password.";
        });
      }
    } catch (e) {
      // FIX (Step 6): both catch arms collapsed into userMessage(). Login
      // previously string-matched exception text to categorize errors, and
      // a wrong-password 401 from the backend carries no body message we
      // want to surface verbatim — map it explicitly here, everything else
      // goes through the shared known-safe mapping.
      debugPrint("Login error: $e");
      if (!mounted) return;
      setState(() {
        errorMessage =
            (e is ApiException && e.statusCode == 401)
                ? "Incorrect email or password."
                : userMessage(e);
      });
    } finally {
      if (mounted) setState(() => isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    const primaryColor = primaryBlue;

    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 24),
            child: Column(
              children: [
                const SizedBox(height: 40),

                Text(
                  "TrashVision",
                  style: TextStyle(
                    fontSize: 32,
                    fontWeight: FontWeight.bold,
                    color: primaryColor,
                  ),
                ),

                const SizedBox(height: 8),

                const Text(
                  "Welcome back",
                  style: TextStyle(fontSize: 16, color: Colors.black54),
                ),

                const SizedBox(height: 40),

                // ----------------------------
                // LOGIN CARD
                // ----------------------------
                Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(16),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: 0.05),
                        blurRadius: 10,
                        offset: const Offset(0, 5),
                      ),
                    ],
                  ),
                  child: Column(
                    children: [
                      // EMAIL
                      TextField(
                        controller: emailController,
                        enabled: !isLoading,
                        keyboardType: TextInputType.emailAddress,
                        textInputAction: TextInputAction.next,
                        autofillHints: const [
                          AutofillHints.username,
                          AutofillHints.email,
                        ],
                        decoration: InputDecoration(
                          labelText: "Email",
                          prefixIcon: const Icon(Icons.email_outlined),
                          border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(12),
                          ),
                        ),
                      ),

                      const SizedBox(height: 16),

                      // PASSWORD
                      TextField(
                        controller: passwordController,
                        enabled: !isLoading,
                        obscureText: obscurePassword,
                        textInputAction: TextInputAction.done,
                        autofillHints: const [AutofillHints.password],
                        onSubmitted: (_) => handleLogin(),
                        decoration: InputDecoration(
                          labelText: "Password",
                          prefixIcon: const Icon(Icons.lock_outline),
                          border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(12),
                          ),
                          suffixIcon: IconButton(
                            icon: Icon(
                              obscurePassword
                                  ? Icons.visibility_off
                                  : Icons.visibility,
                            ),
                            onPressed: () {
                              setState(() {
                                obscurePassword = !obscurePassword;
                              });
                            },
                          ),
                        ),
                      ),

                      const SizedBox(height: 10),

                      // FORGOT PASSWORD
                      Align(
                        alignment: Alignment.centerRight,
                        child: TextButton(
                          onPressed: () {
                            Navigator.push(
                              context,
                              MaterialPageRoute(
                                builder: (_) =>
                                    const ForgotPasswordScreen(),
                              ),
                            );
                          },
                          child: const Text(
                            "Forgot Password?",
                            style: TextStyle(fontSize: 13),
                          ),
                        ),
                      ),

                      // ----------------------------
                      // ERROR MESSAGE
                      // ----------------------------
                      if (errorMessage != null)
                        Container(
                          width: double.infinity,
                          padding: const EdgeInsets.all(10),
                          margin: const EdgeInsets.only(top: 5, bottom: 10),
                          decoration: BoxDecoration(
                            color: Colors.red.shade50,
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: Text(
                            errorMessage!,
                            style: TextStyle(
                              color: Colors.red.shade700,
                              fontSize: 13,
                            ),
                          ),
                        ),

                      const SizedBox(height: 10),

                      // LOGIN BUTTON
                      SizedBox(
                        width: double.infinity,
                        height: 50,
                        child: ElevatedButton(
                          onPressed: isLoading ? null : handleLogin,
                          style: ElevatedButton.styleFrom(
                            backgroundColor: primaryColor,
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(12),
                            ),
                          ),
                          child: isLoading
                              ? const CircularProgressIndicator(
                                  color: Colors.white,
                                )
                              : const Text(
                                  "Login",
                                  style: TextStyle(
                                    fontSize: 16,
                                    fontWeight: FontWeight.bold,
                                    color: Colors.white,
                                  ),
                                ),
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 20),

                // REGISTER
                Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const Text("Don't have an account?"),
                    TextButton(
                      onPressed: () {
                        Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (_) => const RegisterScreen(),
                          ),
                        );
                      },
                      child: const Text("Register"),
                    ),
                  ],
                ),

                // Guest mode: the one thing the app can do with no session at
                // all — file a report into the offline outbox. Same destination
                // as the expired-session gate, so a first-time user gets the
                // same explanation instead of being stuck on this form.
                TextButton(
                  onPressed: () => Navigator.pushNamed(context, '/guest'),
                  child: const Text(
                    "Just want to report? Continue as guest",
                    style: TextStyle(fontSize: 13),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}