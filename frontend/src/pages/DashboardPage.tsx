import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { RefreshCw, ArrowUpRight, ArrowDownRight, ExternalLink, Wallet, LineChart } from "lucide-react";
import {
  PageHeader,
  HeroNotice,
  SectionTitle,
  SkeletonCards,
  Sparkline,
  ChangeText,
  StatCard,
  AnimatedNumber,
} from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  useMarketSummary,
  useMacroSummary,
  useNews,
  useAlerts,
  useMarkAllAlertsRead,
  useIngest,
  usePortfolio,
  useLatestAnalysis,
} from "@/lib/queries";
import { ASSET_CLASS_LABELS } from "@/lib/types";
import { fmtMoney, fmtNum, fmtDateTime, cn } from "@/lib/utils";

const PRIMARY_LIMIT = 8;

export function DashboardPage() {
  const market = useMarketSummary();
  const macro = useMacroSummary();
  const news = useNews(18);
  const alerts = useAlerts(true);
  const markRead = useMarkAllAlertsRead();
  const ingest = useIngest();
  const portfolio = usePortfolio();
  const analysis = useLatestAnalysis();
  const [showAll, setShowAll] = useState(false);

  const instruments = market.data?.instruments ?? [];
  const shown = showAll ? instruments : instruments.slice(0, PRIMARY_LIMIT);

  const movers = useMemo(() => {
    const withChange = instruments.filter((i) => i.change_pct != null);
    const sorted = [...withChange].sort(
      (a, b) => Math.abs(b.change_pct!) - Math.abs(a.change_pct!),
    );
    return sorted.slice(0, 4);
  }, [instruments]);

  const pnl = portfolio.data?.summary.total_pnl ?? null;
  const pnlPct =
    pnl != null && portfolio.data?.summary.total_cost_basis
      ? (pnl / portfolio.data.summary.total_cost_basis) * 100
      : null;

  return (
    <div>
      <PageHeader title="Panel">
        <Button onClick={() => ingest.mutate()} disabled={ingest.isPending}>
          <RefreshCw className={cn("h-4 w-4 transition-transform", ingest.isPending && "animate-spin-slow")} />
          {ingest.isPending ? "Veri çekiliyor…" : "Şimdi Veri Çek"}
        </Button>
      </PageHeader>
      <HeroNotice>
        <strong className="font-semibold">Yatırım tavsiyesi değildir.</strong> Aşağıdaki tüm
        içerikler bilgilendirme amaçlıdır.
      </HeroNotice>
      {ingest.isError && (
        <p className="mb-3 text-sm text-neg">{(ingest.error as Error).message}</p>
      )}
      {ingest.isSuccess && ingest.data && (
        <p className="mb-3 text-sm text-pos animate-fade-in">
          ✓ Güncellendi: {ingest.data.price_rows_written} fiyat satırı (
          {ingest.data.price_sources_ok}/{ingest.data.price_sources_total} kaynak),{" "}
          {ingest.data.macro_rows_written} makro,{" "}
          {ingest.data.news_sources_ok} haber kaynağı
          {ingest.data.alerts_created > 0 ? `, ${ingest.data.alerts_created} yeni uyarı` : ""}.
          {ingest.data.price_rows_written === 0 &&
            ingest.data.macro_rows_written === 0 &&
            " Yeni veri yok — piyasalar kapalı veya veri zaten güncel."}
        </p>
      )}

      {/* Üst özet: portföy + analiz */}
      <div className="stagger grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Portföy Değeri"
          icon={<Wallet className="h-4 w-4" />}
          value={
            <AnimatedNumber
              value={portfolio.data?.summary.total_market_value ?? null}
              format={(v) => fmtMoney(v, "TRY")}
            />
          }
          sub={
            portfolio.data
              ? `${portfolio.data.summary.positions_count} pozisyon · ${portfolio.data.summary.priced_count} fiyatlandı`
              : "—"
          }
        />
        <StatCard
          label="Toplam K/Z"
          icon={<LineChart className="h-4 w-4" />}
          value={
            pnl != null ? (
              <AnimatedNumber value={pnl} format={(v) => fmtMoney(v, "TRY")} />
            ) : (
              "—"
            )
          }
          accent={pnl == null ? undefined : pnl >= 0 ? "pos" : "neg"}
          sub={pnlPct != null ? <ChangeText value={pnlPct} withIcon /> : undefined}
        />
        <Link to="/analysis" className="contents">
          <Card interactive className="p-4">
            <div className="text-2xs font-semibold uppercase tracking-wider text-muted-foreground">
              Son Analiz
            </div>
            <div className="mt-1.5 text-sm font-medium">
              {analysis.data?.exists ? fmtDateTime(analysis.data.created_at) + " UTC" : "Henüz yok"}
            </div>
            {analysis.data?.exists && (
              <div className="mt-1 text-sm text-muted-foreground">
                {analysis.data.llm ? "🤖 AI sentezi dahil" : "deterministik"}
              </div>
            )}
          </Card>
        </Link>
        <Link to="/portfolio" className="contents">
          <Card interactive className="group flex flex-col justify-center p-4">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold">Portföyü Aç</span>
              <ArrowUpRight className="h-4 w-4 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
            </div>
            <p className="mt-1 text-sm text-muted-foreground">Aksiyon planı & dağılım grafikleri</p>
          </Card>
        </Link>
      </div>

      {/* Uyarılar */}
      {(alerts.data?.items.length ?? 0) > 0 && (
        <>
          <SectionTitle
            action={
              <Button size="sm" variant="ghost" onClick={() => markRead.mutate()}>
                Tümünü okundu işaretle
              </Button>
            }
          >
            🔔 Uyarılar
          </SectionTitle>
          <div className="stagger grid gap-2 sm:grid-cols-2">
            {alerts.data!.items.slice(0, 6).map((a) => (
              <Card
                key={a.id}
                className={cn(
                  "border-l-[3px] p-3.5",
                  a.severity >= 3 ? "border-l-neg" : a.severity === 2 ? "border-l-warn" : "border-l-border",
                )}
              >
                <div className="flex items-start gap-2">
                  <Badge variant={a.severity >= 3 ? "neg" : a.severity === 2 ? "warn" : "muted"}>
                    {a.severity >= 3 ? "kritik" : a.severity === 2 ? "önemli" : "bilgi"}
                  </Badge>
                  <span className="text-sm font-medium leading-snug">{a.title}</span>
                </div>
                {a.detail && (
                  <p className="mt-1.5 text-sm text-muted-foreground leading-relaxed">{a.detail}</p>
                )}
              </Card>
            ))}
          </div>
        </>
      )}

      {/* Bugün dikkat çekenler */}
      {movers.length > 0 && (
        <>
          <SectionTitle>Bugün Öne Çıkanlar</SectionTitle>
          <div className="stagger grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {movers.map((m) => {
              const up = (m.change_pct ?? 0) >= 0;
              return (
                <Card key={m.symbol} className="group p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold">{m.name}</div>
                      <div className="text-2xs uppercase tracking-wide text-muted-foreground">
                        {ASSET_CLASS_LABELS[m.asset_class] ?? m.asset_class}
                      </div>
                    </div>
                    <div
                      className={cn(
                        "grid h-7 w-7 shrink-0 place-items-center rounded-lg transition-transform group-hover:scale-110",
                        up ? "bg-pos/12 text-pos" : "bg-neg/12 text-neg",
                      )}
                    >
                      {up ? (
                        <ArrowUpRight className="h-4 w-4" />
                      ) : (
                        <ArrowDownRight className="h-4 w-4" />
                      )}
                    </div>
                  </div>
                  <div className="mt-2 flex items-end justify-between">
                    <div>
                      <div className="text-lg font-bold tabular-nums">
                        <AnimatedNumber value={m.last_close} format={(v) => fmtNum(v, 2)} />
                      </div>
                      <ChangeText value={m.change_pct} className="text-sm" />
                    </div>
                    <Sparkline data={m.sparkline} />
                  </div>
                </Card>
              );
            })}
          </div>
        </>
      )}

      {/* Piyasa özeti */}
      <SectionTitle
        action={
          instruments.length > PRIMARY_LIMIT ? (
            <Button variant="ghost" size="sm" onClick={() => setShowAll((v) => !v)}>
              {showAll ? "Daha az" : `Tümü (${instruments.length})`}
            </Button>
          ) : undefined
        }
      >
        Piyasa Özeti
      </SectionTitle>
      {market.isLoading ? (
        <SkeletonCards count={8} />
      ) : (
        <div className="overflow-hidden rounded-xl border border-border bg-card card-shadow animate-fade-in-up">
          {shown.map((m, i) => (
            <div
              key={m.symbol}
              className={cn(
                "group flex items-center gap-3 px-4 py-2.5 transition-colors hover:bg-muted/40",
                i > 0 && "border-t border-border",
              )}
              style={{ animation: "fade-in 0.3s ease-out both", animationDelay: `${i * 35}ms` }}
            >
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-medium">{m.name}</div>
                <div className="text-2xs uppercase tracking-wide text-muted-foreground">
                  {ASSET_CLASS_LABELS[m.asset_class] ?? m.asset_class} · {m.symbol}
                </div>
              </div>
              <Sparkline data={m.sparkline} className="hidden opacity-70 transition-opacity group-hover:opacity-100 sm:block" />
              <div className="w-24 text-right">
                <div className="text-sm font-semibold tabular-nums">{fmtNum(m.last_close, 2)}</div>
              </div>
              <div className="w-20 text-right">
                <ChangeText value={m.change_pct} className="text-sm justify-end" />
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Makro */}
      <SectionTitle>Makro Göstergeler</SectionTitle>
      {macro.isLoading ? (
        <SkeletonCards count={4} />
      ) : (
        <div className="stagger grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {macro.data?.series.map((s) => (
            <Card key={s.code} className="p-4">
              <div className="text-sm font-medium leading-snug">{s.name}</div>
              <div className="mt-1.5 text-xl font-bold tabular-nums">
                <AnimatedNumber value={s.last_value} format={(v) => fmtNum(v, 2)} />
              </div>
              <div className="mt-0.5 text-2xs text-muted-foreground">{fmtDateTime(s.as_of)}</div>
            </Card>
          ))}
        </div>
      )}

      {/* Haberler */}
      <SectionTitle>Son Haberler</SectionTitle>
      {news.isLoading ? (
        <SkeletonCards count={4} className="sm:grid-cols-1" />
      ) : (
        <div className="divide-y divide-border overflow-hidden rounded-xl border border-border bg-card card-shadow animate-fade-in-up">
          {news.data?.items.map((n, i) => (
            <a
              key={n.id}
              href={n.url}
              target="_blank"
              rel="noopener noreferrer"
              className="group flex items-start gap-3 px-4 py-3 transition-colors hover:bg-muted/40"
              style={{ animation: "fade-in 0.3s ease-out both", animationDelay: `${i * 30}ms` }}
            >
              <div className="min-w-0 flex-1">
                <div className="text-2xs uppercase tracking-wide text-muted-foreground">
                  {n.source} · {fmtDateTime(n.published_at ?? n.fetched_at)}
                </div>
                <div className="mt-0.5 text-sm font-medium leading-snug transition-colors group-hover:text-primary">
                  {n.title}
                </div>
              </div>
              <ExternalLink className="mt-1 h-3.5 w-3.5 shrink-0 text-muted-foreground opacity-0 transition-all group-hover:translate-x-0.5 group-hover:opacity-100" />
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
