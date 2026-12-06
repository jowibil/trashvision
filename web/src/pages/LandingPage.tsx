import Navbar from "../components/shared/navbar";
import StepCard from "../components/landing/StepsCard";
import Footer from "../components/landing/Footer";
import MapPlaceholder from "../components/landing/Map";
import heroBg from "@/assets/herobg.png";
import { features, steps } from "../components/landing/LandingIcons";
import FeatureCard from "../components/landing/FeatureCard";
import { Link, useNavigate } from "react-router-dom";
import { useMlInfoState } from "../services/mlInfo";

// Null-safe count for the two "how it's built" figures: a partial or missing
// /info payload must render a dash, never throw on `.toLocaleString()`.
const fmtCount = (n: number | null | undefined) =>
  n == null ? "—" : n.toLocaleString("en-US");

// Layout map for the feature grid: feature index -> column span and size.
// It's static, so it lives at module scope instead of inside the render.
const FEATURE_LAYOUT: { span: string; size: "md" | "lg" }[] = [
  { span: "md:col-span-7", size: "lg" },
  { span: "md:col-span-5", size: "md" },
  { span: "md:col-span-5", size: "md" },
  { span: "md:col-span-7", size: "lg" },
  { span: "md:col-span-7", size: "lg" },
  { span: "md:col-span-5", size: "md" },
];

export default function Landing() {
  // Only the numbers are shown here — no loading/error chrome. If this page
  // ever needs that, destructure status/retry again (see Info.tsx usage).
  const { info } = useMlInfoState();
  const navigate = useNavigate();

  return (
    <div className="font-sans antialiased bg-[#fcfcfc]">
      <Navbar />

      {/* HERO SECTION */}
      <section className="relative min-h-[95dvh] flex items-center pt-8 overflow-hidden" id="hero">
        <div className="absolute inset-0 w-full h-full overflow-hidden z-0">
          <img src={heroBg} alt="Ocean Background" className="w-full h-full object-cover object-bottom scale-110" />
          <div className="absolute inset-0 bg-linear-to-b from-black/40 via-transparent to-transparent" />
        </div>
        <div className="relative z-10 max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-10 w-full">
          <div className="grid lg:grid-cols-2 gap-12 items-center text-left">
            <div>
              <div className="inline-flex items-center gap-2 bg-white/15 backdrop-blur rounded-full px-3 py-1 text-xs text-white font-medium mt-6 border border-white/20">
                <span className="w-1.5 h-1.5 rounded-full bg-green-500 animate-pulse" />
                Environmental Monitoring
              </div>
              {/* Was text-5xl md:text-4xl lg:text-6xl — the heading actually
                  shrank at the md breakpoint before growing again at lg.
                  Now scales up progressively. */}
              <h1 className="text-4xl md:text-5xl lg:text-6xl font-extrabold text-white leading-tight tracking-tight mb-4">
                Protecting <br /> Coastlines with <br />
                <span className="text-cyan-300">Waste</span> Detection
              </h1>
              <p className="text-white/70 text-base sm:text-lg mb-8 max-w-md leading-relaxed">
                TrashVision empowers local government units to detect, map, and respond to shoreline waste —
                automatically and intelligently.
              </p>
              <div className="flex flex-wrap gap-3 mt-8">
                <button
                  type="button"
                  className="bg-white text-blue-800 font-semibold text-sm px-6 py-3 rounded-xl shadow-lg transition-[background-color,transform] duration-200 ease-out hover:bg-blue-50 active:scale-[0.97] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-blue-800"
                  onClick={() => navigate("/portal")}
                >
                  Open Forecast
                </button>
              </div>
            </div>
            <div className="flex justify-center lg:justify-end">
              <MapPlaceholder />
            </div>
          </div>
        </div>

        <div className="absolute bottom-0 left-0 right-0 leading-0">
          <svg viewBox="0 0 1440 80" preserveAspectRatio="none" className="w-full h-16 md:h-24">
            <path d="M0 80L1440 80L1440 30Q1080 80 720 30Q360 -20 0 30Z" fill="white" />
          </svg>
        </div>
      </section>

      {/* FEATURES SECTION */}
      <section className="py-24 md:py-32" id="features">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-left mb-12">
          <h3 className="text-sm font-bold uppercase text-[#005D90]">Core Features</h3>
          <p className="text-[#0B1C30] text-4xl sm:text-5xl lg:text-6xl font-bold">
            Everything Your LGU Needs
            <br /> to Monitor Coastal Waste
          </p>
        </div>
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {/* Asymmetric 12-col bento instead of a flat 3-equal-column grid;
              each card carries its own border/radius rather than relying on
              a shared "gap-px divider line" background trick. */}
          <div className="grid grid-cols-1 md:grid-cols-12 gap-6">
            {features.map((feature, index) => {
              const layout = FEATURE_LAYOUT[index] ?? { span: "md:col-span-6", size: "md" as const };
              return (
                <div key={feature.title} className={layout.span}>
    <FeatureCard {...feature} size={layout.size} />
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* HOW IT WORKS SECTION */}
      <section className="py-20 bg-[#EFF4FF]" id="hiw">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <h3 className="text-3xl sm:text-4xl font-bold text-gray-900 text-center mb-16">
            From Drone to Decision in 3 Simple Steps
          </h3>
          {/* Kept as 3 equal columns intentionally: this is a numbered,
              order-dependent process connected by a single line, not a set
              of interchangeable feature cards — the banned pattern this
              skill targets is the latter. */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-12 relative">
            <div className="hidden sm:block absolute top-10 left-[20%] right-[20%] h-px border-t-2 border-dashed border-blue-200 z-0" />
            {steps.map((s, i) => (
              <StepCard key={s.title} step={i + 1} {...s} />
            ))}
          </div>
        </div>
      </section>

      {/* HOW IT'S BUILT: two honest numbers from the same /info endpoint the
          portal Info page uses. Deliberately quiet, DOM-static until numbers
          resolve — no section entry animation. */}
      <section className="py-20 bg-white" id="built">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8">
          <h3 className="text-3xl sm:text-4xl font-bold text-gray-900 text-center mb-12">
            How the Model Is Built
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
            <div className="rounded-xl border border-slate-200 p-6 text-left">
              <p className="text-4xl font-extrabold text-[#005D90] tabular-nums">
                {fmtCount(info?.dataset?.total_images)}
              </p>
              <p className="font-medium text-gray-900 mt-2 text-sm">Images the model was trained on</p>
              <p className="text-xs text-gray-500 mt-1">
                Fixed at training time (Roboflow YOLOv8 export; 5 waste classes).
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 p-6 text-left">
              <p className="text-4xl font-extrabold text-[#005D90] tabular-nums">
                {fmtCount(info?.verified_reports_contributed)}
              </p>
              <p className="font-medium text-gray-900 mt-2 text-sm">Verified reports contributed</p>
              <p className="text-xs text-gray-500 mt-1">
                Counted live from the database — not used in training.
              </p>
            </div>
          </div>
          <p className="text-center text-sm text-gray-500 pt-4">
            Detections are deduplicated in two DBSCAN passes before they are ever
            counted, and map colors come from a density-based Clean Coast Index —
            never from raw guesswork.{" "}
            <Link
              to="/info"
              className="font-semibold text-[#005D90] underline-offset-2 hover:underline"
            >
              Read the full methodology
            </Link>
          </p>
        </div>
      </section>

      {/* CTA SECTION */}
      <section
        id="about"
        className="py-24 text-center text-white bg-linear-135 from-[#1a56db] to-[#0d9488]"
      >
        <div className="max-w-2xl mx-auto px-4">
          {/* Second CTA used to be a copy of the hero's "Open Forecast" button —
              same label, same destination, no new information 3,000px later.
              It now closes the trust loop instead: "do I believe these
              numbers?" → the methodology page. Portal entry lives in the
              navbar and the hero, so the funnel survives the scroll. */}
          <h3 className="text-3xl sm:text-4xl md:text-5xl font-extrabold mb-4">See exactly how a frame becomes an alert</h3>
          <p className="text-white/80 mb-8 text-base">
            Every threshold on the methodology page is served from the code that
            computes with it: the two de-duplication stages and their radii, the
            Clean Coast Index, and the limits we haven't solved yet.
          </p>
          <Link
            to="/info"
            className="inline-block bg-white text-blue-700 font-bold text-sm px-8 py-3.5 mt-8 rounded-xl shadow-lg transition-[background-color,transform] duration-200 ease-out hover:bg-blue-50 active:scale-[0.97] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-blue-700"
          >
            Read the methodology
          </Link>
        </div>
      </section>
      <Footer />
    </div>
  );
}