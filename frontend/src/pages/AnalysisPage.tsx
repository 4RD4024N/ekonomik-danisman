import { useState } from "react";
import { BarChart3, History, Cpu, Check } from "lucide-react";
import { PageHeader, HeroNotice, SectionTitle, EmptyBlock } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { MarkdownReport } from "@/components/MarkdownReport";
import {
  useLatestAnalysis,
  useAnalysisHistory,
  useAnalysisDetail,
  useRunAnalysis,
  useUsageSummary,
} from "@/lib/queries";
import { fmtDateTime, cn } from "@/lib/utils";

const REASONS: Record<string, string> = {
  no_api_key: "ANTHROPIC_API_KEY tanımlı değil",
  budget_exceeded: "aylık LLM bütçesi aşıldı",
  request_failed: "LLM isteği başarısız oldu",
};

export function AnalysisPage() {
  const latest = useLatestAnalysis();
  const history = useAnalysisHistory();
  const usage = useUsageSummary();
  const run = useRunAnalysis();

  const [useLlm, setUseLlm] = useState(true);
  const [ingestFirst, setIngestFirst] = useState(true);
  const [status, setStatus] = useState("");
  // Seçili geçmiş analiz (null = en son / yeni üretilen gösterilir)
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const detail = useAnalysisDetail(selectedId);

  const freshResult = run.data;
  const viewingHistory = selectedId !== null;

  // Hâlihazırda gösterilen analizin id'si (liste vurgusu için)
  const displayedId = viewingHistory
    ? selectedId
    : (freshResult?.id ?? (latest.data?.exists ? latest.data.id : null));

  const markdown = viewingHistory
    ? (detail.data?.markdown_report ?? "")
    : (freshResult?.markdown_report ??
      (latest.data?.exists ? latest.data.markdown_report : ""));

  const shownMeta = viewingHistory
    ? detail.data
    : freshResult
      ? { created_at: freshResult.created_at, type: "manual", llm: freshResult.llm }
      : latest.data?.exists
        ? latest.data
        : null;

  async function handleRun() {
    setSelectedId(null);
    setStatus(
      (ingestFirst ? "Veri çekiliyor + " : "") +
        (useLlm
          ? "analiz üretiliyor… (haber sınıflama + AI sentezi, biraz sürebilir)"
          : "analiz üretiliyor… (deterministik)"),
    );
    try {
      const r = await run.mutateAsync({ useLlm, ingestFirst });
      let msg = `Tamamlandı: ${fmtDateTime(r.created_at)} UTC`;
      if (r.ingest_meta) {
        msg += ` · veri: ${r.ingest_meta.prices_ok}/${r.ingest_meta.prices_total} fiyat, ${r.ingest_meta.macro_ok} makro, ${r.ingest_meta.news_ok} haber kaynağı güncellendi`;
      }
      if (useLlm && !r.llm) {
        msg += ` · AI sentezi atlandı (${REASONS[r.llm_meta.reason] || r.llm_meta.reason || "bilinmeyen sebep"})`;
      }
      setStatus(msg);
    } catch (e) {
      setStatus("Analiz üretme sırasında hata oluştu: " + (e instanceof Error ? e.message : ""));
    }
  }

  const items = history.data?.items ?? [];

  return (
    <div>
      <PageHeader title="Analiz">
        <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-border px-3 py-1.5 text-sm text-muted-foreground transition-colors hover:bg-secondary">
          <input
            type="checkbox"
            className="accent-primary"
            checked={ingestFirst}
            onChange={(e) => setIngestFirst(e.target.checked)}
          />
          Önce veri çek
        </label>
        <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-border px-3 py-1.5 text-sm text-muted-foreground transition-colors hover:bg-secondary">
          <input
            type="checkbox"
            className="accent-primary"
            checked={useLlm}
            onChange={(e) => setUseLlm(e.target.checked)}
          />
          AI sentezi dahil et
        </label>
        <Button onClick={handleRun} disabled={run.isPending}>
          <BarChart3 className={cn("h-4 w-4", run.isPending && "animate-pulse")} />
          {run.isPending ? "Üretiliyor…" : "Şimdi Analiz Et"}
        </Button>
      </PageHeader>

      <HeroNotice>
        <strong className="font-semibold">Yatırım tavsiyesi değildir.</strong> Deterministik bölümler
        kural tabanlı göstergelerden, "🤖 Yapay Zeka Sentezi" bölümü Claude ile üretilir — ikisi de
        kesin öngörü değildir.
      </HeroNotice>

      {status && <p className="mb-1 text-sm text-muted-foreground">{status}</p>}
      {usage.data && (
        <p className="mb-4 text-sm text-muted-foreground">
          Bu ay LLM harcaması:{" "}
          <span className="tabular-nums">
            ${usage.data.month_spend_usd.toFixed(2)} / ${usage.data.budget_usd.toFixed(2)}
          </span>
          {usage.data.budget_exceeded ? " ⚠️ bütçe aşıldı, AI sentezi devre dışı kalır" : ""}
        </p>
      )}

      <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
        {/* Geçmiş listesi */}
        <div>
          <SectionTitle className="!mt-0">
            <span className="flex items-center gap-1.5">
              <History className="h-4 w-4" />
              Geçmiş ({items.length})
            </span>
          </SectionTitle>
          {history.isLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="skeleton h-14" />
              ))}
            </div>
          ) : !items.length ? (
            <p className="text-sm text-muted-foreground">Henüz analiz üretilmedi.</p>
          ) : (
            <div className="stagger space-y-1.5">
              {items.map((it) => {
                const active = displayedId === it.id;
                return (
                  <button
                    key={it.id}
                    onClick={() => setSelectedId(selectedId === it.id ? null : it.id)}
                    className={cn(
                      "block w-full rounded-lg border px-3 py-2 text-left transition-all",
                      active
                        ? "border-primary bg-primary/10"
                        : "border-border hover:border-primary/40 hover:bg-muted/40 hover:-translate-y-px",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium tabular-nums">
                        {fmtDateTime(it.created_at)}
                      </span>
                      {it.has_llm && (
                        <span
                          className="inline-flex items-center gap-0.5 text-2xs text-primary"
                          title="AI sentezi dahil"
                        >
                          <Cpu className="h-3 w-3" />
                          AI
                        </span>
                      )}
                    </div>
                    {it.preview && (
                      <p className="mt-0.5 line-clamp-2 text-2xs text-muted-foreground leading-snug">
                        {it.preview}
                      </p>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Rapor içeriği */}
        <div>
          {run.isPending || (viewingHistory && detail.isLoading) ? (
            <ReportSkeleton pending={run.isPending} ingesting={run.isPending && ingestFirst} />
          ) : markdown ? (
            <Card
              key={viewingHistory ? `h-${selectedId}` : freshResult ? "fresh" : "stored"}
              className="animate-fade-in-up"
            >
              <CardContent className="pt-4">
                <div className="mb-3 flex flex-wrap items-center gap-2">
                  {freshResult && !viewingHistory ? (
                    <span className="inline-flex items-center gap-1.5 rounded-md bg-pos/12 px-2 py-0.5 text-xs font-medium text-pos animate-scale-in">
                      <Check className="h-3 w-3" /> Şimdi üretildi
                    </span>
                  ) : viewingHistory ? (
                    <span className="inline-flex items-center gap-1.5 rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-muted-foreground">
                      <History className="h-3 w-3" /> Geçmiş analiz
                    </span>
                  ) : null}
                  {shownMeta && (
                    <span className="text-xs text-muted-foreground">
                      {fmtDateTime(shownMeta.created_at)} UTC · tür: {shownMeta.type}
                      {shownMeta.llm ? " · 🤖 AI sentezi dahil" : ""}
                    </span>
                  )}
                  {viewingHistory && (
                    <Button size="sm" variant="ghost" onClick={() => setSelectedId(null)}>
                      En sona dön
                    </Button>
                  )}
                </div>
                <MarkdownReport markdown={markdown} />
              </CardContent>
            </Card>
          ) : (
            <EmptyBlock>
              Henüz rapor yok. "Şimdi Analiz Et" ile bir rapor üretin — "Önce veri çek" seçiliyse
              güncel veriyle çalışır.
            </EmptyBlock>
          )}
        </div>
      </div>
    </div>
  );
}

function ReportSkeleton({ pending, ingesting }: { pending: boolean; ingesting?: boolean }) {
  return (
    <div className="rounded-xl border border-border bg-card card-shadow p-5">
      {pending && (
        <div className="mb-4 flex items-center gap-2 text-sm text-muted-foreground">
          <span className="inline-block h-3.5 w-3.5 rounded-full border-2 border-current border-t-transparent animate-spin" />
          {ingesting ? "Veri çekiliyor, ardından rapor üretilecek…" : "Rapor üretiliyor…"}
        </div>
      )}
      <div className="space-y-3">
        <div className="skeleton h-6 w-1/3" />
        <div className="skeleton h-4 w-2/3" />
        <div className="skeleton h-4 w-1/2" />
        <div className="skeleton h-24 w-full" />
        <div className="skeleton h-4 w-3/4" />
        <div className="skeleton h-4 w-2/5" />
      </div>
    </div>
  );
}
