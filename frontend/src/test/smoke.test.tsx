import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, waitFor, act } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "@/lib/theme";
import { useCountUp } from "@/lib/useCountUp";
import App from "@/App";
import { useState } from "react";

// --- API mock'u ---
const MOCK: Record<string, unknown> = {
  "/health": { status: "ok", disclaimer_accepted: true },
  "/api/alerts": {
    items: [
      {
        id: 1,
        type: "price_move",
        title: "ASELS %5 yükseldi",
        detail: "detay",
        severity: 3,
        instrument_id: 1,
        related_url: "",
        created_at: "2026-09-01T00:00:00",
        read_at: null,
      },
    ],
    unread_count: 1,
    meta: { ran_at: new Date().toISOString(), rows_written: 3, sources_ok: 0, sources_total: 0, detail: "" },
  },
  "/api/data-status": {
    categories: {
      prices: { ran_at: new Date().toISOString(), rows_written: 12, sources_ok: 8, sources_total: 8, detail: "" },
      news: { ran_at: new Date().toISOString(), rows_written: 30, sources_ok: 15, sources_total: 16, detail: "" },
      macro: { ran_at: new Date(Date.now() - 3600e3).toISOString(), rows_written: 2, sources_ok: 6, sources_total: 8, detail: "" },
      alerts: { ran_at: new Date().toISOString(), rows_written: 3, sources_ok: 0, sources_total: 0, detail: "" },
      analysis: { ran_at: new Date(Date.now() - 7200e3).toISOString(), rows_written: 1, sources_ok: 0, sources_total: 0, detail: "AI" },
    },
  },
  "/api/dashboard/market-summary": {
    instruments: [
      {
        symbol: "ASELS",
        name: "Aselsan",
        asset_class: "bist",
        currency: "TRY",
        last_close: 388,
        prev_close: 380,
        change_pct: 2.1,
        as_of: "2026-09-01T00:00:00",
        sparkline: [370, 375, 380, 385, 388],
      },
    ],
    meta: { ran_at: new Date().toISOString(), rows_written: 12, sources_ok: 8, sources_total: 8, detail: "" },
  },
  "/api/dashboard/macro-summary": {
    series: [{ code: "VIX", name: "VIX", source: "fred", last_value: 14.2, as_of: "2026-09-01T00:00:00" }],
    meta: { ran_at: new Date(Date.now() - 3600e3).toISOString(), rows_written: 2, sources_ok: 6, sources_total: 8, detail: "" },
  },
  "/api/news": {
    items: [
      { id: 1, source: "CNBC", title: "Bugünkü haber", summary: "", url: "#", published_at: new Date().toISOString(), fetched_at: new Date().toISOString() },
      { id: 2, source: "BBC", title: "Dünkü haber", summary: "", url: "#", published_at: new Date(Date.now() - 26 * 3600e3).toISOString(), fetched_at: new Date().toISOString() },
    ],
    meta: { ran_at: new Date().toISOString(), rows_written: 30, sources_ok: 15, sources_total: 16, detail: "" },
  },
  "/api/portfolio": {
    items: [
      {
        id: 1,
        instrument_id: 1,
        symbol: "ASELS",
        label: "Aselsan",
        asset_class: "bist",
        quantity: 10.5,
        avg_cost: 172,
        currency: "TRY",
        notes: "",
        last_price: 388,
        cost_basis: 1806,
        market_value: 4074,
        pnl: 2268,
        pnl_pct: 125,
        stance: {
          outlook: "yukari",
          outlook_label: "Yukarı",
          action_label: "AL",
          action_strength: "guclu",
          reasons: ["Trend yukarı"],
          counter_points: ["Volatilite yüksek"],
        },
      },
    ],
    summary: {
      total_cost_basis: 1806,
      total_market_value: 4074,
      total_pnl: 2268,
      positions_count: 1,
      priced_count: 1,
      by_asset_class: { bist: 4074 },
      by_position: [{ id: 1, label: "Aselsan", asset_class: "bist", market_value: 4074, weight_pct: 100 }],
    },
  },
  "/api/portfolio/advice": {
    generated_note: "not",
    summary: "özet metni",
    holdings: [
      {
        position_id: 1,
        instrument_id: 1,
        symbol: "ASELS",
        label: "Aselsan",
        asset_class: "bist",
        quantity: 10.5,
        avg_cost: 172,
        last_price: 388,
        pnl_pct: 125,
        action_label: "AL",
        action_strength: "guclu",
        outlook: "guclu_yukari",
        outlook_label: "Güçlü",
        headline: "Tutulabilir",
        reasons: ["r1"],
        counter_points: [],
        related_news: [],
        note: "",
      },
    ],
    buy_candidates: [],
  },
  "/api/portfolio/instruments": { items: [] },
  "/api/stocks/watched": { items: [{ id: 1, symbol: "ASELS", name: "Aselsan" }] },
  "/api/funds/watched": { items: [] },
  "/api/backtest/scorer": {
    active: "mean_reversion",
    default: "mean_reversion",
    available: ["baseline", "mean_reversion", "news_aware"],
    descriptions: { baseline: "x", mean_reversion: "y", news_aware: "z" },
  },
  "/api/backtest/evaluate": {
    horizons: [5, 10, 20],
    instruments_evaluated: ["ASELS"],
    total_days_scored: 495,
    active_scorer: "mean_reversion",
    notes: [],
    scorer_descriptions: {},
    ranking: [
      {
        scorer: "mean_reversion",
        horizon: 10,
        oos_accuracy: 57,
        cv_accuracy_mean: 55,
        cv_accuracy_std: 5,
        oos_avg_return: 1.3,
        oos_return_per_vol: 0.2,
        oos_vs_buy_hold: 0.7,
        oos_coverage: 44,
        oos_n_signals: 200,
        oos_strong_accuracy: 53,
        rank_score: 0.08,
      },
    ],
    by_scorer: [
      {
        scorer: "mean_reversion",
        horizon: 10,
        overall: { n_signals: 10, n_al: 5, n_sat: 5, n_tut: 2, directional_accuracy: 55, strong_accuracy: 53, avg_signal_return: 0.6, return_per_signal_vol: 0.1, coverage: 70, vs_buy_hold: 0.3 },
        in_sample: { n_signals: 5, n_al: 2, n_sat: 3, n_tut: 1, directional_accuracy: 52, strong_accuracy: null, avg_signal_return: 0.2, return_per_signal_vol: 0.05, coverage: 60, vs_buy_hold: 0.1 },
        out_of_sample: { n_signals: 5, n_al: 3, n_sat: 2, n_tut: 1, directional_accuracy: 57, strong_accuracy: 53, avg_signal_return: 1.3, return_per_signal_vol: 0.2, coverage: 44, vs_buy_hold: 0.7 },
        cv_accuracy_mean: 55,
        cv_accuracy_std: 5,
      },
    ],
  },
  "/api/analysis/latest": {
    exists: true,
    id: 5,
    created_at: "2026-09-01T10:00:00",
    type: "manual",
    llm: null,
    markdown_report: "# Rapor\n\n## Bölüm\n\nİlk paragraf.\n\n- madde\n\n| A | B |\n|---|---|\n| 1 | 2 |\n",
  },
  "/api/analysis/history": {
    items: [
      { id: 5, created_at: "2026-09-01T10:00:00", type: "manual", has_llm: false, model_used: "", preview: "İlk paragraf." },
      { id: 4, created_at: "2026-08-31T08:30:00", type: "daily", has_llm: true, model_used: "claude-sonnet-5", preview: "Önceki analiz özeti." },
    ],
  },
  "/api/analysis/5": {
    exists: true,
    id: 5,
    created_at: "2026-09-01T10:00:00",
    type: "manual",
    markdown_report: "# Rapor\n\n## Bölüm\n\nİlk paragraf.\n",
    llm: null,
  },
  "/api/analysis/usage/summary": { month_spend_usd: 1.2, budget_usd: 10, budget_exceeded: false },
  "/api/settings/schedule": { daily_time: "08:30", interval_minutes: 0 },
  "/api/stocks/ASELS/detail": {
    symbol: "ASELS",
    name: "Aselsan",
    instrument_id: 1,
    watched: true,
    signals: { last_close: 388, change_pct_1d: 2, trend: "yukari", ma50: 350, ma200: 300, rsi14: 62, rsi_signal: "notr", macd_cross: "yok", atr_pct: 3 },
    stance: { outlook: "yukari", outlook_label: "Yukarı", action_label: "AL", action_strength: "normal", reasons: ["r"], counter_points: ["c"], related_news: [] },
    price_history: [{ date: "2026-08-01", close: 350 }, { date: "2026-09-01", close: 388 }],
    fundamentals: { market_cap: 5e11, pe_ratio: 12, pb_ratio: 3, year_low: 200, year_high: 400 },
    news: [],
  },
};

beforeEach(() => {
  vi.stubGlobal("fetch", async (url: string) => {
    const p = String(url).split("?")[0];
    const key = Object.keys(MOCK)
      .filter((k) => p === k || p.startsWith(k))
      .sort((a, b) => b.length - a.length)[0];
    const body = key ? MOCK[key] : {};
    return {
      ok: true,
      status: 200,
      text: async () => JSON.stringify(body),
      json: async () => body,
    } as Response;
  });
  vi.stubGlobal(
    "EventSource",
    class {
      close() {}
    },
  );
  try {
    localStorage.clear();
  } catch {
    /* yok */
  }
});

function renderApp(path: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <ThemeProvider>
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={[path]}>
          <App />
        </MemoryRouter>
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

describe("sayfa render smoke", () => {
  it("Panel yüklenir ve veriyi gösterir", async () => {
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Panel" })).toBeInTheDocument();
    expect((await screen.findAllByText("Aselsan", {}, { timeout: 4000 })).length).toBeGreaterThan(0);
  });

  it("Haberler tarihe göre gruplanır (Bugün / Dün)", async () => {
    renderApp("/");
    expect(await screen.findByText("Bugünkü haber", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(await screen.findByText("Bugün")).toBeInTheDocument();
    expect(await screen.findByText("Dün")).toBeInTheDocument();
  });

  it("Veri durumu çubuğu her kategori için son güncelleme zamanını gösterir", async () => {
    renderApp("/");
    expect(await screen.findByText("Veri durumu", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(await screen.findByText("Fiyatlar:")).toBeInTheDocument();
    expect(await screen.findByText("Haberler:")).toBeInTheDocument();
    // "az önce" birden çok yerde olabilir
    expect((await screen.findAllByText(/az önce|dk önce|sa önce/)).length).toBeGreaterThan(0);
  });

  it("Portföy yüklenir, aksiyon planı ve rozet gösterilir", async () => {
    renderApp("/portfolio");
    expect(await screen.findByRole("heading", { name: "Portföy" })).toBeInTheDocument();
    expect(await screen.findByText("özet metni")).toBeInTheDocument();
    expect((await screen.findAllByText("AL ●")).length).toBeGreaterThan(0);
  });

  it("Lab sayfası motor seçicisini gösterir", async () => {
    renderApp("/lab");
    expect(await screen.findByRole("heading", { name: /Lab/ })).toBeInTheDocument();
    expect(await screen.findByText("Aktif Görünüm Motoru")).toBeInTheDocument();
  });

  it("Hisse detay + fiyat grafiği render olur", async () => {
    renderApp("/stocks/ASELS");
    expect(await screen.findByText(/ASELS — Aselsan/)).toBeInTheDocument();
    expect(await screen.findByText("Fiyat Geçmişi")).toBeInTheDocument();
  });

  it("Analiz sayfası raporu ve geçmiş listesini gösterir", async () => {
    renderApp("/analysis");
    expect(await screen.findByRole("heading", { name: "Rapor", level: 1 })).toBeInTheDocument();
    expect(await screen.findByText(/Geçmiş \(2\)/)).toBeInTheDocument();
    expect(await screen.findByText("Önceki analiz özeti.")).toBeInTheDocument();
  });

  it("Backtest ve Ayarlar hatasız yüklenir", async () => {
    renderApp("/backtest");
    expect(await screen.findByRole("heading", { name: "Backtest" })).toBeInTheDocument();
    renderApp("/settings");
    expect(await screen.findByRole("heading", { name: "Ayarlar" })).toBeInTheDocument();
  });
});

describe("useCountUp", () => {
  function Probe({ v }: { v: number }) {
    const c = useCountUp(v, 50);
    return <span data-testid="v">{c.toFixed(0)}</span>;
  }

  it("hedef değere ulaşır", async () => {
    render(<Probe v={100} />);
    await waitFor(() => expect(screen.getByTestId("v")).toHaveTextContent("100"), { timeout: 1000 });
  });

  it("değer değişince yeni hedefe geçer", async () => {
    function Wrap() {
      const [v, setV] = useState(100);
      return (
        <>
          <Probe v={v} />
          <button onClick={() => setV(300)}>set</button>
        </>
      );
    }
    render(<Wrap />);
    await waitFor(() => expect(screen.getByTestId("v")).toHaveTextContent("100"));
    act(() => {
      screen.getByText("set").click();
    });
    await waitFor(() => expect(screen.getByTestId("v")).toHaveTextContent("300"), { timeout: 1000 });
  });
});
