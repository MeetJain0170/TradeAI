export default function PortfolioPanel() {
  return (
    <section className="glass-panel p-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-semibold">Portfolio</h2>
          <p className="eyebrow mt-1">Brokerage &amp; portfolio integration</p>
        </div>
        <span className="rounded-md bg-gray-400/10 px-2 py-1 text-xs text-gray-400">NOT CONNECTED</span>
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {["Portfolio value", "Today's P&L", "Total P&L", "Open positions"].map((label) => (
          <div key={label} className="rounded-lg border border-white/5 bg-white/[0.02] p-4">
            <p className="eyebrow">{label}</p>
            <p className="mt-2 text-sm text-gray-600">Not available</p>
          </div>
        ))} 
      </div>

      <p className="mt-4 text-xs text-gray-700">
        There is no documented portfolio endpoint yet. Brokerage/portfolio integration will connect in a
        future phase — no balances are fabricated here.
      </p>
    </section>
  );
}
