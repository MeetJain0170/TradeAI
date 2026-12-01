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
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function switchMode(next: Mode) {
    setMode(next);
    setPassword("");
    setConfirmPassword("");
    setError(null);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = email.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      setError("Enter a valid email address.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (mode === "signup" && password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      if (mode === "signin") {
        await loginUser(trimmed, password);
      } else {
        await registerUser(trimmed, password, trimmed.split("@")[0] || "Trader");
      }
      onAuthenticated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="tr-shell flex min-h-screen items-center justify-center px-4 py-12">
      <div className="tr-surface w-full max-w-[400px] p-8 shadow-[0_8px_32px_rgba(0,0,0,0.28)]">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div
              className="flex h-8 w-8 items-center justify-center rounded-md text-xs font-bold"
              style={{ backgroundColor: "var(--accent)", color: "var(--accent-ink)" }}
            >
              TA
            </div>
            <span className="font-editorial text-xl font-semibold tracking-tight">
              TradeAI
            </span>
          </div>
          <span
            title={apiUrl}
            className="inline-flex items-center gap-1.5 text-xs font-medium"
            style={{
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
            {health === "online" ? "API Online" : health === "offline" ? "API Offline" : "Checking"}
          </span>
        </div>

        <h1 className="font-editorial mt-6 text-2xl font-semibold tracking-tight">
          {mode === "signin" ? "Sign in to your desk" : "Create your TradeAI account"}
        </h1>
        <p className="mt-1.5 text-sm" style={{ color: "var(--text-secondary)" }}>
          {mode === "signin"
            ? "Access multi-agent stock research, backtesting, and paper trading."
            : "Set up your persistent paper desk and AI research workspace."}
        </p>

        <div
          className="mt-6 grid grid-cols-2 border-b"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <button
            type="button"
            onClick={() => switchMode("signin")}
            className="pb-2.5 text-sm font-medium transition"
            style={{
              borderBottom: mode === "signin" ? "2px solid var(--accent)" : "2px solid transparent",
              color: mode === "signin" ? "var(--text-primary)" : "var(--text-secondary)",
            }}
          >
            Sign in
          </button>
          <button
            type="button"
            onClick={() => switchMode("signup")}
            className="pb-2.5 text-sm font-medium transition"
            style={{
              borderBottom: mode === "signup" ? "2px solid var(--accent)" : "2px solid transparent",
              color: mode === "signup" ? "var(--text-primary)" : "var(--text-secondary)",
            }}
          >
            Create account
          </button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-6 space-y-4">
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

          <div>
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
                className="text-xs font-medium hover:underline"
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
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 8 characters"
              className="tr-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
            />
          </div>

          {mode === "signup" && (
            <div>
              <label
                htmlFor="auth-confirm"
                className="block text-xs font-medium"
                style={{ color: "var(--text-secondary)" }}
              >
                Confirm password
              </label>
              <input
                id="auth-confirm"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter password"
                className="tr-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
              />
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="rounded-lg border px-3.5 py-2.5 text-xs"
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
            className="tr-btn-primary w-full px-4 py-2.5 text-sm"
          >
            {loading
              ? mode === "signin"
                ? "Signing in…"
                : "Creating account…"
              : mode === "signin"
                ? "Sign in"
                : "Create account"}
          </button>
        </form>
      </div>
    </main>
  );
}
