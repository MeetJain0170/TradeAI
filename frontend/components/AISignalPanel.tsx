export default function AISignalPanel() {
  return (
    <section className="tr-glass overflow-hidden p-5 tr-fade-in">
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-cyan-400/15 bg-cyan-400/[0.035]">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M12 3L13.7 9.3L20 11L13.7 12.7L12 19L10.3 12.7L4 11L10.3 9.3L12 3Z" stroke="#22d3ee" strokeWidth="1.6" strokeLinejoin="round" />
              <path d="M18.5 3.5V6.5M17 5H20" stroke="#67e8f9" strokeWidth="1.2" strokeLinecap="round" />
            </svg>
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white/85">AI signal engine</h2>
            <p className="eyebrow mt-1">ML prediction and agentic decision layer</p>
          </div>
        </div>

        <span className="rounded-full border border-white/[0.07] bg-white/[0.025] px-2 py-1 text-[9px] uppercase tracking-wider text-white/30">
          Not connected
        </span>
      </div>

      <div className="mt-4 rounded-xl border border-cyan-400/[0.08] bg-cyan-400/[0.018] p-5">
        <div className="flex items-start gap-3">
          <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-400/70" />
          <div>
            <p className="text-xs text-white/45">Signal generation is awaiting the ML/agent API.</p>
            <p className="mt-1.5 text-[11px] leading-5 text-white/20">
              No signals are generated client-side. This panel will connect when the backend endpoint is implemented.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
