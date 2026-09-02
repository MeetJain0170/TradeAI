"use client";

import { FormEvent, useState } from "react";
import { loginUser, registerUser } from "@/lib/api";

type Mode = "signin" | "signup";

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

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function resetFields() {
    setPassword("");
    setConfirmPassword("");
    setShowPassword(false);
    setShowConfirmPassword(false);
    setError(null);
  }

  function switchMode(next: Mode) {
    setMode(next);
    resetFields();
  }

  function validate(): string | null {
    const trimmedEmail = email.trim();
    const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    if (!emailPattern.test(trimmedEmail)) {
      return "Enter a valid email address.";
    }

    if (!password) {
      return "Password is required.";
    }

    if (mode === "signup" && password !== confirmPassword) {
      return "Passwords do not match.";
    }

    return null;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const validationError = validate();

    if (validationError) {
      setError(validationError);
      return;
    }

    setError(null);
    setLoading(true);

    try {
      if (mode === "signin") {
        await loginUser(email.trim(), password);
      } else {
        await registerUser(
          email.trim(),
          password,
          confirmPassword,
        );
      }

      onAuthenticated();
    } catch (err) {
      console.error(err);

      setError(
        err instanceof Error
          ? err.message
          : mode === "signin"
            ? "Unable to sign in."
            : "Unable to create account.",
      );
    } finally {
      setLoading(false);
    }
  }

  const statusColor =
    health === "online"
      ? "#34d399"
      : health === "checking"
        ? "#f5a623"
        : "#f87171";

  const statusLabel =
    health === "online"
      ? "Online"
      : health === "checking"
        ? "Checking\u2026"
        : "Offline";

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden bg-[#05070a] px-4 py-12 text-white sm:px-6">
      {/* ================================================================
          AMBIENT BACKGROUND — grid texture + drifting glass-light orbs
      ================================================================= */}
      <div className="pointer-events-none absolute inset-0">
        <div
          className="absolute inset-0 opacity-[0.05]"
          style={{
            backgroundImage:
              "linear-gradient(to right, #ffffff 1px, transparent 1px), linear-gradient(to bottom, #ffffff 1px, transparent 1px)",
            backgroundSize: "42px 42px",
          }}
        />
        <div
          className="orb-emerald absolute -left-24 top-[-10%] h-[26rem] w-[26rem] rounded-full opacity-30 blur-[110px]"
          style={{ background: "radial-gradient(circle, #34d399, transparent 70%)" }}
        />
        <div
          className="orb-cyan absolute bottom-[-15%] right-[-10%] h-[24rem] w-[24rem] rounded-full opacity-20 blur-[110px]"
          style={{ background: "radial-gradient(circle, #22d3ee, transparent 70%)" }}
        />
        <div
          className="absolute inset-0"
          style={{
            background:
              "radial-gradient(ellipse at 50% 40%, transparent 30%, #05070a 90%)",
          }}
        />
      </div>

      <div className="relative z-10 w-full max-w-md animate-card-in">
        {/* ==============================================================
            BRANDING
        =============================================================== */}
        <div className="mb-8 text-center">
          <div className="flex items-center justify-center gap-3">
            {/* TraderAI Logo */}
            <span className="relative flex h-10 w-10 items-center justify-center">
              <span className="logo-glow absolute inset-0 rounded-xl bg-emerald-400/30 blur-md" />
              <span className="relative flex h-10 w-10 items-center justify-center rounded-xl border border-emerald-400/25 bg-white/[0.04] shadow-[0_0_0_1px_rgba(255,255,255,0.02)] backdrop-blur-xl">
                <svg
                  width="21"
                  height="21"
                  viewBox="0 0 24 24"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                  aria-hidden="true"
                >
                  <path
                    d="M4 17L8 13L12 15L19 7"
                    stroke="#34d399"
                    strokeWidth="2.2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                  <path
                    d="M16 7H19V10"
                    stroke="#34d399"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                  <circle cx="8" cy="13" r="1.5" fill="#34d399" />
                  <circle cx="12" cy="15" r="1.5" fill="#34d399" />
                </svg>
              </span>
            </span>

            <h1 className="text-2xl font-semibold tracking-tight text-white">
              TraderAI
            </h1>

            <span className="rounded-full border border-white/10 bg-white/[0.03] px-2.5 py-1 text-[11px] font-medium text-white/40 backdrop-blur-xl">
              DEV
            </span>
          </div>

          <p className="mt-2.5 text-[13px] text-white/40">
            AI-native algorithmic trading operating system
          </p>
        </div>

        {/* ==============================================================
            AUTH CARD
        =============================================================== */}
        <section className="relative rounded-2xl border border-white/[0.08] bg-white/[0.03] p-6 shadow-[0_8px_40px_-12px_rgba(0,0,0,0.6)] backdrop-blur-2xl sm:p-7">
          {/* faint top sheen */}
          <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/25 to-transparent" />

          {/* Mode selector */}
          <div className="relative mb-6 grid grid-cols-2 rounded-xl border border-white/[0.06] bg-black/30 p-1">
            <div
              className="absolute inset-y-1 left-1 w-[calc(50%-4px)] rounded-lg bg-emerald-400/90 shadow-[0_0_16px_-2px_rgba(52,211,153,0.6)] transition-transform duration-300 ease-[cubic-bezier(.16,1,.3,1)]"
              style={{
                transform: mode === "signup" ? "translateX(100%)" : "translateX(0%)",
              }}
            />

            <button
              type="button"
              onClick={() => switchMode("signin")}
              className={`relative z-10 rounded-lg py-2 text-sm font-medium outline-none transition-colors duration-200 focus-visible:ring-2 focus-visible:ring-emerald-400/50 ${
                mode === "signin" ? "text-black" : "text-white/50 hover:text-white/80"
              }`}
            >
              Sign in
            </button>

            <button
              type="button"
              onClick={() => switchMode("signup")}
              className={`relative z-10 rounded-lg py-2 text-sm font-medium outline-none transition-colors duration-200 focus-visible:ring-2 focus-visible:ring-emerald-400/50 ${
                mode === "signup" ? "text-black" : "text-white/50 hover:text-white/80"
              }`}
            >
              Create account
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {/* =========================================================
                EMAIL
            ========================================================== */}
            <div>
              <label className="text-[12px] font-medium text-white/45" htmlFor="email">
                Email
              </label>

              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
                placeholder="you@example.com"
                className="input-glass mt-2 w-full rounded-lg border border-white/10 bg-black/25 px-3 py-3 text-sm text-white outline-none backdrop-blur-xl transition-all duration-200 placeholder:text-white/20 focus:border-emerald-400/50 focus:bg-black/35 focus:ring-2 focus:ring-emerald-400/10"
              />
            </div>

            {/* =========================================================
                PASSWORD
            ========================================================== */}
            <div>
              <label className="text-[12px] font-medium text-white/45" htmlFor="password">
                Password
              </label>

              <div className="relative mt-2">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  autoComplete={mode === "signin" ? "current-password" : "new-password"}
                  placeholder="**********"
                  className="input-glass w-full rounded-lg border border-white/10 bg-black/25 px-3 py-3 pr-11 text-sm text-white outline-none backdrop-blur-xl transition-all duration-200 placeholder:text-white/20 focus:border-emerald-400/50 focus:bg-black/35 focus:ring-2 focus:ring-emerald-400/10"
                />

                <button
                  type="button"
                  onClick={() => setShowPassword((current) => !current)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  title={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-md text-white/35 outline-none transition-all duration-150 hover:bg-emerald-400/10 hover:text-emerald-300 focus-visible:ring-2 focus-visible:ring-emerald-400/50 active:scale-90"
                >
                  {showPassword ? (
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                      <path d="M3 3L21 21" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
                      <path d="M10.6 10.7A2 2 0 0 0 13.3 13.4" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
                      <path d="M9.9 5.2C10.6 5.1 11.3 5 12 5C17.2 5 20.6 9.4 21.5 12C21.1 13.1 20.2 14.8 18.6 16.2" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                      <path d="M6.2 6.2C4.4 7.5 3.3 9.4 2.5 12C3.4 14.6 6.8 19 12 19C13.2 19 14.3 18.8 15.3 18.4" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  ) : (
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                      <path d="M2.5 12C3.4 9.4 6.8 5 12 5C17.2 5 20.6 9.4 21.5 12C20.6 14.6 17.2 19 12 19C6.8 19 3.4 14.6 2.5 12Z" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                      <circle cx="12" cy="12" r="3" stroke="currentColor" strokeWidth="1.7" />
                    </svg>
                  )}
                </button>
              </div>
            </div>

            {/* =========================================================
                CONFIRM PASSWORD
            ========================================================== */}
            {mode === "signup" && (
              <div className="animate-field-in">
                <label className="text-[12px] font-medium text-white/45" htmlFor="confirm-password">
                  Confirm password
                </label>

                <div className="relative mt-2">
                  <input
                    id="confirm-password"
                    type={showConfirmPassword ? "text" : "password"}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    required
                    autoComplete="new-password"
                    placeholder="**********"
                    className="input-glass w-full rounded-lg border border-white/10 bg-black/25 px-3 py-3 pr-11 text-sm text-white outline-none backdrop-blur-xl transition-all duration-200 placeholder:text-white/20 focus:border-emerald-400/50 focus:bg-black/35 focus:ring-2 focus:ring-emerald-400/10"
                  />

                  <button
                    type="button"
                    onClick={() => setShowConfirmPassword((current) => !current)}
                    aria-label={showConfirmPassword ? "Hide confirmation password" : "Show confirmation password"}
                    title={showConfirmPassword ? "Hide password" : "Show password"}
                    className="absolute right-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-md text-white/35 outline-none transition-all duration-150 hover:bg-emerald-400/10 hover:text-emerald-300 focus-visible:ring-2 focus-visible:ring-emerald-400/50 active:scale-90"
                  >
                    {showConfirmPassword ? (
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                        <path d="M3 3L21 21" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
                        <path d="M10.6 10.7A2 2 0 0 0 13.3 13.4" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
                        <path d="M9.9 5.2C10.6 5.1 11.3 5 12 5C17.2 5 20.6 9.4 21.5 12C21.1 13.1 20.2 14.8 18.6 16.2" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                        <path d="M6.2 6.2C4.4 7.5 3.3 9.4 2.5 12C3.4 14.6 6.8 19 12 19C13.2 19 14.3 18.8 15.3 18.4" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                    ) : (
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                        <path d="M2.5 12C3.4 9.4 6.8 5 12 5C17.2 5 20.6 9.4 21.5 12C20.6 14.6 17.2 19 12 19C6.8 19 3.4 14.6 2.5 12Z" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                        <circle cx="12" cy="12" r="3" stroke="currentColor" strokeWidth="1.7" />
                      </svg>
                    )}
                  </button>
                </div>
              </div>
            )}

            {/* =========================================================
                ERROR
            ========================================================== */}
            {error && (
              <div className="animate-field-in flex items-start gap-2 rounded-lg border border-red-400/20 bg-red-400/[0.06] px-3 py-2.5 text-sm text-red-300 backdrop-blur-xl">
                <span className="mt-[3px] h-1.5 w-1.5 shrink-0 rounded-full bg-red-400" />
                <span>{error}</span>
              </div>
            )}

            {/* =========================================================
                SUBMIT
            ========================================================== */}
            <button
              type="submit"
              disabled={loading}
              className="group relative w-full overflow-hidden rounded-lg border border-emerald-300/30 bg-emerald-400/90 px-4 py-3 text-sm font-semibold text-black outline-none transition-all duration-200 hover:bg-emerald-300 hover:shadow-[0_0_24px_-4px_rgba(52,211,153,0.55)] focus-visible:ring-2 focus-visible:ring-emerald-400/50 focus-visible:ring-offset-2 focus-visible:ring-offset-[#05070a] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:shadow-none"
            >
              <span className={loading ? "animate-pulse" : ""}>
                {loading
                  ? mode === "signin"
                    ? "Signing in\u2026"
                    : "Creating account\u2026"
                  : mode === "signin"
                    ? "Sign in"
                    : "Create account"}
              </span>
            </button>
          </form>

          {/* ===============================================================
              BACKEND STATUS
          ================================================================ */}
          <div className="mt-6 border-t border-white/[0.06] pt-5">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-medium text-white/45">Backend</span>

              <div className="flex items-center gap-2">
                <span className="relative flex h-2 w-2">
                  {health !== "offline" && (
                    <span
                      className="absolute inline-flex h-full w-full animate-ping rounded-full opacity-60"
                      style={{ backgroundColor: statusColor }}
                    />
                  )}
                  <span
                    className="relative inline-flex h-2 w-2 rounded-full"
                    style={{ backgroundColor: statusColor }}
                  />
                </span>

                <span className="text-xs text-white/45">{statusLabel}</span>
              </div>
            </div>

            <p className="mt-2 truncate text-[11px] text-white/25">{apiUrl}</p>
          </div>
        </section>

        <p className="mt-5 text-center text-xs text-white/25">
          JWT authentication is handled automatically. No manual token pasting required.
        </p>
      </div>

      <style jsx>{`
        @keyframes cardIn {
          from {
            opacity: 0;
            transform: translateY(16px) scale(0.97);
          }
          to {
            opacity: 1;
            transform: translateY(0) scale(1);
          }
        }
        @keyframes fieldIn {
          from {
            opacity: 0;
            transform: translateY(-4px);
          }
          to {
            opacity: 1;
            transform: translateY(0);
          }
        }
        @keyframes drift1 {
          0%,
          100% {
            transform: translate(0, 0);
          }
          50% {
            transform: translate(30px, -24px);
          }
        }
        @keyframes drift2 {
          0%,
          100% {
            transform: translate(0, 0);
          }
          50% {
            transform: translate(-28px, 22px);
          }
        }
        @keyframes logoGlow {
          0%,
          100% {
            opacity: 0.25;
            transform: scale(1);
          }
          50% {
            opacity: 0.5;
            transform: scale(1.12);
          }
        }
        .animate-card-in {
          animation: cardIn 0.7s cubic-bezier(0.16, 1, 0.3, 1) both;
        }
        .animate-field-in {
          animation: fieldIn 0.25s ease-out both;
        }
        .orb-emerald {
          animation: drift1 16s ease-in-out infinite;
        }
        .orb-cyan {
          animation: drift2 20s ease-in-out infinite;
        }
        .logo-glow {
          animation: logoGlow 3.2s ease-in-out infinite;
        }
        @media (prefers-reduced-motion: reduce) {
          .animate-card-in,
          .animate-field-in,
          .orb-emerald,
          .orb-cyan,
          .logo-glow {
            animation: none !important;
          }
        }
      `}</style>
    </main>
  );
}