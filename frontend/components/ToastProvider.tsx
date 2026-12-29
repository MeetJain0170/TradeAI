"use client";

import {
  createContext,
  useCallback,
  useContext,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

export type ToastTone = "success" | "info" | "error";

interface ToastItem {
  id: number;
  title: string;
  detail?: string;
  tone: ToastTone;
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

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback(
    (title: string, opts?: { detail?: string; tone?: ToastTone }) => {
      const id = _toastSeq++;
      const tone: ToastTone = opts?.tone ?? "info";
      setToasts((prev) => [...prev.slice(-3), { id, title, detail: opts?.detail, tone }]);
      window.setTimeout(() => dismiss(id), 3800);
    },
    [dismiss],
  );

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      {typeof document !== "undefined" &&
        toasts.length > 0 &&
        createPortal(
          <div
            aria-live="polite"
            className="pointer-events-none fixed right-4 bottom-4 z-[9995] flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2"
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
                  className="tr-fade-in pointer-events-auto flex items-start justify-between gap-3 rounded-xl border px-3.5 py-3 backdrop-blur-xl"
                  style={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--border-strong)",
                    boxShadow: "0 18px 42px rgba(0, 0, 0, 0.42)",
                  }}
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    <span
                      className="mt-1.5 h-2 w-2 shrink-0 rounded-full"
                      style={{ backgroundColor: dotColor }}
                    />
                    <div className="min-w-0">
                      <div className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
                        {t.title}
                      </div>
                      {t.detail && (
                        <div className="mt-0.5 text-[11.5px] leading-snug" style={{ color: "var(--text-secondary)" }}>
                          {t.detail}
                        </div>
                      )}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => dismiss(t.id)}
                    aria-label="Dismiss notification"
                    className="shrink-0 rounded p-0.5 text-xs opacity-60 hover:opacity-100"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    ×
                  </button>
                </div>
              );
            })}
          </div>,
          document.body,
        )}
    </ToastContext.Provider>
  );
}
