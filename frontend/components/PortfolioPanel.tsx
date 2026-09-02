const METRICS = [
  "Portfolio value",
  "Today's P&L",
  "Total P&L",
  "Open positions",
];

export default function PortfolioPanel() {
  return (
    <section className="tr-glass overflow-hidden p-5 tr-fade-in">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-white/85">Portfolio</h2>
          <p className="eyebrow mt-1">Brokerage &amp; portfolio integration</p>
        </div>
        <span className="rounded-full border border-white/[0.07] bg-white/[0.025] px-2 py-1 text-[9px] uppercase tracking-wider text-white/30">
          Not connected
        </span>
      </div>

      <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {METRICS.map((label) => (
          <div key={label} className="tr-panel tr-panel-hover p-4">
            <p className="eyebrow">{label}</p>
            <p className="mono-num mt-2 text-sm text-white/25">Not available</p>
          </div>
        ))}
      </div>

      <p className="mt-4 text-[11px] leading-5 text-white/20">
        There is no documented portfolio endpoint yet. Brokerage and portfolio integration will connect in a future phase — no balances are fabricated here.
      </p>
    </section>
  );
}
