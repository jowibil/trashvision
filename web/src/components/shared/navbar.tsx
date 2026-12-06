import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import api from "../../api/axios";
import TVLogo from "@/assets/LOGO.png";
import { Eye } from "lucide-react";
import { EyeOff } from "lucide-react";
import { Lock } from "lucide-react";
import toast from "react-hot-toast";
// Decode the currently stored token so a denied login can wipe stale
// credentials left by it (see onAuthSubmit's non-admin branch).
import { getUserFromToken } from "../../services/tokenHelper";

// Static nav config — defined once, outside the render.
const NAV_LINKS = [
  { name: "Home", href: "#hero" },
  { name: "Features", href: "#features" },
  { name: "How It Works", href: "#hiw" },
  { name: "About", href: "#about" },
  { name: "Docs", href: "/info" },
];

/**
 * In-page anchors must stay plain <a> so the browser handles hash scrolling;
 * page-level links (Docs → /info) need router navigation. One component keeps
 * both nav surfaces (desktop pill row, mobile menu) in sync.
 */
function NavEntry({
  link,
  className,
  onClick,
}: {
  link: (typeof NAV_LINKS)[number];
  className: string;
  onClick?: () => void;
}) {
  return link.href.startsWith("/") ? (
    <Link to={link.href} className={className} onClick={onClick}>
      {link.name}
    </Link>
  ) : (
    <a href={link.href} className={className} onClick={onClick}>
      {link.name}
    </a>
  );
}

const MAX_LOGIN_ATTEMPTS = 5;
const LOCKOUT_MS = 30_000;

export default function Navbar() {
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    const notice = sessionStorage.getItem("trashvision:auth-notice") ?? location.state?.authNotice;
    sessionStorage.removeItem("trashvision:auth-notice");
    if (location.state?.signOut) {
      localStorage.removeItem("token");
      localStorage.removeItem("role");
      localStorage.removeItem("user_name");
      sessionStorage.clear();
    }
    if (notice === "signed-out") toast.success("Signed out.", { id: "auth-notice" });
    if (notice === "admin-required") toast.error("Admin access is required. Sign in with an admin account.", { id: "auth-notice" });
    if (notice === "session-expired") toast.error("Your session expired. Sign in again.", { id: "auth-notice" });
    if (location.state?.authNotice || location.state?.signOut) {
      navigate(`${location.pathname}${location.search}${location.hash}`, { replace: true, state: null });
    }
  }, [location, navigate]);
  const [menuOpen, setMenuOpen] = useState(false);
  const [showAdminHint, setShowAdminHint] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [loginAttempts, setLoginAttempts] = useState(0);
  const [isLocked, setIsLocked] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [loginError, setLoginError] = useState("");

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 50);
    window.addEventListener("scroll", handleScroll);
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  const onAuthSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (isLocked) {
      setLoginError("Too many attempts. Please wait before trying again.");
      return;
    }

    if (loginAttempts >= MAX_LOGIN_ATTEMPTS) {
      setIsLocked(true);
      setLoginError("Too many attempts. Please wait 30 seconds and try again.");
      setTimeout(() => {
        setIsLocked(false);
        setLoginAttempts(0);
      }, LOCKOUT_MS);
      return;
    }

    setLoginError("");
    setLoading(true);

    try {
      const response = await api.post("/auth/login", { email, password });

      const { access_token, user } = response.data;
      const { role, name } = user;

      // Persist credentials ONLY after the role check passes. Writing them
      // first made a denied community login leak its username into public
      // portal views (Dashboard header reads user_name || "Guest") and kept
      // the axios interceptor sending the non-admin token.
      if (role.toLowerCase() === "admin") {
        localStorage.setItem("token", access_token);
        localStorage.setItem("role", role);
        localStorage.setItem("user_name", name);

        setShowAdminHint(false);
        setLoginAttempts(0);
        setEmail("");
        setPassword("");

        toast.success(`Welcome, ${name}`);
        navigate("/portal");
      } else {
        // Denied: also clear any stored credentials belonging to this SAME
        // (non-admin) account so it doesn't linger from a previous attempt,
        // while an unrelated, still-valid admin session stays intact.
        const storedUser = getUserFromToken();
        if (storedUser?.name === name) {
          localStorage.removeItem("token");
          localStorage.removeItem("role");
          localStorage.removeItem("user_name");
        }

        setEmail("");
        setPassword("");

        setLoginError("This account doesn’t have admin access.");
      }
    } catch (error: any) {
      if (error.response?.status === 429) {
        setIsLocked(true);
        setLoginError("Too many sign-in requests. Please wait before trying again.");
        setTimeout(() => setIsLocked(false), LOCKOUT_MS);
      } else {
        setLoginAttempts((prev) => prev + 1);
        const detail: unknown = error.response?.data?.detail;
        setLoginError(typeof detail === "string" ? detail : "Couldn't sign in. Check your connection and try again.");
      }

      // Failed attempt: empty the form so denied/rejected credentials
      // don't sit in the fields.
      setEmail("");
      setPassword("");
    } finally {
      setLoading(false);
    }
  };

  return (
    <nav
      className={`fixed top-0 left-0 right-0 z-50 transition-all duration-500 ${
        scrolled ? "bg-white/80 backdrop-blur-xl border-b border-slate-200 py-2 shadow-sm" : "bg-transparent py-5"
      }`}
    >
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          <button
            type="button"
            className="flex items-center gap-2 cursor-pointer"
            onClick={() => navigate("/")}
          >
            <img src={TVLogo} alt="Logo" className="w-8 h-8 md:w-10 md:h-10" />
            <span className={`font-bold text-lg md:text-xl tracking-tight ${scrolled ? "text-slate-900" : "text-white"}`}>
              TrashVision
            </span>
          </button>

          {/* Desktop Nav */}
          <div
            // gap-0.5 + px-3 (not gap-1/px-4): the row gained a fifth item
            // (Docs) and has to share 768px with the logo, the portal button
            // and the admin lock.
            className={`hidden md:flex items-center gap-0.5 rounded-full px-2 py-1 backdrop-blur-md ${
              scrolled ? "bg-slate-100/50 border border-slate-200" : "bg-white/5 border border-white/10"
            }`}
          >
            {NAV_LINKS.map((link) => (
              <NavEntry
                key={link.name}
                link={link}
                className={`text-sm font-medium px-3 py-2 rounded-full whitespace-nowrap transition-all ${
                  scrolled ? "text-slate-600 hover:text-blue-600" : "text-white/80 hover:text-white"
                }`}
              />
            ))}
          </div>

          {/* Right side Actions */}
          <div className="flex items-center gap-2 md:gap-4">
            <button
              type="button"
              className={`hidden md:flex w-9 h-9 items-center justify-center rounded-lg transition-all ${
                // Was text-white/20 on the transparent nav state — nearly
                // invisible against a light hero image. Bumped to /60 so
                // the admin-login affordance is actually discoverable.
                scrolled ? "text-slate-400 hover:bg-slate-100" : "text-white/60 hover:bg-white/10"
              }`}
              onClick={() => setShowAdminHint((prev) => !prev)}
              aria-label="Admin login"
            >
              <Lock size={18} />
            </button>

            {/* Mobile menu button */}
            <button
              type="button"
              className={`md:hidden p-2 rounded-lg border ${
                scrolled ? "text-slate-900 border-slate-200" : "text-white border-white/10"
              }`}
              onClick={() => setMenuOpen((prev) => !prev)}
              aria-label={menuOpen ? "Close menu" : "Open menu"}
            >
              <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                {menuOpen ? <path d="M6 18L18 6M6 6l12 12" /> : <path d="M4 6h16M4 12h16M4 18h16" />}
              </svg>
            </button>
          </div>
        </div>

        {showAdminHint ? (
          <form
            onSubmit={onAuthSubmit}
            className={`absolute right-4 left-4 md:left-auto top-20 md:w-80 backdrop-blur-2xl rounded-2xl p-6 z-50 border shadow-2xl ${
              scrolled ? "bg-[#fcfcfc] border-slate-200" : "bg-slate-900/90 border-white/10"
            }`}
          >
            <h3 className={`font-semibold text-sm mb-1 text-center ${scrolled ? "text-slate-900" : "text-white"}`}>
              Admin Access
            </h3>
            <div className="space-y-3 mt-4">
              <input
                type="email"
                required
                placeholder="Email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={`w-full border rounded-xl px-4 py-2.5 text-sm outline-none focus:ring-2 focus:ring-blue-500/50 ${
                  scrolled ? "bg-slate-50 border-slate-200" : "bg-white/10 border-white/10 text-white"
                }`}
              />

              <div className="relative">
                <div className="relative">
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    placeholder="Password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className={`w-full border rounded-xl px-4 py-2.5 pr-11 text-sm outline-none focus:ring-2 focus:ring-blue-500/50 ${
                      scrolled ? "bg-slate-50 border-slate-200" : "bg-white/10 border-white/10 text-white"
                    }`}
                  />

                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    className={`absolute right-3 top-1/2 -translate-y-1/2 p-1 rounded-md transition-colors ${
                      scrolled ? "text-slate-400 hover:text-slate-600" : "text-white/40 hover:text-white"
                    }`}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>

                {loginAttempts > 0 && loginAttempts < MAX_LOGIN_ATTEMPTS ? (
                  <p className="text-[10px] text-orange-500 font-bold mt-2">
                    Warning: {MAX_LOGIN_ATTEMPTS - loginAttempts} attempts remaining before lockout.
                  </p>
                ) : null}
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full bg-blue-600 hover:bg-blue-700 text-white text-sm font-bold py-3 rounded-xl transition-all disabled:opacity-50"
              >
                {loading ? "Verifying..." : "Log In"}
              </button>
            </div>
            {loginError && <p role="alert" className="text-sm font-medium text-red-800">{loginError}</p>}
          </form>
        ) : null}

        {/* Mobile menu */}
        {menuOpen ? (
          <div
            className={`md:hidden fixed inset-x-4 top-20 backdrop-blur-2xl border rounded-2xl p-4 space-y-2 shadow-2xl ${
              scrolled ? "bg-white/95 border-slate-200" : "bg-slate-900/95 border-white/20"
            }`}
          >
            {NAV_LINKS.map((link) => (
              <NavEntry
                key={link.name}
                link={link}
                onClick={() => setMenuOpen(false)}
                className={`block text-sm px-4 py-3 rounded-xl ${scrolled ? "text-slate-600" : "text-white/80"}`}
              />
            ))}
            <button
              type="button"
              onClick={() => {
                setMenuOpen(false);
                navigate("/portal");
              }}
              className="mt-1 w-full rounded-xl bg-blue-600 py-3 text-sm font-bold text-white transition-colors hover:bg-blue-700"
            >
              Open Portal
            </button>
            <hr className="border-white/10 my-2" />
            <button
              type="button"
              onClick={() => {
                setShowAdminHint(true);
                setMenuOpen(false);
              }}
              className="flex items-center gap-2 w-full text-sm px-4 py-3 rounded-xl text-blue-400 font-medium"
            >
              <Lock size={16} /> Admin Login
            </button>
          </div>
        ) : null}
      </div>
    </nav>
  );
}