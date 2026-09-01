import { Link } from "react-router-dom";
import { Card } from "@/components/ui/card";
import { ActionBadge, LoadingBlock, ErrorBlock, SectionTitle } from "@/components/common";
import { usePortfolioAdvice } from "@/lib/queries";
import { fmtMoney, fmtQty, fmtPct, cn } from "@/lib/utils";
import type { BuyCandidate, HoldingAdvice } from "@/lib/types";

const ICON: Record<string, string> = { AL: "🟢", TUT: "🟡", SAT: "🔴" };

function AdviceCard({ x, candidate }: { x: HoldingAdvice | BuyCandidate; candidate?: boolean }) {
  const borderCls =
    x.action_label === "AL"
      ? "border-l-pos"
      : x.action_label === "SAT"
        ? "border-l-neg"
        : "border-l-muted-foreground/40";

  const priceLine = candidate
    ? "last_price" in x && x.last_price != null
      ? `Son fiyat: ${fmtMoney(x.last_price, "TRY")}`
      : ""
    : `${fmtQty((x as HoldingAdvice).quantity)} adet · ort. ${fmtMoney((x as HoldingAdvice).avg_cost, "TRY")}` +
      ((x as HoldingAdvice).pnl_pct != null ? ` · ${fmtPct((x as HoldingAdvice).pnl_pct)}` : "");

  return (
    <Card className={cn("border-l-[3px] p-3", borderCls)}>
      <div className="flex items-start gap-2 mb-2">
        <ActionBadge action={x.action_label} strong={x.action_strength === "guclu"} size="sm" />
        <div className="flex flex-col gap-0.5 min-w-0">
          <div className="font-semibold truncate">
            {x.symbol ? (
              <Link to={`/stocks/${x.symbol}`} className="hover:underline">
                {x.label}
              </Link>
            ) : (
              x.label
            )}
          </div>
          <div className="text-xs text-muted-foreground italic">{x.outlook_label}</div>
        </div>
      </div>

      <p className="text-sm leading-relaxed my-2">
        {ICON[x.action_label]} {x.headline}
      </p>
      {priceLine && <div className="text-xs text-muted-foreground mb-2">{priceLine}</div>}

      {x.reasons.length > 0 && (
        <ul className="text-xs text-muted-foreground space-y-0.5 pl-1">
          {x.reasons.map((r, i) => (
            <li key={i}>✅ {r}</li>
          ))}
        </ul>
      )}
      {x.counter_points.length > 0 && (
        <ul className="text-xs text-muted-foreground space-y-0.5 pl-1 mt-1">
          {x.counter_points.map((r, i) => (
            <li key={i}>⚠️ {r}</li>
          ))}
        </ul>
      )}
      {"related_news" in x && x.related_news.length > 0 && (
        <div className="text-xs text-muted-foreground mt-2">
          📰{" "}
          {x.related_news.map((n, i) => (
            <span key={i}>
              {i > 0 && " · "}
              <a href={n.url} target="_blank" rel="noopener noreferrer" className="underline">
                {n.title}
              </a>
            </span>
          ))}
        </div>
      )}
      {"note" in x && x.note && (
        <div className="text-xs text-muted-foreground italic mt-2">{x.note}</div>
      )}
    </Card>
  );
}

export function ActionPlan() {
  const advice = usePortfolioAdvice();

  return (
    <div>
      <SectionTitle>📋 Aksiyon Planı — Hangi Hisse İçin Ne Yapmalı?</SectionTitle>

      {advice.isLoading ? (
        <LoadingBlock />
      ) : advice.isError ? (
        <ErrorBlock error={advice.error} />
      ) : advice.data ? (
        <AdviceBody data={advice.data} />
      ) : null}
    </div>
  );
}

function AdviceBody({ data }: { data: NonNullable<ReturnType<typeof usePortfolioAdvice>["data"]> }) {
  const buyRated = data.buy_candidates.filter((c) => c.action_label === "AL");
  const other = data.buy_candidates.filter((c) => c.action_label !== "AL");

  return (
    <div>
      {data.summary && (
        <div className="rounded-lg border border-border bg-accent/40 px-4 py-3 text-sm leading-relaxed mb-4">
          💡 {data.summary}
        </div>
      )}

      <h3 className="text-base font-semibold mt-4 mb-2">Portföydeki Hisseler</h3>
      {data.holdings.length ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {data.holdings.map((h) => (
            <AdviceCard key={h.position_id} x={h} />
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">Portföyde değerlendirilecek pozisyon yok.</p>
      )}

      <h3 className="text-base font-semibold mt-6 mb-2">
        Alım Adayları{" "}
        <span className="text-sm font-normal text-muted-foreground">
          (izleme listenizden, portföyde olmayanlar)
        </span>
      </h3>
      {buyRated.length ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {buyRated.map((c) => (
            <AdviceCard key={c.instrument_id} x={c} candidate />
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">Şu an AL değerlendirmesi alan bir aday yok.</p>
      )}

      {other.length > 0 && (
        <details className="mt-3">
          <summary className="cursor-pointer text-sm text-muted-foreground py-2">
            Diğer izlenen hisseler ({other.length}) — TUT/SAT eğilimli
          </summary>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 mt-2">
            {other.map((c) => (
              <AdviceCard key={c.instrument_id} x={c} candidate />
            ))}
          </div>
        </details>
      )}

      <p className="text-xs text-muted-foreground mt-4 pt-2 border-t border-border">
        {data.generated_note}
      </p>
    </div>
  );
}
