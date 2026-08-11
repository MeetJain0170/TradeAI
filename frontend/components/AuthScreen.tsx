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

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function resetFields() {
    setPassword("");
    setConfirmPassword("");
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
        await registerUser(email.trim(), password);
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

  return (
    <main className="relative flex min-h-screen items-center justify-center px-6 text-white">
      <div className="tr-ambient" />

      <div className="relative z-10 w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="flex items-center justify-center gap-3">
            <span className="relative flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-blue-500 via-violet-500 to-cyan-400 text-sm font-extrabold text-black">
              T
            </span>
            <h1 className="text-3xl font-extrabold tracking-tight">TraderAI</h1>
            <span className="rounded-full border border-blue-400/30 bg-blue-400/10 px-2.5 py-1 text-xs text-blue-300">
              DEV
            </span>
          </div>
          <p className="mt-2 eyebrow">AI-native algorithmic trading operating system</p>
        </div>

        <section className="glass-panel gradient-border p-6 shadow-2xl">
          <div className="mb-6 flex rounded-lg border border-white/10 bg-white/[0.02] p-1">
            <button
              type="button"
              onClick={() => switchMode("signin")}
              className={`flex-1 rounded-md py-2 text-sm font-medium transition ${
                mode === "signin" ? "bg-blue-500 text-white" : "text-gray-400 hover:text-white"
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => switchMode("signup")}
              className={`flex-1 rounded-md py-2 text-sm font-medium transition ${
                mode === "signup" ? "bg-blue-500 text-white" : "text-gray-400 hover:text-white"
              }`}
            >
              Create account
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="eyebrow">Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
                placeholder="you@example.com"
                className="mt-2 w-full rounded-lg border border-white/10 bg-[#090c11] px-3 py-3 text-sm text-white outline-none transition placeholder:text-gray-700 focus:border-blue-400/50"
              />
            </div>

            <div>
              <label className="eyebrow">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete={mode === "signin" ? "current-password" : "new-password"}
                placeholder="••••••••"
                className="mt-2 w-full rounded-lg border border-white/10 bg-[#090c11] px-3 py-3 text-sm text-white outline-none transition placeholder:text-gray-700 focus:border-blue-400/50"
              />
            </div>

            {mode === "signup" && (
              <div>
                <label className="eyebrow">Confirm password</label>
                <input
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                  autoComplete="new-password"
                  placeholder="••••••••"
                  className="mt-2 w-full rounded-lg border border-white/10 bg-[#090c11] px-3 py-3 text-sm text-white outline-none transition placeholder:text-gray-700 focus:border-blue-400/50"
                />
              </div>
            )}

            {error && (
              <div className="rounded-lg border border-red-400/20 bg-red-400/5 p-3 text-sm text-red-300">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg bg-gradient-to-r from-blue-500 to-cyan-400 px-4 py-3 text-sm font-semibold text-black transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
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

          <div className="mt-6 border-t border-white/5 pt-5">
            <div className="flex items-center justify-between">
              <span className="eyebrow">Backend</span>
              <div className="flex items-center gap-2">
                <span
                  className={`status-dot ${health === "online" ? "live" : ""} ${
                    health === "online"
                      ? "bg-emerald-400"
                      : health === "checking"
                        ? "bg-amber-400"
                        : "bg-red-400"
                  }`}
                />
                <span className="text-xs text-gray-400">
                  {health === "online" ? "Online" : health === "checking" ? "Checking…" : "Offline"}
                </span>
              </div>
            </div>
            <p className="mt-2 text-[11px] text-gray-700">{apiUrl}</p>
          </div>
        </section>

        <p className="mt-5 text-center text-xs text-gray-700">
          JWT authentication is handled automatically. No manual token pasting required.
        </p>
      </div>
    </main>
  );
}
