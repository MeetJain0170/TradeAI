"use client";

import dynamic from "next/dynamic";
import { FormEvent, useEffect, useState } from "react";
import { loginUser, registerUser } from "@/lib/api";
import { getTheme, setTheme, type ThemeMode } from "@/lib/theme";
import TradeAILogo from "@/components/TradeAILogo";
import Glass3DCard from "@/components/Glass3DCard";
import StaggeredText from "@/components/StaggeredText";

const WebGLMarketField = dynamic(() => import("@/components/WebGLMarketField"), {
  ssr: false,
});

type Mode = "signin" | "signup";

const PLATFORM_PILLARS = [
  {
    kicker: "01 · Multi-Agent AI",
    title: "9-Channel AI Research",
    desc: "Technicals, fundamentals, verified filings, peer benchmarking, macro regime, and backtest validation synthesized with zero hallucinations.",
  },
  {
    kicker: "02 · Quant Regimes",
    title: "Markov, HMM & Jump Models",
    desc: "Causal 3×3 state transition matrices, statistical jump detection, and 5-pod Carver volatility-targeted sizing.",
  },
  {
    kicker: "03 · Global Markets",
    title: "NSE, BSE & Global Equities",
    desc: "Real-time screening, multi-horizon ATR trade ladders, strategy testing, and a persistent human-in-the-loop paper desk.",
  },
];

export default function AuthScreen({
  apiUrl,
  health,
  onAuthenticated,
}: {
  apiUrl: string;
  health: "checking" | "online" | "offline";
  onAuthenticated: () => void;
}) {
  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [passwordFocused, setPasswordFocused] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [theme, setThemeState] = useState<ThemeMode>("dark");

  useEffect(() => {
    setThemeState(getTheme());
  }, []);

  const handleToggleTheme = () => {
    const next: ThemeMode = theme === "dark" ? "light" : "dark";
    setTheme(next);
    setThemeState(next);
  };

  const passwordRules = [
    { key: "len", label: "At least 8 characters", met: password.length >= 8 },
    { key: "upper", label: "At least 1 uppercase letter (A-Z)", met: /[A-Z]/.test(password) },
    { key: "lower", label: "At least 1 lowercase letter (a-z)", met: /[a-z]/.test(password) },
    { key: "digit", label: "At least 1 number (0-9)", met: /[0-9]/.test(password) },
    {
      key: "special",
      label: "At least 1 special character (!@#$%^&*_+-= etc.)",
      met: /[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]/.test(password),
    },
  ];
  const unmetRules = passwordRules.filter((r) => !r.met);

  function switchMode(next: Mode) {
    setMode(next);
    setPassword("");
    setConfirmPassword("");
    setShowPassword(false);
    setShowConfirmPassword(false);
    setPasswordFocused(false);
    setError(null);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = email.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      setError("Enter a valid email address.");
      return;
    }
    if (mode === "signin") {
      if (password.length < 8) {
        setError("Password must be at least 8 characters.");
        return;
      }
    } else {
      if (unmetRules.length > 0) {
        setPasswordFocused(true);
        setError(`Password requirements missing: ${unmetRules.map((r) => r.label).join(", ")}.`);
        return;
      }
      if (password !== confirmPassword) {
        setError("Passwords do not match.");
        return;
      }
    }

    setLoading(true);
    setError(null);
    try {
      if (mode === "signin") {
        await loginUser(trimmed, password);
      } else {
        await registerUser(trimmed, password, confirmPassword);
      }
      onAuthenticated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main
      className="relative min-h-screen overflow-x-clip"
      style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-primary)" }}
    >
      {/* Principle 5: Immersive WebGL 3D Market Topology Hero Backdrop (enters first on Beat 0) */}
      <div className="tr-scroll-atmosphere tr-hero-backdrop-in pointer-events-none fixed inset-0 z-0" aria-hidden="true">
        <div
          className="absolute inset-0"
          style={{
            background:
              theme === "light"
                ? "radial-gradient(ellipse 68% 54% at 18% 24%, rgba(196, 150, 52, 0.20), transparent 68%), radial-gradient(ellipse 58% 52% at 86% 84%, rgba(24, 39, 64, 0.14), transparent 70%)"
                : "radial-gradient(ellipse 72% 58% at 22% 28%, var(--accent-soft), transparent 68%), radial-gradient(ellipse 60% 50% at 85% 80%, rgba(255,255,255,0.025), transparent 70%)",
          }}
        />
        <WebGLMarketField variant="hero" />
      </div>

      {/* Top Navigation Bar aligned to 12-column container (glides in after ribbon backdrop) */}
      <header
        className="tr-header-glide relative z-10 mx-auto flex w-full max-w-[1320px] items-center justify-between px-4 py-4 sm:px-8 sm:py-6"
        style={{ animationDelay: "460ms" }}
      >
        <div className="flex items-center gap-3">
          <TradeAILogo size={40} className="shrink-0" />
          <div>
            <span className="text-[19px] font-bold tracking-tight">TradeAI</span>
            <span
              className="ml-2.5 hidden rounded-md border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-[0.08em] sm:inline-block"
              style={{
                backgroundColor: "var(--glass-tile)",
                borderColor: "var(--glass-border)",
                color: "var(--text-secondary)",
              }}
            >
              Research Desk
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <span
            title={apiUrl}
            className="inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium backdrop-blur-md"
            style={{
              backgroundColor: "var(--glass-tile)",
              borderColor: "var(--glass-border)",
              color:
                health === "online"
                  ? "var(--positive-ink)"
                  : health === "offline"
                    ? "var(--negative-ink)"
                    : "var(--text-secondary)",
            }}
          >
            <span
              className="h-2 w-2 rounded-full"
              style={{
                backgroundColor:
                  health === "online"
                    ? "var(--positive)"
                    : health === "offline"
                      ? "var(--negative)"
                      : "var(--caution)",
              }}
            />
            {health === "online" ? "API Online" : health === "offline" ? "API Offline" : "Checking API"}
          </span>

          <button
            type="button"
            onClick={handleToggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            className="tr-btn-secondary flex h-10 w-10 items-center justify-center sm:h-8 sm:w-8"
          >
            {theme === "dark" ? (
              <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 3v2.25m6.364.386l-1.591 1.591M21 12h-2.25m-.386 6.364l-1.591-1.591M12 18.75V21m-4.773-4.227l-1.591 1.591M5.25 12H3m4.227-4.773L5.636 5.636M15.75 12a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0z" />
              </svg>
            ) : (
              <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21.752 15.002A9.718 9.718 0 0118 15.75c-5.385 0-9.75-4.365-9.75-9.75 0-1.33.266-2.597.748-3.752A9.753 9.753 0 003 11.25C3 16.635 7.365 21 12.75 21a9.753 9.753 0 009.002-5.998z" />
              </svg>
            )}
          </button>
        </div>
      </header>

      {/* Principle 2: 12-Column Responsive Architectural Hero Grid (Sign-in form first on phones) */}
      <div className="relative z-10 mx-auto grid w-full max-w-[1320px] grid-cols-1 items-center gap-8 px-4 pt-2 pb-12 sm:px-8 sm:pt-4 sm:pb-16 lg:min-h-[calc(100vh-100px)] lg:grid-cols-12 lg:gap-12">
        {/* Left 7 Columns - Editorial Value Hierarchy (rises smoothly after WebGL ribbon appears) */}
        <section className="order-2 space-y-6 sm:space-y-8 lg:order-1 lg:col-span-7">
          <div className="tr-hero-rise space-y-5" style={{ animationDelay: "580ms" }}>
            <StaggeredText
              text="From Market Complexity to Financial Clarity."
              as="h1"
              className="tr-type-display-hero max-w-[16ch]"
              staggerMs={48}
            />

            <p
              className="tr-type-supporting tr-hero-rise max-w-[54ch] text-[15.5px]"
              style={{ animationDelay: "740ms" }}
            >
              TradeAI pairs a 9-channel evidence-gated AI research committee with causal Markov
              regime modeling, strategy backtesting, and a persistent human-in-the-loop paper desk.
            </p>
          </div>

          {/* Three Capability Pillars (Zero fake market numbers) */}
          <div className="grid gap-3.5 sm:grid-cols-3">
            {PLATFORM_PILLARS.map((item, idx) => (
              <div
                key={item.kicker}
                className="tr-glass-tile tr-glass-tile-interactive tr-hero-rise p-4 backdrop-blur-xl"
                style={{
                  boxShadow: "var(--glass-shadow)",
                  animationDelay: `${820 + idx * 75}ms`,
                }}
              >
                <div className="tr-micro-label whitespace-nowrap" style={{ color: "var(--accent-primary)" }}>
                  {item.kicker}
                </div>
                <h2 className="mt-2 text-[14.5px] font-semibold tracking-tight">
                  {item.title}
                </h2>
                <p className="mt-1.5 text-[12.5px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  {item.desc}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Right 5 Columns - Real 3D Glassmorphism Auth Surface (first on mobile, rises after ribbon) */}
        <div className="tr-hero-rise order-1 lg:order-2 lg:col-span-5" style={{ animationDelay: "640ms" }}>
          <Glass3DCard as="section" className="mx-auto w-full max-w-[440px] p-5 sm:p-8" maxTiltDeg={1.2}>
            <div className="space-y-1.5">
              <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                Workspace Access
              </div>
              <div key={mode} className="tr-auth-swap space-y-1.5">
                <h2 className="text-[22px] font-bold tracking-tight">
                  {mode === "signin" ? "Sign in to your desk" : "Create your TradeAI account"}
                </h2>
                <p className="tr-type-supporting text-[13.5px]">
                  {mode === "signin"
                    ? "Continue your multi-agent research, strategy tests, and paper portfolio."
                    : "Set up your persistent paper desk and institutional research workspace."}
                </p>
              </div>
            </div>

            {/* Smooth gliding segmented pill */}
            <div
              className="relative mt-6 grid grid-cols-2 rounded-xl border p-1"
              style={{
                backgroundColor: "var(--glass-tile)",
                borderColor: "var(--glass-border)",
              }}
            >
              <span
                aria-hidden="true"
                className="pointer-events-none absolute top-1 bottom-1 left-1 w-[calc(50%-4px)] rounded-lg border transition-transform duration-300"
                style={{
                  transform: mode === "signup" ? "translateX(100%)" : "translateX(0%)",
                  transitionTimingFunction: "cubic-bezier(0.16, 1, 0.3, 1)",
                  backgroundColor: "var(--accent-soft)",
                  borderColor: "var(--accent-ring)",
                }}
              />
              <button
                type="button"
                onClick={() => switchMode("signin")}
                className="relative z-10 min-h-[42px] rounded-lg py-2 text-xs font-semibold transition-colors duration-200 sm:min-h-0"
                style={{
                  color: mode === "signin" ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                Sign in
              </button>
              <button
                type="button"
                onClick={() => switchMode("signup")}
                className="relative z-10 min-h-[42px] rounded-lg py-2 text-xs font-semibold transition-colors duration-200 sm:min-h-0"
                style={{
                  color: mode === "signup" ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                Create account
              </button>
            </div>

            <form onSubmit={(e) => void handleSubmit(e)} className="mt-6">
              <div>
                <label
                  htmlFor="auth-email"
                  className="block text-xs font-medium"
                  style={{ color: "var(--text-secondary)" }}
                >
                  Email address
                </label>
                <input
                  id="auth-email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@company.com"
                  className="tr-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
                />
              </div>

              <div className="mt-4">
                <div className="flex items-center justify-between">
                  <label
                    htmlFor="auth-password"
                    className="block text-xs font-medium"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    Password
                  </label>
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="-mr-2 inline-flex min-h-[36px] items-center px-2 text-xs font-medium hover:underline sm:mr-0 sm:min-h-0 sm:px-0"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
                <input
                  id="auth-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={mode === "signin" ? "current-password" : "new-password"}
                  required
                  value={password}
                  onFocus={() => setPasswordFocused(true)}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                  className="tr-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
                />
                <div
                  className="tr-accordion"
                  data-open={mode === "signup" && (passwordFocused || password.length > 0) ? "true" : "false"}
                  style={{
                    marginTop:
                      mode === "signup" && (passwordFocused || password.length > 0) ? "8px" : "0px",
                  }}
                  aria-hidden={!(mode === "signup" && (passwordFocused || password.length > 0))}
                >
                  <div className="tr-accordion-inner">
                    <div
                      className="rounded-lg border px-3 py-2.5 text-xs space-y-1"
                      style={{
                        backgroundColor: "var(--glass-tile)",
                        borderColor: unmetRules.length === 0 ? "var(--positive)" : "var(--border-subtle)",
                      }}
                    >
                      <div className="font-semibold" style={{ color: "var(--text-primary)" }}>
                        {unmetRules.length === 0 ? "Password meets all requirements" : "Password requirements:"}
                      </div>
                      {passwordRules.map((rule) => (
                        <div
                          key={rule.key}
                          className="flex items-center gap-1.5 text-[11.5px]"
                          style={{
                            color: rule.met ? "var(--positive-ink)" : "var(--text-secondary)",
                          }}
                        >
                          <span>{rule.met ? "✓" : "•"}</span>
                          <span>{rule.label}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* Smooth height & opacity accordion for Confirm Password */}
              <div
                className="tr-accordion"
                data-open={mode === "signup" ? "true" : "false"}
                style={{ marginTop: mode === "signup" ? "16px" : "0px" }}
                aria-hidden={mode !== "signup"}
              >
                <div className="tr-accordion-inner">
                  <div className="flex items-center justify-between">
                    <label
                      htmlFor="auth-confirm"
                      className="block text-xs font-medium"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      Confirm password
                    </label>
                    <button
                      type="button"
                      tabIndex={mode === "signup" ? 0 : -1}
                      onClick={() => setShowConfirmPassword((v) => !v)}
                      className="-mr-2 inline-flex min-h-[36px] items-center px-2 text-xs font-medium hover:underline sm:mr-0 sm:min-h-0 sm:px-0"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      {showConfirmPassword ? "Hide" : "Show"}
                    </button>
                  </div>
                  <input
                    id="auth-confirm"
                    type={showConfirmPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required={mode === "signup"}
                    disabled={mode !== "signup"}
                    tabIndex={mode === "signup" ? 0 : -1}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter password"
                    className="tr-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
                  />
                </div>
              </div>

              {error && (
                <div
                  role="alert"
                  className="tr-auth-swap mt-4 rounded-lg border px-3.5 py-2.5 text-xs"
                  style={{
                    borderColor: "var(--negative)",
                    backgroundColor: "var(--negative-soft)",
                    color: "var(--negative-ink)",
                  }}
                >
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="tr-btn-primary mt-5 min-h-[46px] w-full px-4 py-2.5 text-sm sm:min-h-0"
              >
                <span key={`${mode}-${loading}`} className="tr-auth-swap inline-block">
                  {loading
                    ? mode === "signin"
                      ? "Signing in…"
                      : "Creating account…"
                    : mode === "signin"
                      ? "Sign in to TradeAI"
                      : "Create account"}
                </span>
              </button>
            </form>

            <p className="mt-5 text-center text-[11.5px]" style={{ color: "var(--text-muted)" }}>
              Educational research &amp; paper trading workspace · Not SEBI-registered investment advice
            </p>
          </Glass3DCard>
        </div>
      </div>
    </main>
  );
}
