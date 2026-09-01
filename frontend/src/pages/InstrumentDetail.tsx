import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useMutation } from "@tanstack/react-query";
import { api, type ApiError } from "@/lib/api";
import { ArrowLeft, Sparkles } from "lucide-react";
import {
  PageHeader,
  HeroNotice,
  LoadingBlock,
  ErrorBlock,
  SectionTitle,
  ActionBadge,
  StatCard,
} from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PriceChart } from "@/components/PriceChart";
import { useOpenPosition } from "@/lib/queries";
import { fmtNum, fmtDateTime } from "@/lib/utils";
import type { StockDetail, StockAiSynthesis } from "@/lib/types";

const TREND: Record<string, string> = {
  yukari: "Yukarı trend",
  asagi: "Aşağı trend",
  notr: "Nötr",
  yetersiz_veri: "Yetersiz veri",
};
const RSI: Record<string, string> = {
  asiri_satim: "Aşırı satım",
  asiri_alim: "Aşırı alım",
  notr: "Nötr",
  yetersiz_veri: "Yetersiz veri",
};
const AI_REASONS: Record<string, string> = {
  no_api_key: "ANTHROPIC_API_KEY tanımlı değil",
  budget_exceeded: "aylık LLM bütçesi aşıldı",
  request_failed: "LLM isteği başarısız oldu",
  parse_failed: "LLM yanıtı işlenemedi",
};

export function InstrumentDetail({ kind }: { kind: "stocks" | "funds" }) {
  const { symbol = "" } = useParams();
  const base = `/api/${kind}`;

  const detail = useQuery({
    queryKey: [`${kind}-detail`, symbol],
    queryFn: () => api.get<StockDetail>(`${base}/${encodeURIComponent(symbol)}/detail`),
  });

  const ai = useMutation({
    mutationFn: () =>
      api.post<{ llm: StockAiSynthesis | null; reason: string }>(
        `/api/stocks/${encodeURIComponent(symbol)}/ai-synthesis`,
      ),
  });

  const d = detail.data;

  return (
    <div>
      <PageHeader title={d ? `${d.symbol} — ${d.name}` : symbol}>
        <Button asChild variant="ghost" size="sm">
          <Link to={kind === "stocks" ? "/stocks" : "/funds"}>
            <ArrowLeft className="h-4 w-4" />
            {kind === "stocks" ? "Hisseler" : "Fonlar"}
          </Link>
        </Button>
      </PageHeader>
      <HeroNotice>
        <strong className="font-semibold">Yatırım tavsiyesi değildir.</strong> Aşağıdaki veriler
        bilgilendirme amaçlıdır.
      </HeroNotice>

      {detail.isLoading ? (
        <LoadingBlock />
      ) : detail.isError ? (
        <ErrorBlock error={detail.error} />
      ) : d ? (
        <div className="space-y-6">
          {d.stance && (
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <ActionBadge
                      action={d.stance.action_label}
                      strong={d.stance.action_strength === "guclu"}
                      size="lg"
                    />
                    <CardTitle className="text-base">
                      Teknik Görünüm ·{" "}
                      <span className="text-muted-foreground font-normal">{d.stance.outlook_label}</span>
                    </CardTitle>
                  </div>
                  {kind === "stocks" && (
                    <Button size="sm" variant="outline" onClick={() => ai.mutate()} disabled={ai.isPending}>
                      <Sparkles className="h-3.5 w-3.5" />
                      {ai.isPending ? "Analiz ediliyor…" : "AI ile İncele"}
                    </Button>
                  )}
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="text-xs text-muted-foreground">
                  AL/TUT/SAT rozeti, kural tabanlı teknik göstergeler + güncel faiz/risk iştahından
                  üretilen deterministik bir özet etikettir — kişiye özel bir yatırım tavsiyesi değildir.
                </p>
                <ul className="space-y-1 text-sm">
                  {d.stance.reasons.map((r, i) => (
                    <li key={i}>✅ {r}</li>
                  ))}
                  {d.stance.counter_points.map((r, i) => (
                    <li key={i}>⚠️ {r}</li>
                  ))}
                </ul>
                {d.stance.related_news.length > 0 ? (
                  <div>
                    <div className="text-xs uppercase text-muted-foreground mt-3 mb-1">
                      İlgili Güncel Haberler
                    </div>
                    <ul className="space-y-1 text-sm">
                      {d.stance.related_news.map((n, i) => (
                        <li key={i}>
                          📰{" "}
                          <a
                            href={n.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-primary underline"
                          >
                            {n.title}
                          </a>{" "}
                          <span className="text-xs text-muted-foreground">({n.source})</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    Güncel haber akışında bu enstrümanla doğrudan ilişkili bir haber bulunamadı.
                  </p>
                )}

                {ai.data &&
                  (ai.data.llm ? (
                    <div className="rounded-lg border border-border bg-muted/30 p-3 mt-3">
                      <div className="font-semibold text-sm mb-1">🤖 AI Sentezi</div>
                      <p className="text-sm">{ai.data.llm.outlook_summary}</p>
                      <ul className="mt-2 space-y-1 text-sm">
                        {ai.data.llm.drivers.map((r, i) => (
                          <li key={i}>✅ {r}</li>
                        ))}
                        {ai.data.llm.risks.map((r, i) => (
                          <li key={i}>⚠️ {r}</li>
                        ))}
                      </ul>
                      <p className="text-xs text-muted-foreground mt-2">
                        {ai.data.llm.relevant_news_summary}
                      </p>
                      <p className="text-xs text-muted-foreground italic mt-1">
                        {ai.data.llm.uncertainty_note}
                      </p>
                    </div>
                  ) : (
                    <p className="text-xs text-muted-foreground mt-2">
                      AI sentezi alınamadı ({AI_REASONS[ai.data.reason] ?? ai.data.reason}). Deterministik
                      görünüm geçerliliğini koruyor.
                    </p>
                  ))}
                {ai.isError && (
                  <p className="text-xs text-neg mt-2">{(ai.error as Error).message}</p>
                )}
              </CardContent>
            </Card>
          )}

          {d.signals && d.signals.last_close != null && (
            <div className="stagger grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard label="Son Kapanış" value={fmtNum(d.signals.last_close, 4)} sub="TRY" />
              <StatCard
                label="Trend"
                value={<span className="text-lg">{TREND[d.signals.trend] ?? d.signals.trend}</span>}
                sub={`MA50 ${fmtNum(d.signals.ma50, 2)} · MA200 ${fmtNum(d.signals.ma200, 2)}`}
              />
              <StatCard
                label="RSI(14)"
                value={d.signals.rsi14 != null ? d.signals.rsi14.toFixed(1) : "—"}
                sub={RSI[d.signals.rsi_signal] ?? ""}
              />
              <StatCard
                label="Volatilite (ATR%)"
                value={d.signals.atr_pct != null ? `%${d.signals.atr_pct.toFixed(2)}` : "—"}
              />
            </div>
          )}

          {d.price_history.length >= 2 && (
            <div>
              <SectionTitle>Fiyat Geçmişi</SectionTitle>
              <Card>
                <CardContent className="pt-4">
                  <PriceChart data={d.price_history} />
                </CardContent>
              </Card>
            </div>
          )}

          {d.fundamentals && (
            <div>
              <SectionTitle>Temel Veriler</SectionTitle>
              <div className="stagger grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <StatCard
                  label="Piyasa Değeri"
                  value={
                    d.fundamentals.market_cap
                      ? `${fmtNum(d.fundamentals.market_cap / 1e9, 1)} Mr₺`
                      : "—"
                  }
                />
                <StatCard label="F/K" value={fmtNum(d.fundamentals.pe_ratio)} />
                <StatCard label="P/B" value={fmtNum(d.fundamentals.pb_ratio)} />
                <StatCard
                  label="52 Hafta Aralığı"
                  value={
                    <span className="text-lg">
                      {fmtNum(d.fundamentals.year_low)} — {fmtNum(d.fundamentals.year_high)}
                    </span>
                  }
                />
              </div>
            </div>
          )}

          {d.news && d.news.length > 0 && (
            <div>
              <SectionTitle>KAP Bildirimleri (Son)</SectionTitle>
              <div className="space-y-2">
                {d.news.map((n, i) => (
                  <a
                    key={i}
                    href={n.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="block rounded-lg border border-border p-3 hover:bg-muted/30"
                  >
                    <div className="text-xs text-muted-foreground">{fmtDateTime(n.published_at)}</div>
                    <div className="text-sm font-medium mt-0.5">{n.title}</div>
                  </a>
                ))}
              </div>
            </div>
          )}

          {kind === "stocks" && <AddToPortfolio instrumentId={d.instrument_id} />}
        </div>
      ) : null}
    </div>
  );
}

function AddToPortfolio({ instrumentId }: { instrumentId: number | null }) {
  const openPosition = useOpenPosition();
  const [quantity, setQuantity] = useState("");
  const [price, setPrice] = useState("");
  const [msg, setMsg] = useState<React.ReactNode>("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!instrumentId) {
      setMsg("Bu hisse henüz izleme listenizde değil, önce 'Hisseler' sayfasından ekleyin.");
      return;
    }
    setMsg("Kaydediliyor…");
    try {
      await openPosition.mutateAsync({
        instrument_id: instrumentId,
        manual_label: "",
        asset_class: "bist",
        quantity: parseFloat(quantity),
        price: parseFloat(price),
        currency: "TRY",
        notes: "",
      });
      setMsg(
        <>
          Portföye eklendi.{" "}
          <Link to="/portfolio" className="underline">
            Portföyü görüntüle
          </Link>
        </>,
      );
      setQuantity("");
      setPrice("");
    } catch (err) {
      setMsg((err as ApiError).detail ?? "Hata");
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Portföye Ekle</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-sm text-muted-foreground mb-2">
          Bu hisseden alım yaptıysanız buradan doğrudan pozisyon açabilirsiniz.
        </p>
        <form onSubmit={submit} className="space-y-1 max-w-sm">
          <Label>Miktar (küsüratlı olabilir)</Label>
          <Input
            type="number"
            step="any"
            min="0"
            inputMode="decimal"
            required
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
          />
          <Label>Alım fiyatı (birim başına, TRY)</Label>
          <Input
            type="number"
            step="any"
            min="0"
            required
            value={price}
            onChange={(e) => setPrice(e.target.value)}
          />
          <div className="pt-3">
            <Button type="submit" disabled={openPosition.isPending}>
              Portföye Ekle
            </Button>
          </div>
          {msg && <p className="text-sm text-muted-foreground pt-2">{msg}</p>}
        </form>
      </CardContent>
    </Card>
  );
}
