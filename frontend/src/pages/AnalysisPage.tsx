import { useState } from "react";
import { PageHeader, HeroNotice, LoadingBlock } from "@/components/common";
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
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} />
          AI sentezi dahil et
        </label>
        <Button onClick={handleRun} disabled={run.isPending}>
          📊 {run.isPending ? "Üretiliyor…" : "Şimdi Analiz Et"}
        </Button>
      </PageHeader>

      <HeroNotice>
        <strong>Yatırım tavsiyesi değildir.</strong> Deterministik bölümler kural tabanlı
        göstergelerden, "🤖 Yapay Zeka Sentezi" bölümü Claude ile üretilir — ikisi de kesin öngörü
        değildir.
      </HeroNotice>

      {status && <p className="text-sm text-muted-foreground mb-1">{status}</p>}
      {usage.data && (
        <p className="text-sm text-muted-foreground mb-4">
          Bu ay LLM harcaması: ${usage.data.month_spend_usd.toFixed(2)} / $
          {usage.data.budget_usd.toFixed(2)}
          {usage.data.budget_exceeded ? " ⚠️ bütçe aşıldı, AI sentezi devre dışı kalır" : ""}
        </p>
      )}

      {latest.isLoading ? (
        <LoadingBlock />
      ) : markdown ? (
        <Card>
          <CardContent className="pt-4">
            {result ? (
              <div className="text-xs text-muted-foreground mb-2">
                Şimdi üretildi{result.llm ? " · 🤖 AI sentezi dahil" : ""}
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
