import { useState } from "react";
import { PageHeader, HeroNotice, SectionTitle, EmptyBlock } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useBacktest } from "@/lib/queries";
import { cn } from "@/lib/utils";
import type { BacktestAggregate, BacktestInstrument } from "@/lib/types";

const HORIZONS = [5, 10, 20];

function winRateCell(v: number | null) {
  if (v == null) return <span className="text-muted-foreground">yetersiz veri</span>;
  return (
    <span className={cn(v >= 55 ? "text-pos" : v <= 45 ? "text-neg" : "text-muted-foreground")}>
      %{v.toFixed(0)}
    </span>
  );
}
function pctCell(v: number | null) {
  if (v == null) return <span className="text-muted-foreground">—</span>;
  return (
    <span className={cn(v > 0 ? "text-pos" : v < 0 ? "text-neg" : "text-muted-foreground")}>
      {v > 0 ? "+" : ""}
      {v.toFixed(2)}%
    </span>
  );
}

export function BacktestPage() {
  const [run, setRun] = useState(false);
  const backtest = useBacktest(run);
  const [selected, setSelected] = useState(0);

  const data = backtest.data;

  return (
    <div>
      <PageHeader title="Backtest">
        <Button onClick={() => setRun(true)} disabled={backtest.isFetching}>
          ▶️ {backtest.isFetching ? "Çalıştırılıyor…" : "Backtest Çalıştır"}
        </Button>
      </PageHeader>
      <HeroNotice>
        <strong>Yatırım tavsiyesi değildir.</strong> Sonuçlar bir sinyalin <strong>geçmişte</strong>{" "}
        istatistiksel olarak nasıl davrandığını gösterir; gerçek bir alım-satım simülasyonu değildir ve
        geçmiş performans gelecek performansın göstergesi değildir.
      </HeroNotice>

      {!run ? (
        <EmptyBlock>Henüz çalıştırılmadı. "Backtest Çalıştır" ile başlayın.</EmptyBlock>
      ) : backtest.isFetching ? (
        <p className="text-sm text-muted-foreground">
          Çalıştırılıyor… (izlenen tüm enstrümanların geçmiş verisi taranıyor)
        </p>
      ) : backtest.isError ? (
        <p className="text-sm text-neg">{(backtest.error as Error).message}</p>
      ) : data ? (
        <>
          <p className="text-sm text-muted-foreground mb-4">
            {data.instruments.length} enstrüman tarandı.
          </p>

          <SectionTitle>Genel Özet (Tüm Enstrümanlar Birleşik)</SectionTitle>
          <AggregateTable rows={data.aggregate} />

          {data.instruments.length > 0 && (
            <>
              <SectionTitle>Enstrüman Bazında Detay</SectionTitle>
              <Select value={String(selected)} onValueChange={(v) => setSelected(Number(v))}>
                <SelectTrigger className="max-w-md">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {data.instruments.map((i, idx) => (
                    <SelectItem key={idx} value={String(idx)}>
                      {i.name} ({i.symbol}) — {i.total_price_points} gün veri
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <div className="mt-3">
                <InstrumentTable inst={data.instruments[selected]} />
              </div>
            </>
          )}
        </>
      ) : null}
    </div>
  );
}

function AggregateTable({ rows }: { rows: BacktestAggregate[] }) {
  if (!rows.length)
    return (
      <EmptyBlock>
        Yeterli örnek bulunamadı — daha fazla geçmiş fiyat verisi gerekebilir (Panel'den "Şimdi Veri
        Çek" ile birikimi artırın).
      </EmptyBlock>
    );

  const bySignal = new Map<string, { label: string; byH: Map<number, BacktestAggregate> }>();
  for (const r of rows) {
    if (!bySignal.has(r.signal_name))
      bySignal.set(r.signal_name, { label: r.signal_label, byH: new Map() });
    bySignal.get(r.signal_name)!.byH.set(r.horizon_days, r);
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Sinyal</TableHead>
          {HORIZONS.map((h) => (
            <TableHead key={h}>
              {h} gün — Başarı / Ort. Getiri / N
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {[...bySignal.values()].map((s) => (
          <TableRow key={s.label}>
            <TableCell className="font-medium">{s.label}</TableCell>
            {HORIZONS.map((h) => {
              const r = s.byH.get(h);
              return (
                <TableCell key={h}>
                  {r ? (
                    <span className="flex gap-2 text-sm">
                      {winRateCell(r.win_rate)} · {pctCell(r.avg_return_pct)} ·{" "}
                      <span className="text-muted-foreground">{r.total_samples}</span>
                    </span>
                  ) : (
                    <span className="text-muted-foreground text-sm">yetersiz veri</span>
                  )}
                </TableCell>
              );
            })}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function InstrumentTable({ inst }: { inst: BacktestInstrument | undefined }) {
  if (!inst) return null;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Sinyal</TableHead>
          {HORIZONS.map((h) => (
            <TableHead key={h}>{h}g Başarı / Getiri / N</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {inst.signals.map((sig) => (
          <TableRow key={sig.signal_name}>
            <TableCell className="font-medium">{sig.signal_label}</TableCell>
            {HORIZONS.map((h) => {
              const o = sig.outcomes.find((x) => x.horizon_days === h);
              return (
                <TableCell key={h}>
                  {o && o.sample_count > 0 ? (
                    <span className="flex gap-2 text-sm">
                      {winRateCell(o.win_rate)} · {pctCell(o.avg_return_pct)} ·{" "}
                      <span className="text-muted-foreground">{o.sample_count}</span>
                    </span>
                  ) : (
                    <span className="text-muted-foreground text-sm">tetiklenme yok</span>
                  )}
                </TableCell>
              );
            })}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
