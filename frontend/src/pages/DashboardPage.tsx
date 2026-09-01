import { useState } from "react";
import { Link } from "react-router-dom";
import {
  PageHeader,
  HeroNotice,
  SectionTitle,
  LoadingBlock,
  Sparkline,
  ChangeText,
} from "@/components/common";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { fmtMoney, fmtNum, fmtDateTime } from "@/lib/utils";

const PRIMARY_LIMIT = 8;

export function DashboardPage() {
  const market = useMarketSummary();
  const macro = useMacroSummary();
  const news = useNews(20);
  const alerts = useAlerts(true);
  const markRead = useMarkAllAlertsRead();
  const ingest = useIngest();
  const portfolio = usePortfolio();
  const analysis = useLatestAnalysis();
  const [showAll, setShowAll] = useState(false);

  const instruments = market.data?.instruments ?? [];
  const shown = showAll ? instruments : instruments.slice(0, PRIMARY_LIMIT);

  return (
    <div>
      <PageHeader title="Panel">
        <Button onClick={() => ingest.mutate()} disabled={ingest.isPending}>
          🔄 {ingest.isPending ? "Veri çekiliyor…" : "Şimdi Veri Çek"}
        </Button>
      </PageHeader>
      <HeroNotice>
        <strong>Yatırım tavsiyesi değildir.</strong> Aşağıdaki tüm içerikler bilgilendirme amaçlıdır.
      </HeroNotice>
      {ingest.isError && <p className="text-sm text-neg mb-3">{(ingest.error as Error).message}</p>}

      {(alerts.data?.items.length ?? 0) > 0 && (
        <div className="mb-6">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-lg font-semibold">🔔 Uyarılar</h2>
            <Button size="sm" variant="ghost" onClick={() => markRead.mutate()}>
              Tümünü okundu işaretle
            </Button>
          </div>
          <div className="space-y-2">
            {alerts.data!.items.map((a) => (
              <Card key={a.id} className="p-3">
                <div className="flex items-center gap-2">
                  <Badge variant={a.severity >= 3 ? "neg" : a.severity === 2 ? "warn" : "muted"}>
                    {a.severity >= 3 ? "kritik" : a.severity === 2 ? "önemli" : "bilgi"}
                  </Badge>
                  <span className="font-medium text-sm">{a.title}</span>
                </div>
                {a.detail && <p className="text-sm text-muted-foreground mt-1">{a.detail}</p>}
              </Card>
            ))}
          </div>
        </div>
      )}

      <SectionTitle>Genel Bakış</SectionTitle>
      <div className="grid gap-4 sm:grid-cols-2">
        <Link to="/portfolio">
          <Card className="hover:border-primary/50 transition-colors h-full">
            <CardHeader className="pb-2">
              <CardTitle>Portföy</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              {portfolio.data ? (
                <>
                  <div>
                    Güncel değer:{" "}
                    <span className="text-foreground font-medium">
                      {fmtMoney(portfolio.data.summary.total_market_value, "TRY")}
                    </span>
                  </div>
                  <div>{portfolio.data.summary.positions_count} pozisyon</div>
                </>
              ) : (
                "Yükleniyor…"
              )}
            </CardContent>
          </Card>
        </Link>
        <Link to="/analysis">
          <Card className="hover:border-primary/50 transition-colors h-full">
            <CardHeader className="pb-2">
              <CardTitle>Son Analiz</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              {analysis.data?.exists
                ? `${fmtDateTime(analysis.data.created_at)} UTC${analysis.data.llm ? " · 🤖 AI dahil" : ""}`
                : "Henüz analiz üretilmedi"}
            </CardContent>
          </Card>
        </Link>
      </div>

      <SectionTitle>Piyasa Özeti</SectionTitle>
      {market.isLoading ? (
        <LoadingBlock />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {shown.map((m) => (
              <Card key={m.symbol} className="p-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="font-medium text-sm truncate">{m.name}</div>
                    <div className="text-xs text-muted-foreground">
                      {ASSET_CLASS_LABELS[m.asset_class] ?? m.asset_class}
                    </div>
                  </div>
                  <Sparkline data={m.sparkline} />
                </div>
                <div className="mt-2 flex items-baseline gap-2">
                  <span className="text-lg font-semibold">{fmtNum(m.last_close, 4)}</span>
                  <ChangeText value={m.change_pct} />
                </div>
              </Card>
            ))}
          </div>
          {instruments.length > PRIMARY_LIMIT && (
            <Button variant="ghost" size="sm" className="mt-3" onClick={() => setShowAll((v) => !v)}>
              {showAll ? "Daha az göster" : `Tüm enstrümanları göster (${instruments.length})`}
            </Button>
          )}
        </>
      )}

      <SectionTitle>Makro Göstergeler</SectionTitle>
      {macro.isLoading ? (
        <LoadingBlock />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {macro.data?.series.map((s) => (
            <Card key={s.code} className="p-3">
              <div className="text-sm font-medium">{s.name}</div>
              <div className="text-lg font-semibold mt-1">{fmtNum(s.last_value, 2)}</div>
              <div className="text-xs text-muted-foreground">{fmtDateTime(s.as_of)}</div>
            </Card>
          ))}
        </div>
      )}

      <SectionTitle>Son Haberler</SectionTitle>
      {news.isLoading ? (
        <LoadingBlock />
      ) : (
        <div className="space-y-2">
          {news.data?.items.map((n) => (
            <a
              key={n.id}
              href={n.url}
              target="_blank"
              rel="noopener noreferrer"
              className="block rounded-lg border border-border p-3 hover:bg-muted/30 transition-colors"
            >
              <div className="text-xs text-muted-foreground">
                {n.source} · {fmtDateTime(n.published_at ?? n.fetched_at)}
              </div>
              <div className="text-sm font-medium mt-0.5">{n.title}</div>
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
