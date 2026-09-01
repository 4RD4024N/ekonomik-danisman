import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type {
  Alert,
  AnalysisLatest,
  AnalysisDetail,
  AnalysisHistoryItem,
  AnalysisRunResult,
  BacktestResponse,
  DataStatus,
  EvaluationResponse,
  IngestMeta,
  MacroSeriesSummary,
  MarketInstrument,
  NewsItem,
  PortfolioAdvice,
  PortfolioResponse,
  ScheduleSettings,
  ScorerChoice,
  TransactionItem,
  UsageSummary,
  InstrumentPick,
} from "./types";

// --- Dashboard ---
export const useMarketSummary = () =>
  useQuery({
    queryKey: ["market-summary"],
    queryFn: () =>
      api.get<{ instruments: MarketInstrument[]; meta: IngestMeta | null }>(
        "/api/dashboard/market-summary",
      ),
  });

export const useMacroSummary = () =>
  useQuery({
    queryKey: ["macro-summary"],
    queryFn: () =>
      api.get<{ series: MacroSeriesSummary[]; meta: IngestMeta | null }>(
        "/api/dashboard/macro-summary",
      ),
  });

export const useNews = (limit = 30) =>
  useQuery({
    queryKey: ["news", limit],
    queryFn: () =>
      api.get<{ items: NewsItem[]; meta: IngestMeta | null }>(`/api/news?limit=${limit}`),
  });

export const useAlerts = (unreadOnly = false) =>
  useQuery({
    queryKey: ["alerts", { unreadOnly }],
    queryFn: () =>
      api.get<{ items: Alert[]; unread_count: number; meta: IngestMeta | null }>(
        `/api/alerts?limit=50${unreadOnly ? "&unread_only=true" : ""}`,
      ),
  });

export const useDataStatus = () =>
  useQuery({
    queryKey: ["data-status"],
    queryFn: () => api.get<DataStatus>("/api/data-status"),
    refetchInterval: 60_000,
  });

export const useMarkAllAlertsRead = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/api/alerts/read-all"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["alerts"] }),
  });
};

// --- Portfolio ---
export const usePortfolio = () =>
  useQuery({
    queryKey: ["portfolio"],
    queryFn: () => api.get<PortfolioResponse>("/api/portfolio"),
  });

export const usePortfolioAdvice = () =>
  useQuery({
    queryKey: ["portfolio-advice"],
    queryFn: () => api.get<PortfolioAdvice>("/api/portfolio/advice"),
  });

export const usePortfolioInstruments = () =>
  useQuery({
    queryKey: ["portfolio-instruments"],
    queryFn: () => api.get<{ items: InstrumentPick[] }>("/api/portfolio/instruments"),
  });

export const useTransactions = (positionId: number | null) =>
  useQuery({
    queryKey: ["transactions", positionId],
    queryFn: () => api.get<{ items: TransactionItem[] }>(`/api/portfolio/${positionId}/transactions`),
    enabled: positionId !== null,
  });

export interface OpenPositionBody {
  instrument_id: number | null;
  manual_label: string;
  asset_class: string;
  quantity: number;
  price: number;
  currency: string;
  notes: string;
}

export const useOpenPosition = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: OpenPositionBody) => api.post("/api/portfolio", body),
    onSuccess: () => invalidatePortfolio(qc),
  });
};

export const useAddTransaction = (positionId: number) => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { type: "buy" | "sell"; quantity: number; price: number; notes: string }) =>
      api.post(`/api/portfolio/${positionId}/transaction`, body),
    onSuccess: () => {
      invalidatePortfolio(qc);
      qc.invalidateQueries({ queryKey: ["transactions", positionId] });
    },
  });
};

export const useDeletePosition = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.del(`/api/portfolio/${id}`),
    onSuccess: () => invalidatePortfolio(qc),
  });
};

function invalidatePortfolio(qc: ReturnType<typeof useQueryClient>) {
  qc.invalidateQueries({ queryKey: ["portfolio"] });
  qc.invalidateQueries({ queryKey: ["portfolio-advice"] });
}

// Not: Hisse/Fon izleme-listesi ve detay çağrıları ilgili sayfalarda
// (WatchlistPage, InstrumentDetail) inline useQuery/useMutation ile yapılır —
// tek bir jenerik gövde iki `kind` için paylaşıldığından burada ayrı hook yok.

// --- Analysis ---
export const useLatestAnalysis = () =>
  useQuery({
    queryKey: ["analysis-latest"],
    queryFn: () => api.get<AnalysisLatest>("/api/analysis/latest"),
  });

export const useAnalysisHistory = () =>
  useQuery({
    queryKey: ["analysis-history"],
    queryFn: () => api.get<{ items: AnalysisHistoryItem[] }>("/api/analysis/history?limit=50"),
  });

export const useAnalysisDetail = (id: number | null) =>
  useQuery({
    queryKey: ["analysis-detail", id],
    queryFn: () => api.get<AnalysisDetail>(`/api/analysis/${id}`),
    enabled: id !== null,
  });

export const useUsageSummary = () =>
  useQuery({
    queryKey: ["usage-summary"],
    queryFn: () => api.get<UsageSummary>("/api/analysis/usage/summary"),
  });

export const useRunAnalysis = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ useLlm, ingestFirst }: { useLlm: boolean; ingestFirst: boolean }) =>
      api.post<AnalysisRunResult>(
        `/api/analysis/run?use_llm=${useLlm}&ingest_first=${ingestFirst}`,
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["analysis-latest"] });
      qc.invalidateQueries({ queryKey: ["analysis-history"] });
      qc.invalidateQueries({ queryKey: ["usage-summary"] });
      // Veri çekildiyse panel/piyasa/portföy de tazelensin
      qc.invalidateQueries({ queryKey: ["market-summary"] });
      qc.invalidateQueries({ queryKey: ["macro-summary"] });
      qc.invalidateQueries({ queryKey: ["news"] });
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["portfolio"] });
      qc.invalidateQueries({ queryKey: ["data-status"] });
    },
  });
};

// --- Backtest ---
export const useBacktest = (enabled: boolean) =>
  useQuery({
    queryKey: ["backtest"],
    queryFn: () => api.get<BacktestResponse>("/api/backtest/run"),
    enabled,
  });

// --- Lab: skorlama motoru değerlendirmesi ---
export const useEvaluation = (enabled: boolean) =>
  useQuery({
    queryKey: ["evaluation"],
    queryFn: () => api.get<EvaluationResponse>("/api/backtest/evaluate"),
    enabled,
    staleTime: 5 * 60_000,
  });

export const useScorerChoice = () =>
  useQuery({
    queryKey: ["scorer-choice"],
    queryFn: () => api.get<ScorerChoice>("/api/backtest/scorer"),
  });

export const useSetScorer = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (scorer: string) => api.post("/api/backtest/scorer", { scorer }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["scorer-choice"] });
      qc.invalidateQueries({ queryKey: ["evaluation"] });
      // Rozet gösteren her yer yeniden çekilsin
      qc.invalidateQueries({ queryKey: ["portfolio"] });
      qc.invalidateQueries({ queryKey: ["portfolio-advice"] });
      qc.invalidateQueries({ queryKey: ["stocks-detail"] });
      qc.invalidateQueries({ queryKey: ["funds-detail"] });
    },
  });
};

// --- Settings ---
export const useSchedule = () =>
  useQuery({
    queryKey: ["schedule"],
    queryFn: () => api.get<ScheduleSettings>("/api/settings/schedule"),
  });

export const useUpdateSchedule = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { daily_time?: string; interval_minutes?: number }) =>
      api.post<ScheduleSettings>("/api/settings/schedule", body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["schedule"] }),
  });
};

// --- Ingest (SSE) ---
export interface IngestSummary {
  price_rows_written: number;
  price_sources_ok: number;
  price_sources_total: number;
  macro_rows_written: number;
  news_sources_ok: number;
  alerts_created: number;
}

type StageResult = Record<string, { ok: boolean; fetched: number; written: number }>;

export const useIngest = () => {
  const qc = useQueryClient();
  return useMutation<IngestSummary>({
    mutationFn: () =>
      new Promise<IngestSummary>((resolve, reject) => {
        const es = new EventSource("/api/ingest/stream");
        const sum: IngestSummary = {
          price_rows_written: 0,
          price_sources_ok: 0,
          price_sources_total: 0,
          macro_rows_written: 0,
          news_sources_ok: 0,
          alerts_created: 0,
        };
        const tally = (r: StageResult) => {
          const vals = Object.values(r);
          return {
            written: vals.reduce((a, v) => a + (v.written ?? 0), 0),
            ok: vals.filter((v) => v.ok).length,
            total: vals.length,
          };
        };
        es.onmessage = (e) => {
          try {
            const data = JSON.parse(e.data);
            if (data.stage === "prices") {
              const t = tally(data.result as StageResult);
              sum.price_rows_written = t.written;
              sum.price_sources_ok = t.ok;
              sum.price_sources_total = t.total;
              qc.invalidateQueries({ queryKey: ["market-summary"] });
            }
            if (data.stage === "macro") {
              sum.macro_rows_written = tally(data.result as StageResult).written;
              qc.invalidateQueries({ queryKey: ["macro-summary"] });
            }
            if (data.stage === "news") {
              sum.news_sources_ok = tally(data.result as StageResult).ok;
              qc.invalidateQueries({ queryKey: ["news"] });
            }
            if (data.stage === "alerts") {
              sum.alerts_created = data.created ?? 0;
              qc.invalidateQueries({ queryKey: ["alerts"] });
            }
            if (data.stage) qc.invalidateQueries({ queryKey: ["data-status"] });
            if (data.stage === "done") {
              es.close();
              resolve(sum);
            }
          } catch {
            /* yut */
          }
        };
        es.onerror = () => {
          es.close();
          reject(new Error("Veri çekme akışı kesildi"));
        };
      }),
    onSuccess: () => {
      qc.invalidateQueries();
    },
  });
};
