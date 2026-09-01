/** Backend JSON şekilleri — app/api/routes_*.py ile birebir. */

export type AssetClass =
  | "bist"
  | "fx"
  | "commodity"
  | "global_equity"
  | "crypto"
  | "rate_bond"
  | "fund";

export const ASSET_CLASS_LABELS: Record<string, string> = {
  bist: "BIST",
  fx: "Döviz",
  commodity: "Emtia",
  global_equity: "Global Hisse",
  crypto: "Kripto",
  rate_bond: "Faiz/Tahvil",
  fund: "Fon",
};

export type ActionLabel = "AL" | "TUT" | "SAT";

// --- Portföy ---
export interface PositionStance {
  outlook: string;
  outlook_label: string;
  action_label: ActionLabel;
  action_strength: "guclu" | "normal";
  reasons: string[];
  counter_points: string[];
}

export interface Position {
  id: number;
  instrument_id: number | null;
  symbol: string | null;
  label: string;
  asset_class: AssetClass;
  quantity: number;
  avg_cost: number;
  currency: string;
  notes: string;
  last_price: number | null;
  cost_basis: number;
  market_value: number | null;
  pnl: number | null;
  pnl_pct: number | null;
  stance: PositionStance | null;
}

export interface PortfolioByPosition {
  id: number;
  label: string;
  asset_class: AssetClass;
  market_value: number;
  weight_pct: number | null;
}

export interface PortfolioSummary {
  total_cost_basis: number;
  total_market_value: number | null;
  total_pnl: number | null;
  positions_count: number;
  priced_count: number;
  by_asset_class: Record<string, number>;
  by_position: PortfolioByPosition[];
}

export interface PortfolioResponse {
  items: Position[];
  summary: PortfolioSummary;
}

export interface RelatedNews {
  title: string;
  source: string;
  url: string;
  published_at: string | null;
}

export interface HoldingAdvice {
  position_id: number;
  instrument_id: number | null;
  symbol: string | null;
  label: string;
  asset_class: string;
  quantity: number;
  avg_cost: number;
  last_price: number | null;
  pnl_pct: number | null;
  action_label: ActionLabel;
  action_strength: "guclu" | "normal";
  outlook: string;
  outlook_label: string;
  headline: string;
  reasons: string[];
  counter_points: string[];
  related_news: RelatedNews[];
  note: string;
}

export interface BuyCandidate {
  instrument_id: number;
  symbol: string;
  label: string;
  asset_class: string;
  last_price: number | null;
  action_label: ActionLabel;
  action_strength: "guclu" | "normal";
  outlook: string;
  outlook_label: string;
  headline: string;
  reasons: string[];
  counter_points: string[];
  rank_score: number;
}

export interface PortfolioAdvice {
  generated_note: string;
  summary: string;
  holdings: HoldingAdvice[];
  buy_candidates: BuyCandidate[];
}

export interface InstrumentPick {
  id: number;
  symbol: string;
  name: string;
  asset_class: AssetClass;
  currency: string;
}

export interface TransactionItem {
  id: number;
  type: "buy" | "sell";
  quantity: number;
  price: number;
  executed_at: string;
  notes: string;
}

// --- Dashboard ---
export interface MarketInstrument {
  symbol: string;
  name: string;
  asset_class: AssetClass;
  currency: string;
  last_close: number | null;
  prev_close: number | null;
  change_pct: number | null;
  as_of: string | null;
  sparkline: number[];
}

export interface IngestMeta {
  ran_at: string;
  rows_written: number;
  sources_ok: number;
  sources_total: number;
  detail: string;
}

export interface DataStatus {
  categories: Record<string, IngestMeta | null>;
}

export interface MacroSeriesSummary {
  code: string;
  name: string;
  source: string;
  last_value: number | null;
  as_of: string | null;
}

export interface NewsItem {
  id: number;
  source: string;
  title: string;
  summary: string;
  url: string;
  published_at: string | null;
  fetched_at: string;
}

export interface Alert {
  id: number;
  type: string;
  title: string;
  detail: string;
  severity: number;
  instrument_id: number | null;
  related_url: string;
  created_at: string;
  read_at: string | null;
}

// --- Stocks / Funds ---
export interface StockSignals {
  last_close: number | null;
  change_pct_1d: number | null;
  trend: string;
  ma50: number | null;
  ma200: number | null;
  rsi14: number | null;
  rsi_signal: string;
  macd_cross: string;
  atr_pct: number | null;
}

export interface StockStanceDetail {
  outlook: string;
  outlook_label: string;
  action_label: ActionLabel;
  action_strength: "guclu" | "normal";
  reasons: string[];
  counter_points: string[];
  related_news: RelatedNews[];
}

export interface StockDetail {
  symbol: string;
  name: string;
  instrument_id: number | null;
  watched: boolean;
  signals: StockSignals | null;
  stance: StockStanceDetail | null;
  price_history: { date: string; close: number }[];
  fundamentals: Record<string, number | null> | null;
  news: { title: string; url: string; published_at: string | null }[];
}

export interface StockAiSynthesis {
  outlook_summary: string;
  drivers: string[];
  risks: string[];
  relevant_news_summary: string;
  uncertainty_note: string;
}

export interface SearchResult {
  symbol: string;
  name: string;
  already_added: boolean;
}

// --- Analysis ---
export interface AnalysisLatest {
  exists: boolean;
  id?: number;
  created_at?: string;
  type?: string;
  llm?: unknown | null;
  markdown_report?: string;
}

export interface AnalysisRunResult {
  id: number;
  created_at: string;
  llm: unknown | null;
  llm_meta: { used: boolean; reason: string };
  markdown_report: string;
  ingest_meta: {
    prices_ok: number;
    prices_total: number;
    price_rows_written: number;
    macro_ok: number;
    macro_rows_written: number;
    news_ok: number;
  } | null;
}

export interface AnalysisHistoryItem {
  id: number;
  created_at: string;
  type: string;
  has_llm: boolean;
  model_used: string;
  preview: string;
}

export interface AnalysisDetail {
  exists: boolean;
  id?: number;
  created_at?: string;
  type?: string;
  markdown_report?: string;
  llm?: unknown | null;
}

export interface UsageSummary {
  month_spend_usd: number;
  budget_usd: number;
  budget_exceeded: boolean;
}

// --- Settings ---
export interface ScheduleSettings {
  daily_time: string;
  interval_minutes: number;
}

// --- Backtest ---
export interface BacktestOutcome {
  horizon_days: number;
  sample_count: number;
  win_rate: number | null;
  avg_return_pct: number | null;
  median_return_pct: number | null;
}

export interface BacktestAggregate {
  signal_name: string;
  signal_label: string;
  horizon_days: number;
  total_samples: number;
  win_rate: number | null;
  avg_return_pct: number | null;
}

export interface BacktestInstrument {
  symbol: string;
  name: string;
  total_price_points: number;
  signals: {
    signal_name: string;
    signal_label: string;
    outcomes: BacktestOutcome[];
  }[];
}

export interface BacktestResponse {
  instruments: BacktestInstrument[];
  aggregate: BacktestAggregate[];
}

// --- Lab: skorlama motoru değerlendirmesi ---
export interface EvalMetrics {
  n_signals: number;
  n_al: number;
  n_sat: number;
  n_tut: number;
  directional_accuracy: number | null;
  strong_accuracy: number | null;
  avg_signal_return: number | null;
  return_per_signal_vol: number | null;
  coverage: number | null;
  vs_buy_hold: number | null;
}

export interface ScorerHorizonReport {
  scorer: string;
  horizon: number;
  overall: EvalMetrics;
  in_sample: EvalMetrics;
  out_of_sample: EvalMetrics;
  cv_accuracy_mean: number | null;
  cv_accuracy_std: number | null;
}

export interface EvalRankingRow {
  scorer: string;
  horizon: number;
  oos_accuracy: number | null;
  cv_accuracy_mean: number | null;
  cv_accuracy_std: number | null;
  oos_avg_return: number | null;
  oos_return_per_vol: number | null;
  oos_vs_buy_hold: number | null;
  oos_coverage: number | null;
  oos_n_signals: number;
  oos_strong_accuracy: number | null;
  rank_score: number;
}

export interface EvaluationResponse {
  horizons: number[];
  instruments_evaluated: string[];
  total_days_scored: number;
  active_scorer: string;
  notes: string[];
  scorer_descriptions: Record<string, string>;
  ranking: EvalRankingRow[];
  by_scorer: ScorerHorizonReport[];
}

export interface ScorerChoice {
  active: string;
  default: string;
  available: string[];
  descriptions: Record<string, string>;
}
