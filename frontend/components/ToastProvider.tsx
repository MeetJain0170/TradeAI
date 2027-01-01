"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

export type ToastTone = "success" | "info" | "error";

const TOAST_DURATION_MS = 3800;
const TOAST_EXIT_MS = 260;

interface ToastItem {
  id: number;
  title: string;
  detail?: string;
  tone: ToastTone;
  exiting: boolean;
}

interface ToastContextValue {
  pushToast: (title: string, opts?: { detail?: string; tone?: ToastTone }) => void;
}

const ToastContext = createContext<ToastContextValue>({
  pushToast: () => {},
});

export function useToast() {
  return useContext(ToastContext);
}

let _toastSeq = 1;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const timersRef = useRef<Map<number, number>>(new Map());
  const remainingRef = useRef<Map<number, number>>(new Map());
  const startedAtRef = useRef<Map<number, number>>(new Map());
  const exitTimersRef = useRef<Map<number, number>>(new Map());

  const removeNow = useCallback((id: number) => {
    const exitTimer = exitTimersRef.current.get(id);
    if (exitTimer !== undefined) {
      window.clearTimeout(exitTimer);
      exitTimersRef.current.delete(id);
    }
    remainingRef.current.delete(id);
    startedAtRef.current.delete(id);
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const dismiss = useCallback(
    (id: number) => {
      const autoTimer = timersRef.current.get(id);
      if (autoTimer !== undefined) {
        window.clearTimeout(autoTimer);
        timersRef.current.delete(id);
      }
      setToasts((prev) =>
        prev.map((t) => (t.id === id ? { ...t, exiting: true } : t)),
      );
      if (!exitTimersRef.current.has(id)) {
        const tId = window.setTimeout(() => removeNow(id), TOAST_EXIT_MS);
        exitTimersRef.current.set(id, tId);
      }
    },
    [removeNow],
  );

  const scheduleAutoDismiss = useCallback(
    (id: number, delayMs: number) => {
      const existing = timersRef.current.get(id);
      if (existing !== undefined) {
        window.clearTimeout(existing);
      }
      remainingRef.current.set(id, delayMs);
      startedAtRef.current.set(id, Date.now());
      const tId = window.setTimeout(() => dismiss(id), delayMs);
      timersRef.current.set(id, tId);
    },
    [dismiss],
  );

  const handlePause = useCallback((id: number) => {
    const autoTimer = timersRef.current.get(id);
    if (autoTimer !== undefined) {
      window.clearTimeout(autoTimer);
      timersRef.current.delete(id);
    }
    const started = startedAtRef.current.get(id);
    const rem = remainingRef.current.get(id) ?? TOAST_DURATION_MS;
    if (started !== undefined) {
      remainingRef.current.set(id, Math.max(400, rem - (Date.now() - started)));
    }
  }, []);

  const handleResume = useCallback(
    (id: number) => {
      if (exitTimersRef.current.has(id)) return;
      const rem = remainingRef.current.get(id) ?? 1200;
      scheduleAutoDismiss(id, rem);
    },
    [scheduleAutoDismiss],
  );

  const pushToast = useCallback(
    (title: string, opts?: { detail?: string; tone?: ToastTone }) => {
      const id = _toastSeq++;
      const tone: ToastTone = opts?.tone ?? "info";
      setToasts((prev) => [
        ...prev.slice(-3),
        { id, title, detail: opts?.detail, tone, exiting: false },
      ]);
      scheduleAutoDismiss(id, TOAST_DURATION_MS);
    },
    [scheduleAutoDismiss],
  );

  useEffect(() => {
    const autoMap = timersRef.current;
    const exitMap = exitTimersRef.current;
    return () => {
      autoMap.forEach((tId) => window.clearTimeout(tId));
      exitMap.forEach((tId) => window.clearTimeout(tId));
      autoMap.clear();
      exitMap.clear();
    };
  }, []);

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      {typeof document !== "undefined" &&
        toasts.length > 0 &&
        createPortal(
          <div
            aria-live="polite"
            className="pointer-events-none fixed right-4 bottom-4 z-[9995] flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2.5"
          >
            {toasts.map((t) => {
              const dotColor =
                t.tone === "success"
                  ? "var(--bullish)"
                  : t.tone === "error"
                    ? "var(--bearish)"
                    : "var(--accent-primary)";
              return (
                <div
                  key={t.id}
                  onMouseEnter={() => handlePause(t.id)}
                  onMouseLeave={() => handleResume(t.id)}
                  className={`tr-toast ${
                    t.exiting ? "tr-toast-exit" : "tr-toast-enter"
                  } pointer-events-auto relative overflow-hidden rounded-xl border px-3.5 py-3 backdrop-blur-xl`}
                  style={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--border-strong)",
                    boxShadow: "0 18px 42px rgba(0, 0, 0, 0.34)",
                  }}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex min-w-0 items-start gap-2.5">
                      <span
                        className="tr-toast-dot mt-1.5 h-2 w-2 shrink-0 rounded-full"
                        style={{
                          backgroundColor: dotColor,
                          boxShadow: `0 0 8px ${dotColor}`,
                        }}
                      />
                      <div className="min-w-0">
                        <div
                          className="text-xs font-semibold"
                          style={{ color: "var(--text-primary)" }}
                        >
                          {t.title}
                        </div>
                        {t.detail && (
                          <div
                            className="mt-0.5 text-[11.5px] leading-snug"
                            style={{ color: "var(--text-secondary)" }}
                          >
                            {t.detail}
                          </div>
                        )}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => dismiss(t.id)}
                      aria-label="Dismiss notification"
                      className="tr-press shrink-0 rounded-md p-1 text-xs leading-none opacity-55 transition-opacity hover:opacity-100"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      ×
                    </button>
                  </div>

                  {/* Subtle auto-dismiss timer bar (pauses on hover) */}
                  <div
                    className="tr-toast-progress absolute inset-x-0 bottom-0 h-[2px] opacity-55"
                    style={{
                      backgroundColor: dotColor,
                      animationDuration: `${TOAST_DURATION_MS}ms`,
                    }}
                  />
                </div>
              );
            })}
          </div>,
          document.body,
        )}
    </ToastContext.Provider>
  );
}
