import { useState } from "react";
import { BarChart3 } from "lucide-react";
import { PageHeader, HeroNotice } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { MarkdownReport } from "@/components/MarkdownReport";
import { useLatestAnalysis, useRunAnalysis, useUsageSummary } from "@/lib/queries";
import { fmtDateTime } from "@/lib/utils";

const REASONS: Record<string, string> = {
  no_api_key: "ANTHROPIC_API_KEY tanımlı değil",
  budget_exceeded: "aylık LLM bütçesi aşıldı",
  request_failed: "LLM isteği başarısız oldu",
};

export function AnalysisPage() {
  const latest = useLatestAnalysis();
  const usage = useUsageSummary();
  const run = useRunAnalysis();
  const [useLlm, setUseLlm] = useState(true);
  const [status, setStatus] = useState("");

  const result = run.data;
  const markdown = result?.markdown_report ?? (latest.data?.exists ? latest.data.markdown_report : "");

  async function handleRun() {
    setStatus(
      useLlm
        ? "Analiz üretiliyor… (haber sınıflama + AI sentezi, biraz sürebilir)"
        : "Analiz üretiliyor… (yalnızca deterministik, hızlı)",
    );
    try {
      const r = await run.mutateAsync(useLlm);
      let msg = `Tamamlandı: ${fmtDateTime(r.created_at)} UTC`;
      if (useLlm && !r.llm) {
        msg += ` — AI sentezi atlandı (${REASONS[r.llm_meta.reason] || r.llm_meta.reason || "bilinmeyen sebep"})`;
      }
      setStatus(msg);
    } catch (e) {
      setStatus("Analiz üretme sırasında hata oluştu: " + (e instanceof Error ? e.message : ""));
    }
  }

  return (
    <div>
      <PageHeader title="Analiz">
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
          <BarChart3 className="h-4 w-4" />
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

      {latest.isLoading || run.isPending ? (
        <ReportSkeleton pending={run.isPending} />
      ) : markdown ? (
        <Card key={result ? "fresh" : "stored"} className="animate-fade-in-up">
          <CardContent className="pt-4">
            {result ? (
              <div className="mb-2 inline-flex items-center gap-1.5 rounded-md bg-pos/12 px-2 py-0.5 text-xs font-medium text-pos animate-scale-in">
                ● Şimdi üretildi{result.llm ? " · 🤖 AI sentezi dahil" : ""}
              </div>
            ) : (
              latest.data?.exists && (
                <div className="text-xs text-muted-foreground mb-2">
                  Son üretim: {fmtDateTime(latest.data.created_at)} UTC · tür: {latest.data.type}
                  {latest.data.llm ? " · 🤖 AI sentezi dahil" : ""}
                </div>
              )
            )}
            <MarkdownReport markdown={markdown} />
          </CardContent>
        </Card>
      ) : (
        <p className="text-sm text-muted-foreground">
          Henüz rapor yok. "Şimdi Analiz Et" ile mevcut veriden bir rapor üretebilirsiniz.
        </p>
      )}
    </div>
  );
}

function ReportSkeleton({ pending }: { pending: boolean }) {
  return (
    <div className="rounded-xl border border-border bg-card card-shadow p-5">
      {pending && (
        <div className="mb-4 flex items-center gap-2 text-sm text-muted-foreground">
          <span className="inline-block h-3.5 w-3.5 rounded-full border-2 border-current border-t-transparent animate-spin" />
          Rapor üretiliyor…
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
