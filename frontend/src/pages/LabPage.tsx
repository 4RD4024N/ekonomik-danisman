import { useState } from "react";
import { FlaskConical, Play, Check, TrendingUp } from "lucide-react";
import { PageHeader, HeroNotice, SectionTitle, EmptyBlock } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useEvaluation, useScorerChoice, useSetScorer } from "@/lib/queries";
import { cn } from "@/lib/utils";
import type { EvalMetrics, ScorerHorizonReport } from "@/lib/types";

function acc(v: number | null) {
  if (v == null) return <span className="text-muted-foreground">—</span>;
  return (
    <span className={cn("tabular-nums font-medium", v >= 53 ? "text-pos" : v <= 47 ? "text-neg" : "")}>
      %{v.toFixed(1)}
    </span>
  );
}
function ret(v: number | null) {
  if (v == null) return <span className="text-muted-foreground">—</span>;
  return <span className={cn("tabular-nums", v > 0 ? "text-pos" : v < 0 ? "text-neg" : "")}>{v > 0 ? "+" : ""}{v.toFixed(2)}%</span>;
}

export function LabPage() {
  const [run, setRun] = useState(false);
  const evalQ = useEvaluation(run);
  const choice = useScorerChoice();
  const setScorer = useSetScorer();
  const [refH, setRefH] = useState<number | null>(null);

  const data = evalQ.data;
  const horizons = data?.horizons ?? [];
  const horizon = refH ?? horizons[Math.floor(horizons.length / 2)] ?? 10;

  const byH = (data?.by_scorer ?? []).filter((r) => r.horizon === horizon);
  const best = data?.ranking?.[0]?.scorer;

  return (
    <div>
      <PageHeader
        title="Lab — Motor Karşılaştırma"
        subtitle="Farklı görünüm skorlama yöntemlerinin geçmişte ne kadar isabetli yön tutturduğunu walk-forward + zaman-serisi k-fold ile ölçer. Kazananı aktif motor yapabilirsiniz."
      >
        <Button onClick={() => setRun(true)} disabled={evalQ.isFetching}>
          <Play className={cn("h-4 w-4", evalQ.isFetching && "animate-pulse")} />
          {evalQ.isFetching ? "Değerlendiriliyor…" : "Değerlendirmeyi Çalıştır"}
        </Button>
      </PageHeader>

      <HeroNotice>
        <strong className="font-semibold">Yatırım tavsiyesi değildir.</strong> Geçmiş isabet gelecek
        performansı garanti etmez. Sonuçlar mevcut (sınırlı) fiyat geçmişine ve o dönemin piyasa
        rejimine bağlıdır — özellikle out-of-sample örnek sayısı düşükse ihtiyatla yorumlayın.
      </HeroNotice>

      {choice.data && (
        <Card className="mb-6">
          <CardHeader className="pb-3">
            <CardTitle className="text-base flex items-center gap-2">
              <FlaskConical className="h-4 w-4 text-primary" />
              Aktif Görünüm Motoru
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap gap-2">
              {choice.data.available.map((name) => {
                const active = name === choice.data!.active;
                return (
                  <button
                    key={name}
                    onClick={() => setScorer.mutate(name)}
                    disabled={setScorer.isPending}
                    className={cn(
                      "rounded-lg border px-3 py-2 text-left transition-colors",
                      active
                        ? "border-primary bg-primary/10"
                        : "border-border hover:border-primary/40 hover:bg-muted/40",
                    )}
                  >
                    <div className="flex items-center gap-1.5 font-medium text-sm">
                      {active && <Check className="h-3.5 w-3.5 text-primary" />}
                      {name}
                      {name === best && (
                        <Badge variant="pos" className="ml-1">
                          <TrendingUp className="mr-0.5 h-3 w-3" />
                          en iyi
                        </Badge>
                      )}
                      {name === choice.data!.default && !active && (
                        <span className="text-2xs text-muted-foreground">(varsayılan)</span>
                      )}
                    </div>
                    <div className="mt-0.5 max-w-xs text-2xs text-muted-foreground leading-snug">
                      {choice.data!.descriptions[name]}
                    </div>
                  </button>
                );
              })}
            </div>
            <p className="mt-3 text-2xs text-muted-foreground">
              Aktif motor tüm AL/TUT/SAT rozetlerini (Portföy, Hisse detay, Analiz raporu) besler.
            </p>
          </CardContent>
        </Card>
      )}

      {!run ? (
        <EmptyBlock>
          "Değerlendirmeyi Çalıştır" ile motorları karşılaştırın. Birkaç saniye sürer.
        </EmptyBlock>
      ) : evalQ.isFetching ? (
        <p className="text-sm text-muted-foreground">
          Her motor için geçmişteki her gün skor üretiliyor ve forward getiriyle karşılaştırılıyor…
        </p>
      ) : evalQ.isError ? (
        <p className="text-sm text-neg">{(evalQ.error as Error).message}</p>
      ) : data ? (
        <>
          {data.notes.map((n, i) => (
            <div
              key={i}
              className="mb-4 rounded-lg border border-warn/30 bg-warn/[0.07] px-4 py-2.5 text-sm"
            >
              ⚠️ {n}
            </div>
          ))}

          <p className="text-sm text-muted-foreground">
            {data.instruments_evaluated.length} hisse/endeks · {data.total_days_scored} gün-örnek
            değerlendirildi ({data.instruments_evaluated.join(", ")}).
          </p>

          <SectionTitle
            action={
              <div className="flex gap-1">
                {horizons.map((h) => (
                  <Button
                    key={h}
                    size="sm"
                    variant={h === horizon ? "secondary" : "ghost"}
                    onClick={() => setRefH(h)}
                  >
                    {h} gün
                  </Button>
                ))}
              </div>
            }
          >
            Sıralama — {horizon} Gün İleriye
          </SectionTitle>

          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>#</TableHead>
                <TableHead>Motor</TableHead>
                <TableHead className="text-right" title="Out-of-sample yön isabeti">
                  OOS İsabet
                </TableHead>
                <TableHead className="text-right" title="Zaman-serisi k-fold ortalama ± std">
                  k-fold
                </TableHead>
                <TableHead className="text-right" title="Sinyal yönüne göre işaretli ort. getiri">
                  Ort. Getiri
                </TableHead>
                <TableHead className="text-right" title="Getiri / getiri std (Sharpe-benzeri)">
                  Getiri/Vol
                </TableHead>
                <TableHead className="text-right" title="Al-tut stratejisine karşı fark">
                  vs Al-Tut
                </TableHead>
                <TableHead className="text-right">Kapsam</TableHead>
                <TableHead className="text-right">n</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.ranking.map((r, i) => (
                <TableRow key={r.scorer} className={cn(i === 0 && "bg-pos/[0.06]")}>
                  <TableCell className="text-muted-foreground tabular-nums">{i + 1}</TableCell>
                  <TableCell className="font-medium">
                    {r.scorer}
                    {r.scorer === choice.data?.active && (
                      <Badge variant="secondary" className="ml-2">
                        aktif
                      </Badge>
                    )}
                  </TableCell>
                  <TableCell className="text-right">{acc(r.oos_accuracy)}</TableCell>
                  <TableCell className="text-right text-sm tabular-nums text-muted-foreground">
                    {r.cv_accuracy_mean != null
                      ? `%${r.cv_accuracy_mean.toFixed(0)}${r.cv_accuracy_std != null ? ` ±${r.cv_accuracy_std.toFixed(0)}` : ""}`
                      : "—"}
                  </TableCell>
                  <TableCell className="text-right">{ret(r.oos_avg_return)}</TableCell>
                  <TableCell className="text-right text-sm tabular-nums">
                    {r.oos_return_per_vol != null ? r.oos_return_per_vol.toFixed(2) : "—"}
                  </TableCell>
                  <TableCell className="text-right">{ret(r.oos_vs_buy_hold)}</TableCell>
                  <TableCell className="text-right text-sm tabular-nums text-muted-foreground">
                    {r.oos_coverage != null ? `%${r.oos_coverage.toFixed(0)}` : "—"}
                  </TableCell>
                  <TableCell className="text-right text-sm tabular-nums text-muted-foreground">
                    {r.oos_n_signals}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>

          <p className="mt-2 text-2xs text-muted-foreground">
            <strong>OOS İsabet</strong>: verinin son %40'ında (motorun görmediği dönem) AL sinyali
            sonrası fiyat yükseldi / SAT sinyali sonrası düştü oranı. <strong>k-fold</strong>: dönem 4
            bloğa bölünüp her biri ayrı test edildiğinde isabet ortalaması ± dağılımı (düşük std =
            tutarlı). %50 = yazı-tura.
          </p>

          <SectionTitle>Ayrıntılı Metrikler — {horizon} Gün</SectionTitle>
          <div className="stagger grid gap-3 md:grid-cols-2">
            {byH.map((r) => (
              <ScorerCard key={r.scorer} r={r} active={r.scorer === choice.data?.active} />
            ))}
          </div>
        </>
      ) : null}
    </div>
  );
}

function metricRow(label: string, m: EvalMetrics) {
  return (
    <div className="grid grid-cols-[1fr_auto_auto_auto] gap-x-3 py-1 text-sm">
      <span className="text-muted-foreground">{label}</span>
      <span className="tabular-nums" title="yön isabeti">
        {m.directional_accuracy != null ? `%${m.directional_accuracy.toFixed(0)}` : "—"}
      </span>
      <span className="tabular-nums" title="ort. sinyal getirisi">
        {m.avg_signal_return != null ? `${m.avg_signal_return > 0 ? "+" : ""}${m.avg_signal_return.toFixed(2)}%` : "—"}
      </span>
      <span className="tabular-nums text-muted-foreground" title="sinyal sayısı">
        n={m.n_signals}
      </span>
    </div>
  );
}

function ScorerCard({ r, active }: { r: ScorerHorizonReport; active: boolean }) {
  return (
    <Card className={cn(active && "border-primary/50")}>
      <CardHeader className="pb-2">
        <CardTitle className="text-base flex items-center gap-2">
          {r.scorer}
          {active && (
            <Badge variant="secondary" className="text-2xs">
              aktif
            </Badge>
          )}
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-[1fr_auto_auto_auto] gap-x-3 border-b border-border pb-1 text-2xs uppercase tracking-wide text-muted-foreground">
          <span />
          <span>isabet</span>
          <span>getiri</span>
          <span>n</span>
        </div>
        {metricRow("Genel", r.overall)}
        {metricRow("In-sample", r.in_sample)}
        {metricRow("Out-of-sample", r.out_of_sample)}
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-2xs text-muted-foreground">
          <span>
            Güçlü sinyal isabeti:{" "}
            {r.out_of_sample.strong_accuracy != null
              ? `%${r.out_of_sample.strong_accuracy.toFixed(0)}`
              : "yetersiz"}
          </span>
          <span>
            AL/SAT/TUT: {r.overall.n_al}/{r.overall.n_sat}/{r.overall.n_tut}
          </span>
        </div>
      </CardContent>
    </Card>
  );
}
