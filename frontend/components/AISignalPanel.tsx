export default function AISignalPanel() {
  return (
    <section className="glass-panel gradient-border p-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-semibold">AI signal engine</h2>
          <p className="eyebrow mt-1">ML prediction and agentic decision layer</p>
        </div>
        <span className="rounded-md bg-gray-400/10 px-2 py-1 text-xs text-gray-400">NOT CONNECTED</span>
      </div>

      <div className="mt-5 rounded-lg border border-white/5 bg-white/[0.02] p-6 text-center">
        <p className="text-sm text-gray-500">No live trading-signal endpoint is currently exposed by the backend.</p>
        <p className="mt-2 text-xs text-gray-700">
          This panel will connect to the ML/agent layer once that API is implemented. No signals are
          generated client-side.
        </p>
      </div>
    </section>
  );
}
