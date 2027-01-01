import { apiFetch } from "@/lib/api";

export type AlgoTimeframe = "1m" | "5m" | "15m" | "1h" | "1d";
export type AlgoIndicator =
  | "RSI_14"
  | "EMA_CROSS"
  | "SMA_TREND"
  | "BREAKOUT_20"
  | "MEAN_REVERSION"
  | "SUPERTREND"
  | "MACD_CROSS"
  | "VOLUME_RATIO"
  | "PRICE_VS_SMA";
export type AlgoOperator = "<" | "<=" | ">" | ">=" | "BULLISH" | "BEARISH";
export type AlgoExecPolicy = "INSTANT" | "TWAP" | "VWAP" | "SMART_LIMIT";
export type AlgoAllocMethod = "EQUAL_WEIGHT" | "INVERSE_VOLATILITY" | "RISK_PARITY";

export type AlgoConditionBlock = {
  id: string;
  indicator: AlgoIndicator;
  operator: AlgoOperator;
  value: number | null;
  lookback: number;
};

export type AlgoStrategyAST = {
  name: string;
  description: string;
  universe: {
    label: string;
    market: "IN" | "US" | "MIXED";
    symbols: string[];
  };
  timeframe: {
    interval: AlgoTimeframe;
    respect_market_hours: boolean;
  };
  logic: "ALL" | "ANY";
  conditions: AlgoConditionBlock[];
  regime_gate: {
    enabled: boolean;
    allowed_regimes: ("TRENDING_UP" | "RANGE" | "BREAKOUT_COIL")[];
    max_vix: number;
  };
  allocation: {
    method: AlgoAllocMethod;
    max_positions: number;
    max_single_stock_pct: number;
    rebalance_bars: number;
  };
  exit_risk: {
    stop_loss_pct: number;
    take_profit_pct: number;
    trailing_stop_pct: number | null;
    max_hold_bars: number;
    daily_max_loss_pct: number;
  };
  execution: {
    algo: AlgoExecPolicy;
    slices: number;
    slice_interval_bars: number;
    limit_offset_bps: number;
  };
};

export type AlgoTemplate = {
  id: string;
  tag: string;
  badge: string;
  ast: AlgoStrategyAST;
};

export type AlgoBacktestResponse = {
  ok: boolean;
  name: string;
  interval: string;
  symbols_loaded: string[];
  bars_simulated: number;
  initial_capital: number;
  final_equity: number;
  total_trades: number;
  exec_algo: string;
  slices: number;
  total_fees_paid: number;
  estimated_slippage_saved: number;
  market_dump_baseline_bps: number;
  white_box_rules: string[];
  metrics: {
    total_return_pct: number;
    cagr_pct: number;
    sharpe: number;
    sortino: number;
    max_drawdown_pct: number;
    win_rate_pct: number;
    profit_factor: number;
    avg_trade_pct: number;
    std_trade_pct: number;
  };
  equity_curve: { date: string; equity: number }[];
  recent_trades: {
    symbol: string;
    entry_date: string;
    exit_date: string;
    entry_price: number;
    exit_price: number;
    qty: number;
    return_pct: number;
    exit_reason: string;
    regime: string;
    exec_algo: string;
  }[];
};

export type AlgoBotItem = {
  id: string;
  name: string;
  description: string;
  market: string;
  interval: string;
  status: string;
  broker_target: string;
  allocated_budget: number;
  cash_available: number;
  invested_value: number;
  total_equity: number;
  realized_pnl: number;
  unrealized_pnl: number;
  total_pnl: number;
  total_pnl_pct: number;
  daily_pnl: number;
  strategy_ast: AlgoStrategyAST;
  positions: Record<string, { qty: number; entry_price: number; last_price: number; bars_held: number }>;
  native_ledgers?: {
    fx_rate_usd_inr: number;
    has_usd_holdings: boolean;
    has_mixed_currencies: boolean;
    INR: { holdings_count: number; invested_native: number };
    USD: { holdings_count: number; invested_native: number; invested_inr_equiv: number };
    consolidated_invested_inr: number;
    consolidated_equity_inr: number;
    base_budget_inr: number;
  };
  rejection_counts?: Record<string, number>;
  recent_rejections?: { code: string; symbol: string; reason: string; bar_ts: string }[];
  orders_today?: number;
  max_orders_per_day?: number;
  cusum_stat: number;
  drift_status: string;
  bars_processed: number;
  total_trades: number;
  last_bar_ts: string | null;
  last_message: string | null;
  last_tick_at: string | null;
};

export type AlgoChildSlice = {
  id: string;
  slice_index: number;
  quantity: number;
  target_weight_pct: number;
  order_type: string;
  limit_price: number;
  fill_price: number | null;
  scheduled_offset_min: number;
  slippage_bps: number;
  status: string;
};

export type AlgoParentOrder = {
  id: string;
  bot_id: string;
  bot_name: string;
  symbol: string;
  side: "BUY" | "SELL";
  exec_algo: string;
  broker_target: string;
  status: string;
  total_quantity: number;
  arrival_price: number;
  avg_fill_price: number;
  interval_vwap: number;
  notional_value: number;
  statutory_fees_bps: number;
  statutory_fees_amount: number;
  implementation_shortfall_bps: number;
  market_dump_baseline_bps: number;
  slippage_saved_bps: number;
  slippage_saved_amount: number;
  reason: string | null;
  market: string;
  executed_at: string;
  slices: AlgoChildSlice[];
};

export type AlgoTCAResponse = {
  total_parent_orders: number;
  total_child_slices: number;
  total_notional_traded: number;
  avg_implementation_shortfall_bps: number;
  avg_dump_baseline_bps: number;
  avg_saved_bps: number;
  total_fees_paid: number;
  total_slippage_saved: number;
  by_algo: Record<string, { orders: number; notional: number; avg_shortfall_bps: number; avg_saved_bps: number; total_saved_amount: number }>;
};

export type AlgoBrokerApproval = {
  id: string;
  bot_id: string;
  bot_name: string;
  broker_target: string;
  algo_id_tag: string;
  symbol: string;
  side: string;
  quantity: number;
  reference_price: number;
  stop_loss: number | null;
  target_price: number | null;
  exec_algo: string;
  slice_count: number;
  rationale: string;
  white_box_checks: { check: string; passed: boolean; detail: string }[];
  status: string;
  dispatch_receipt: Record<string, unknown> | null;
  created_at: string;
};

export type BrokerConnectorStatus = {
  id: string;
  broker: string;
  mode: string;
  region: string;
  configured: boolean;
  active: boolean;
  compliance: string;
};

export type AlgoBotsResponse = {
  bots: AlgoBotItem[];
  summary: {
    total_bots: number;
    running_bots: number;
    paused_bots: number;
    total_allocated: number;
    total_equity: number;
    total_pnl: number;
  };
};

export async function fetchAlgoTemplates(): Promise<{ templates: AlgoTemplate[] }> {
  return apiFetch("/api/v1/algo/templates");
}

export async function compileAlgoPrompt(
  prompt: string,
  defaultSymbols: string[],
  defaultMarket: "IN" | "US",
): Promise<{ ast: AlgoStrategyAST; compiler: string; white_box_rules: string[] }> {
  return apiFetch("/api/v1/algo/compile", {
    method: "POST",
    body: JSON.stringify({
      prompt,
      default_symbols: defaultSymbols,
      default_market: defaultMarket,
    }),
  });
}

export type DiscoverCandidateChannel = {
  agent: string;
  direction: string;
  confidence_pct: number;
  summary: string;
};

export type DiscoverCandidate = {
  symbol: string;
  name: string;
  sector: string;
  industry: string;
  market: string;
  price: number | null;
  opportunity_score: number;
  opportunity_grade: string;
  ai_conviction_score: number;
  ai_grade: string;
  decision_action: string;
  bullish_agents: number;
  neutral_agents: number;
  bearish_agents: number;
  total_agents: number;
  stop_loss: number | null;
  target_1: number | null;
  included: boolean;
  why: string;
  channels: DiscoverCandidateChannel[];
};

export type DiscoverAndBuildResponse = {
  ok: boolean;
  elapsed_sec: number;
  funnel: {
    opportunities_scanned: number;
    sector_matched: number;
    sector_label: string | null;
    sector_fallback_used: boolean;
    top_n_analyzed: number;
    passed_prompt_gate: number;
    loaded_into_bot: number;
    soft_fallback_used: boolean;
  };
  ast: AlgoStrategyAST;
  white_box_rules: string[];
  candidates: DiscoverCandidate[];
};

export async function discoverAndBuildAlgo(payload: {
  prompt: string;
  top_n: number;
  use_llm: boolean;
  default_market: "IN" | "US";
  horizon?: "short" | "medium" | "long";
}): Promise<DiscoverAndBuildResponse> {
  return apiFetch("/api/v1/algo/discover-and-build", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function runAlgoBacktest(
  ast: AlgoStrategyAST,
  initialCapital: number,
): Promise<AlgoBacktestResponse> {
  return apiFetch("/api/v1/algo/backtest", {
    method: "POST",
    body: JSON.stringify({ ast, initial_capital: initialCapital }),
  });
}

export async function fetchAlgoOverview() {
  const [templatesRes, botsRes, ordersRes, tcaRes, approvalsRes, brokersRes] = await Promise.all([
    fetchAlgoTemplates(),
    apiFetch<AlgoBotsResponse>("/api/v1/algo/bots"),
    apiFetch<{ orders: AlgoParentOrder[] }>("/api/v1/algo/orders?limit=40"),
    apiFetch<AlgoTCAResponse>("/api/v1/algo/tca"),
    apiFetch<{ approvals: AlgoBrokerApproval[] }>("/api/v1/algo/approvals"),
    apiFetch<{ brokers: BrokerConnectorStatus[] }>("/api/v1/algo/brokers"),
  ]);
  return {
    templates: templatesRes.templates,
    bots: botsRes.bots,
    summary: botsRes.summary,
    orders: ordersRes.orders,
    tca: tcaRes,
    approvals: approvalsRes.approvals,
    brokers: brokersRes.brokers,
  };
}

export async function createAlgoBot(payload: {
  ast: AlgoStrategyAST;
  allocated_budget: number;
  broker_target: string;
  auto_start: boolean;
  backtest_baseline?: Record<string, unknown>;
}): Promise<{ bot: AlgoBotItem }> {
  return apiFetch("/api/v1/algo/bots", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAlgoBotStatus(
  botId: string,
  status: "RUNNING_PAPER" | "PAUSED_MANUAL" | "STOPPED",
  resetDailyPnl = false,
): Promise<{ bot: AlgoBotItem }> {
  return apiFetch(`/api/v1/algo/bots/${botId}/status`, {
    method: "POST",
    body: JSON.stringify({ status, reset_daily_pnl: resetDailyPnl }),
  });
}

export async function updateAlgoBotSettings(
  botId: string,
  payload: {
    name?: string;
    allocated_budget?: number;
    broker_target?: string;
    interval?: AlgoTimeframe;
    exec_algo?: AlgoExecPolicy;
    slices?: number;
    stop_loss_pct?: number;
    take_profit_pct?: number;
    trailing_stop_pct?: number;
    daily_max_loss_pct?: number;
    max_positions?: number;
    max_single_stock_pct?: number;
    reset_drift_baseline?: boolean;
  },
): Promise<{ bot: AlgoBotItem }> {
  return apiFetch(`/api/v1/algo/bots/${botId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteAlgoBot(botId: string): Promise<{ deleted: boolean }> {
  return apiFetch(`/api/v1/algo/bots/${botId}`, { method: "DELETE" });
}

export async function flattenAlgoBot(botId: string): Promise<{
  bot: AlgoBotItem;
  closed_symbols: string[];
  realized_pnl_delta: number;
}> {
  return apiFetch(`/api/v1/algo/bots/${botId}/flatten`, { method: "POST" });
}

export async function tickAlgoFleet(replayBar = false): Promise<{
  bots_ticked: number;
  orders_created: number;
  approvals_staged: number;
  crossed_events: { symbol: string; crossed_quantity: number; estimated_fee_saved: number }[];
  events: string[];
}> {
  return apiFetch("/api/v1/algo/bots/tick", {
    method: "POST",
    body: JSON.stringify({ replay_bar: replayBar }),
  });
}

export async function emergencyStopAlgoFleet(): Promise<{
  paused_bots: number;
  rejected_approvals: number;
}> {
  return apiFetch("/api/v1/algo/emergency-stop", { method: "POST" });
}

export async function approveBrokerOrder(id: string): Promise<{ id: string; status: string; receipt: Record<string, unknown> }> {
  return apiFetch(`/api/v1/algo/approvals/${id}/approve`, {
    method: "POST",
    body: JSON.stringify({ human_confirmed: true }),
  });
}

export async function rejectBrokerOrder(id: string): Promise<{ id: string; status: string }> {
  return apiFetch(`/api/v1/algo/approvals/${id}/reject`, { method: "POST" });
}
