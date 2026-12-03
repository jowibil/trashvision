import 'package:flutter/material.dart';
import 'package:TrashVision/screens/login_screen.dart';
import '../config/legal_content.dart';
import '../config/theme.dart';
import '../services/api_client.dart' show userMessage;
import '../services/auth_service.dart';
import '../services/sync_services.dart';
import '../utils/auth_validators.dart';
import 'home_shell.dart';
import 'verify_email_screen.dart';

class RegisterScreen extends StatefulWidget {
  const RegisterScreen({super.key});

  @override
  State<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends State<RegisterScreen> {
  final nameController = TextEditingController();
  final emailController = TextEditingController();
  final passwordController = TextEditingController();

  final auth = AuthService();

  bool isLoading = false;
  bool obscurePassword = true;

  /// The acceptance is required locally AND recorded server-side now: the app
  /// sends [legalVersion] with the request, so the backend stores which
  /// version of the Terms/Privacy the user agreed to instead of trusting a
  /// checkbox it never sees.
  bool acceptedTerms = false;

  String? errorMessage;

  Future<void> handleRegister() async {
    // Guards the keyboard "done" path: the button is disabled while loading,
    // but onSubmitted can still fire and would start a second request.
    if (isLoading) return;

    setState(() {
      isLoading = true;
      errorMessage = null;
    });

    final name = nameController.text.trim();
    final email = emailController.text.trim();
    // Never trim a password: a leading/trailing space is part of it, and the
    // backend stores it untrimmed too.
    final password = passwordController.text;

    final validationError = validateRegistration(
      name: name,
      email: email,
      password: password,
      acceptedTerms: acceptedTerms,
    );

    if (validationError != null) {
      setState(() {
        isLoading = false;
        errorMessage = validationError;
      });
      return;
    }

    try {
      final token = await auth.register(
        name,
        email,
        password,
        acceptedTermsVersion: legalVersion,
      );

      if (!mounted) return;

      if (token != null) {
        // Captured before navigating: this screen's own context is gone once
        // HomeShell replaces the route, but these root-owned objects survive.
        final navigator = Navigator.of(context);
        final messenger = ScaffoldMessenger.of(context);

        // A session exists now, so anything queued in guest mode can be
        // claimed and uploaded. Fire-and-forget, exactly like login.
        SyncService().syncOutbox();

        messenger.showSnackBar(
          SnackBar(
            content: const Text("Account created"),
            action: SnackBarAction(
              label: "Verify email",
              onPressed: () => navigator.push(
                MaterialPageRoute(
                  builder: (_) => VerifyEmailScreen(email: email),
                ),
              ),
            ),
          ),
        );

        // Registration signs the user in (the API returns a token), so skip
        // the old "register, then retype your password" detour.
        navigator.pushAndRemoveUntil(
          MaterialPageRoute(builder: (_) => const HomeShell()),
          (route) => false,
        );
      } else {
        setState(() {
          errorMessage = "Registration failed. Try again.";
        });
      }
    } catch (e) {
      // userMessage() returns known-safe text; the backend's 4xx `detail`
      // (e.g. duplicate email) still comes through as-is.
      debugPrint("Register error: $e");
      if (!mounted) return;
      setState(() {
        errorMessage = userMessage(e);
      });
    } finally {
      if (mounted) setState(() => isLoading = false);
    }
  }

  /// Inline link inside the acceptance row. Opens the document above this
  /// screen; back returns to the half-filled form.
  Widget _legalLink(String label, String route) {
    return TextButton(
      onPressed: () => Navigator.pushNamed(context, route),
      style: TextButton.styleFrom(
        padding: EdgeInsets.zero,
        minimumSize: Size.zero,
        tapTargetSize: MaterialTapTargetSize.shrinkWrap,
        foregroundColor: primaryBlue,
      ),
      child: Text(
        label,
        style: const TextStyle(
          fontSize: 11.5,
          fontWeight: FontWeight.w800,
          decoration: TextDecoration.underline,
          color: primaryBlue,
        ),
      ),
    );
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
                const SizedBox(height: 30),

                Text(
                  "TrashVision",
                  style: TextStyle(
                    fontSize: 30,
                    fontWeight: FontWeight.bold,
                    color: primaryColor,
                  ),
                ),

                const SizedBox(height: 8),

                const Text(
                  "Create your account",
                  style: TextStyle(fontSize: 16, color: Colors.black54),
                ),

                const SizedBox(height: 30),

                Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(16),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withValues(alpha: 0.05),
                        blurRadius: 12,
                        offset: const Offset(0, 6),
                      ),
                    ],
                  ),
                  child: Column(
                    children: [
                      // Name
                      TextField(
                        controller: nameController,
                        enabled: !isLoading,
                        textCapitalization: TextCapitalization.words,
                        textInputAction: TextInputAction.next,
                        autofillHints: const [AutofillHints.name],
                        maxLength: maxNameLength,
                        decoration: InputDecoration(
                          labelText: "Name",
                          counterText: "",
                          prefixIcon: const Icon(Icons.person_outline),
                          border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(12),
                          ),
                        ),
                      ),

                      const SizedBox(height: 16),

                      // Email
                      TextField(
                        controller: emailController,
                        enabled: !isLoading,
                        keyboardType: TextInputType.emailAddress,
                        textInputAction: TextInputAction.next,
                        autofillHints: const [
                          AutofillHints.newUsername,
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

                      // Password
                      TextField(
                        controller: passwordController,
                        enabled: !isLoading,
                        obscureText: obscurePassword,
                        textInputAction: TextInputAction.done,
                        autofillHints: const [AutofillHints.newPassword],
                        onSubmitted: (_) => handleRegister(),
                        maxLength: maxPasswordLength,
                        decoration: InputDecoration(
                          labelText: "Password",
                          counterText: "",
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

                      // Error message
                      if (errorMessage != null)
                        Container(
                          width: double.infinity,
                          padding: const EdgeInsets.all(10),
                          margin: const EdgeInsets.only(top: 5),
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

                      const SizedBox(height: 14),

                      // Terms acceptance — required, with both documents one
                      // tap away so nobody has to agree to something they
                      // cannot read.
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          SizedBox(
                            width: 24,
                            height: 24,
                            child: Checkbox(
                              value: acceptedTerms,
                              onChanged: isLoading
                                  ? null
                                  : (value) => setState(
                                        () => acceptedTerms = value ?? false,
                                      ),
                              activeColor: primaryColor,
                              materialTapTargetSize:
                                  MaterialTapTargetSize.shrinkWrap,
                            ),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Padding(
                              padding: const EdgeInsets.only(top: 3),
                              child: Wrap(
                                crossAxisAlignment: WrapCrossAlignment.center,
                                children: [
                                  const Text(
                                    "I agree to the ",
                                    style: TextStyle(
                                      fontSize: 11.5,
                                      color: Colors.black54,
                                    ),
                                  ),
                                  _legalLink("Terms of Service", "/legal/terms"),
                                  const Text(
                                    " and ",
                                    style: TextStyle(
                                      fontSize: 11.5,
                                      color: Colors.black54,
                                    ),
                                  ),
                                  _legalLink("Privacy Policy", "/legal/privacy"),
                                  const Text(
                                    ".",
                                    style: TextStyle(
                                      fontSize: 11.5,
                                      color: Colors.black54,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),

                      const SizedBox(height: 14),

                      // Register button
                      SizedBox(
                        width: double.infinity,
                        height: 50,
                        child: ElevatedButton(
                          onPressed: isLoading ? null : handleRegister,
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
                                  "Register",
                                  style: TextStyle(
                                    fontSize: 16,
                                    fontWeight: FontWeight.bold,
                                    color: Colors.white
                                  ),
                                ),
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 20),

                Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const Text("Already have an account?"),
                    TextButton(
                      onPressed: () {
                        Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (_) => const LoginScreen(),
                          ),
                        );
                      },
                      child: const Text("Login"),
                    ),
                  ],
                ),

                const SizedBox(height: 30),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
