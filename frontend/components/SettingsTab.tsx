"use client";

import { FormEvent, useEffect, useState } from "react";
import {
  changeUserPassword,
  updateUserProfile,
  verifyDeveloperAccess,
  type ProfileResponse,
} from "@/lib/api";
import {
  getThemePreference,
  setThemePreference,
  type ThemePreference,
} from "@/lib/theme";
import type { UIMode } from "@/lib/uiMode";
import Glass3DCard from "@/components/Glass3DCard";

export default function SettingsTab({
  profile,
  onProfileUpdated,
  uiMode,
  onUiModeChange,
  devUnlocked,
  onDevUnlockedChange,
  onReplayTutorial,
  onLogout,
  pushToast,
}: {
  profile: ProfileResponse | null;
  onProfileUpdated: (next: ProfileResponse) => void;
  uiMode: UIMode;
  onUiModeChange: (mode: UIMode) => void;
  devUnlocked: boolean;
  onDevUnlockedChange: (unlocked: boolean) => void;
  onReplayTutorial: () => void;
  onLogout: () => void;
  pushToast: (title: string, opts?: { detail?: string; tone?: "success" | "error" | "info" }) => void;
}) {
  const profileName = typeof profile?.full_name === "string" ? profile.full_name : "";
  const profileEmail = typeof profile?.email === "string" ? profile.email : "";
  const profileRole = typeof profile?.role === "string" ? profile.role : "USER";

  // Profile / Username state
  const [fullName, setFullName] = useState<string>(profileName);
  const [savingProfile, setSavingProfile] = useState(false);

  // Change Password state
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPasswords, setShowPasswords] = useState(false);
  const [savingPassword, setSavingPassword] = useState(false);
  const [pwError, setPwError] = useState<string | null>(null);

  // Theme preference (system / dark / light)
  const [themePref, setThemePref] = useState<ThemePreference>("dark");

  // Admin-gated Developer Mode unlock state
  const [devUsername, setDevUsername] = useState("");
  const [devPassword, setDevPassword] = useState("");
  const [showDevPassword, setShowDevPassword] = useState(false);
  const [devVerifying, setDevVerifying] = useState(false);
  const [devError, setDevError] = useState<string | null>(null);

  useEffect(() => {
    setFullName(profileName);
  }, [profileName]);

  useEffect(() => {
    setThemePref(getThemePreference());
  }, []);

  const passwordRules = [
    { key: "len", label: "At least 8 characters", met: newPassword.length >= 8 },
    { key: "upper", label: "1 uppercase letter (A-Z)", met: /[A-Z]/.test(newPassword) },
    { key: "lower", label: "1 lowercase letter (a-z)", met: /[a-z]/.test(newPassword) },
    { key: "digit", label: "1 number (0-9)", met: /[0-9]/.test(newPassword) },
    {
      key: "special",
      label: "1 special character (!@#$%^&*)",
      met: /[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]/.test(newPassword),
    },
  ];
  const allPwRulesMet = passwordRules.every((r) => r.met);

  async function handleSaveProfile(e: FormEvent) {
    e.preventDefault();
    setSavingProfile(true);
    try {
      const updated = await updateUserProfile(fullName.trim() || null);
      onProfileUpdated(updated);
      const updatedName = typeof updated.full_name === "string" ? updated.full_name : "";
      pushToast("Profile updated", {
        detail: updatedName
          ? `Display name set to ${updatedName}`
          : "Display name cleared.",
        tone: "success",
      });
    } catch (err) {
      pushToast("Could not update profile", {
        detail: err instanceof Error ? err.message : "Please try again.",
        tone: "error",
      });
    } finally {
      setSavingProfile(false);
    }
  }

  async function handleChangePassword(e: FormEvent) {
    e.preventDefault();
    setPwError(null);
    if (!currentPassword) {
      setPwError("Enter your current password.");
      return;
    }
    if (!allPwRulesMet) {
      setPwError("New password does not meet all strength requirements.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPwError("New password and confirmation do not match.");
      return;
    }
    setSavingPassword(true);
    try {
      await changeUserPassword(currentPassword, newPassword, confirmPassword);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      pushToast("Password changed", {
        detail: "Your account password has been securely updated.",
        tone: "success",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Password update failed.";
      setPwError(msg);
    } finally {
      setSavingPassword(false);
    }
  }

  function handleSelectTheme(pref: ThemePreference) {
    setThemePref(pref);
    setThemePreference(pref);
    pushToast("Theme updated", {
      detail:
        pref === "system"
          ? "Following your OS appearance automatically."
          : pref === "dark"
            ? "Fey Obsidian dark mode active."
            : "Royal Sovereign light mode active.",
      tone: "info",
    });
  }

  return (
    <div className="space-y-5 tr-fade-in">
      <Glass3DCard as="section" tilt={false} className="p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
              Workspace Preferences
            </div>
            <h2 className="tr-section-title mt-1">Settings &amp; Account</h2>
            <p className="mt-0.5 text-[13px]" style={{ color: "var(--text-secondary)" }}>
              Manage your username, password, theme appearance, newcomer tutorial, and developer access.
            </p>
          </div>
          <button
            type="button"
            onClick={onReplayTutorial}
            className="tr-btn-secondary min-h-[42px] px-4 py-2 text-xs font-semibold"
            style={{ borderColor: "var(--accent-ring)", color: "var(--accent-primary)" }}
          >
            Replay Newcomer Tutorial
          </button>
        </div>
      </Glass3DCard>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left Column: Account Profile + Security */}
        <div className="space-y-5 lg:col-span-7">
          <Glass3DCard as="section" tilt={false} className="p-5 sm:p-6 space-y-4">
            <div>
              <h3 className="text-[15.5px] font-semibold">Profile &amp; Username</h3>
              <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                Update the display name shown across your TradeAI desk and tearsheets.
              </p>
            </div>
            <form onSubmit={(e) => void handleSaveProfile(e)} className="space-y-3.5">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="settings-username" className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                    Username / Display Name
                  </label>
                  <input
                    id="settings-username"
                    type="text"
                    maxLength={120}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Meet Jain"
                    className="tr-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="settings-email" className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                    Email Address
                  </label>
                  <input
                    id="settings-email"
                    type="email"
                    readOnly
                    value={profileEmail}
                    className="tr-input mt-1.5 w-full px-3.5 py-2.5 text-sm opacity-70"
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                  Account Role: {profileRole.toUpperCase()}
                </span>
                <button
                  type="submit"
                  disabled={savingProfile}
                  className="tr-btn-primary min-h-[42px] px-4 py-2 text-xs"
                >
                  {savingProfile ? "Saving…" : "Save Username"}
                </button>
              </div>
            </form>
          </Glass3DCard>

          <Glass3DCard as="section" tilt={false} className="p-5 sm:p-6 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h3 className="text-[15.5px] font-semibold">Change Password</h3>
                <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                  Verify your current password before setting a new one.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowPasswords((v) => !v)}
                className="tr-btn-secondary min-h-[36px] px-3 py-1 text-xs"
              >
                {showPasswords ? "Hide" : "Show"}
              </button>
            </div>

            <form onSubmit={(e) => void handleChangePassword(e)} className="space-y-3">
              <div>
                <label htmlFor="settings-cur-pw" className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                  Current Password
                </label>
                <input
                  id="settings-cur-pw"
                  type={showPasswords ? "text" : "password"}
                  autoComplete="current-password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  placeholder="Enter current password"
                  className="tr-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="settings-new-pw" className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                    New Password
                  </label>
                  <input
                    id="settings-new-pw"
                    type={showPasswords ? "text" : "password"}
                    autoComplete="new-password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Minimum 8 characters"
                    className="tr-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="settings-confirm-pw" className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                    Confirm New Password
                  </label>
                  <input
                    id="settings-confirm-pw"
                    type={showPasswords ? "text" : "password"}
                    autoComplete="new-password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Re-enter new password"
                    className="tr-input mt-1.5 w-full px-3.5 py-2.5 text-sm"
                  />
                </div>
              </div>

              {newPassword.length > 0 && (
                <div className="tr-glass-tile grid grid-cols-1 gap-1 p-3 text-[11.5px] sm:grid-cols-2">
                  {passwordRules.map((r) => (
                    <div
                      key={r.key}
                      style={{ color: r.met ? "var(--positive-ink)" : "var(--text-secondary)" }}
                    >
                      {r.met ? "✓ " : "• "}
                      {r.label}
                    </div>
                  ))}
                </div>
              )}

              {pwError && (
                <div
                  role="alert"
                  className="rounded-lg border px-3 py-2 text-xs"
                  style={{
                    borderColor: "var(--negative)",
                    backgroundColor: "var(--negative-soft)",
                    color: "var(--negative-ink)",
                  }}
                >
                  {pwError}
                </div>
              )}

              <div className="flex justify-end pt-1">
                <button
                  type="submit"
                  disabled={savingPassword}
                  className="tr-btn-primary min-h-[42px] px-4 py-2 text-xs"
                >
                  {savingPassword ? "Updating…" : "Update Password"}
                </button>
              </div>
            </form>
          </Glass3DCard>
        </div>

        {/* Right Column: Theme + Gated Developer Mode + Tutorial & Session */}
        <div className="space-y-5 lg:col-span-5">
          <Glass3DCard as="section" tilt={false} className="p-5 sm:p-6 space-y-4">
            <div>
              <h3 className="text-[15.5px] font-semibold">Appearance &amp; Theme</h3>
              <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                Choose System Default to match your device, or lock Dark / Light mode.
              </p>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {(
                [
                  { id: "system" as const, label: "System", sub: "Auto OS" },
                  { id: "dark" as const, label: "Dark", sub: "Obsidian" },
                  { id: "light" as const, label: "Light", sub: "Sovereign" },
                ] as const
              ).map((opt) => {
                const active = themePref === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => handleSelectTheme(opt.id)}
                    className="tr-press flex min-h-[60px] flex-col items-center justify-center rounded-xl border px-2 py-2.5 text-center"
                    style={{
                      backgroundColor: active ? "var(--accent-soft)" : "var(--glass-tile)",
                      borderColor: active ? "var(--accent-primary)" : "var(--glass-border)",
                      color: active ? "var(--accent-primary)" : "var(--text-primary)",
                    }}
                  >
                    <span className="text-xs font-semibold">{opt.label}</span>
                    <span className="mt-0.5 text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                      {opt.sub}
                    </span>
                  </button>
                );
              })}
            </div>
          </Glass3DCard>

          <Glass3DCard as="section" tilt={false} className="p-5 sm:p-6 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                  Admin Restricted Access
                </div>
                <h3 className="mt-1 text-[15.5px] font-semibold">Developer Mode</h3>
                <p className="mt-0.5 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  Protected by admin credentials so everyday investors see a clean desk. Unlocking reveals Quant Lab, AI Agent Traces, and Model Lab.
                </p>
              </div>
              <span
                className="shrink-0 rounded-full border px-2.5 py-0.5 font-mono text-[10.5px] font-semibold"
                style={{
                  backgroundColor: devUnlocked ? "var(--positive-soft)" : "var(--glass-tile)",
                  borderColor: devUnlocked ? "var(--positive)" : "var(--glass-border)",
                  color: devUnlocked ? "var(--positive-ink)" : "var(--text-muted)",
                }}
              >
                {devUnlocked ? "UNLOCKED" : "LOCKED"}
              </span>
            </div>

            {!devUnlocked ? (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setDevError(null);
                  if (!devUsername.trim() || !devPassword) {
                    setDevError("Enter admin username and developer password.");
                    return;
                  }
                  setDevVerifying(true);
                  try {
                    const res = await verifyDeveloperAccess(devUsername.trim(), devPassword);
                    if (res.authorized) {
                      setDevUsername("");
                      setDevPassword("");
                      onDevUnlockedChange(true);
                      onUiModeChange("dev");
                      pushToast("Developer Mode unlocked", {
                        detail: "Admin access verified. Quant Lab, AI Agents, and Model Lab are now active.",
                        tone: "success",
                      });
                    }
                  } catch (err) {
                    setDevError(err instanceof Error ? err.message : "Invalid developer credentials.");
                  } finally {
                    setDevVerifying(false);
                  }
                }}
                className="space-y-3"
              >
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <div>
                    <label htmlFor="dev-admin-user" className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                      Admin Username
                    </label>
                    <input
                      id="dev-admin-user"
                      type="text"
                      autoComplete="off"
                      value={devUsername}
                      onChange={(e) => setDevUsername(e.target.value)}
                      placeholder="admin"
                      className="tr-input mt-1 w-full px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <div className="flex items-center justify-between">
                      <label htmlFor="dev-admin-pw" className="block text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                        Admin Password
                      </label>
                      <button
                        type="button"
                        onClick={() => setShowDevPassword((v) => !v)}
                        className="text-[11px] font-medium hover:underline"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        {showDevPassword ? "Hide" : "Show"}
                      </button>
                    </div>
                    <input
                      id="dev-admin-pw"
                      type={showDevPassword ? "text" : "password"}
                      autoComplete="off"
                      value={devPassword}
                      onChange={(e) => setDevPassword(e.target.value)}
                      placeholder="Enter admin password"
                      className="tr-input mt-1 w-full px-3 py-2 text-xs"
                    />
                  </div>
                </div>
                {devError && (
                  <div
                    role="alert"
                    className="rounded-lg border px-3 py-2 text-xs"
                    style={{
                      borderColor: "var(--negative)",
                      backgroundColor: "var(--negative-soft)",
                      color: "var(--negative-ink)",
                    }}
                  >
                    {devError}
                  </div>
                )}
                <button
                  type="submit"
                  disabled={devVerifying}
                  className="tr-btn-primary min-h-[42px] w-full px-4 py-2 text-xs"
                >
                  {devVerifying ? "Verifying Admin Access…" : "Unlock Developer Mode"}
                </button>
              </form>
            ) : (
              <div className="space-y-3">
                <div className="tr-glass-tile flex items-center justify-between gap-2 p-3">
                  <span className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                    Active Workspace View
                  </span>
                  <div
                    className="grid grid-cols-2 rounded-lg border p-0.5 text-xs font-semibold"
                    style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}
                  >
                    {(["consumer", "dev"] as const).map((m) => (
                      <button
                        key={m}
                        type="button"
                        onClick={() => onUiModeChange(m)}
                        className="rounded-md px-3 py-1"
                        style={{
                          backgroundColor: uiMode === m ? "var(--accent-soft)" : "transparent",
                          color: uiMode === m ? "var(--accent-primary)" : "var(--text-secondary)",
                        }}
                      >
                        {m === "consumer" ? "Investor" : "Developer"}
                      </button>
                    ))}
                  </div>
                </div>
                <p className="text-[11.5px]" style={{ color: "var(--positive-ink)" }}>
                  ✓ Permanently enabled on your account across all sessions and devices.
                </p>
              </div>
            )}
          </Glass3DCard>

          <Glass3DCard as="section" tilt={false} className="p-5 sm:p-6 space-y-3">
            <h3 className="text-[15.5px] font-semibold">Session</h3>
            <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Sign out of your TradeAI session on this device. Your watchlists and paper portfolio remain safely stored.
            </p>
            <button
              type="button"
              onClick={onLogout}
              className="tr-btn-secondary min-h-[42px] w-full px-4 py-2 text-xs font-semibold"
              style={{ borderColor: "var(--bearish)", color: "var(--negative-ink)" }}
            >
              Sign Out
            </button>
          </Glass3DCard>
        </div>
      </div>
    </div>
  );
}
