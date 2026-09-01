import { Link } from "react-router-dom";
import { ChevronRight, Lightbulb } from "lucide-react";
import { Card } from "@/components/ui/card";
import { ActionBadge, LoadingBlock, ErrorBlock, SectionTitle } from "@/components/common";
import { usePortfolioAdvice } from "@/lib/queries";
import { fmtMoney, fmtQty, fmtPct, cn } from "@/lib/utils";
import type { BuyCandidate, HoldingAdvice } from "@/lib/types";

function AdviceCard({ x, candidate }: { x: HoldingAdvice | BuyCandidate; candidate?: boolean }) {
  const accent =
    x.action_label === "AL"
      ? "border-l-pos"
      : x.action_label === "SAT"
        ? "border-l-neg"
        : "border-l-muted-foreground/40";

  const meta = candidate
    ? "last_price" in x && x.last_price != null
      ? `Son fiyat ${fmtMoney(x.last_price, "TRY")}`
      : ""
    : `${fmtQty((x as HoldingAdvice).quantity)} adet · ort. ${fmtMoney((x as HoldingAdvice).avg_cost, "TRY")}` +
      ((x as HoldingAdvice).pnl_pct != null
        ? ` · ${fmtPct((x as HoldingAdvice).pnl_pct)}`
        : "");

  return (
    <Card interactive className={cn("border-l-[3px] p-4", accent)}>
      <div className="mb-2 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate font-semibold">
            {x.symbol ? (
              <Link
                to={`/stocks/${x.symbol}`}
                className="inline-flex items-center gap-0.5 hover:text-primary hover:underline"
              >
                {x.label}
                <ChevronRight className="h-3.5 w-3.5" />
              </Link>
            ) : (
              x.label
            )}
          </div>
          <div className="text-2xs italic text-muted-foreground">{x.outlook_label}</div>
        </div>
        <ActionBadge action={x.action_label} strong={x.action_strength === "guclu"} size="sm" />
      </div>

      <p className="my-2 text-sm leading-relaxed">{x.headline}</p>
      {meta && <div className="mb-2 text-2xs text-muted-foreground tabular-nums">{meta}</div>}

      {x.reasons.length > 0 && (
        <ul className="space-y-1 text-2xs text-muted-foreground">
          {x.reasons.map((r, i) => (
            <li key={i} className="flex gap-1.5">
              <span className="text-pos">✓</span>
              {r}
            </li>
          ))}
        </ul>
      )}
      {x.counter_points.length > 0 && (
        <ul className="mt-1 space-y-1 text-2xs text-muted-foreground">
          {x.counter_points.map((r, i) => (
            <li key={i} className="flex gap-1.5">
              <span className="text-neg">!</span>
              {r}
            </li>
          ))}
        </ul>
      )}
      {"related_news" in x && x.related_news.length > 0 && (
        <div className="mt-2 text-2xs text-muted-foreground">
          📰{" "}
          {x.related_news.map((n, i) => (
            <span key={i}>
              {i > 0 && " · "}
              <a
                href={n.url}
                target="_blank"
                rel="noopener noreferrer"
                className="underline underline-offset-2 hover:text-primary"
              >
                {n.title}
              </a>
            </span>
          ))}
        </div>
      )}
      {"note" in x && x.note && (
        <div className="mt-2 text-2xs italic text-muted-foreground">{x.note}</div>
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
  const holdings = data.holdings ?? [];
  const candidates = data.buy_candidates ?? [];
  const buyRated = candidates.filter((c) => c.action_label === "AL");
  const other = candidates.filter((c) => c.action_label !== "AL");

  return (
    <div>
      {data.summary && (
        <div className="mb-5 flex gap-3 rounded-xl border border-primary/25 bg-primary/[0.06] px-4 py-3.5">
          <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
          <p className="text-sm leading-relaxed">{data.summary}</p>
        </div>
      )}

      <h3 className="mb-2.5 text-base font-semibold">Portföydeki Hisseler</h3>
      {holdings.length ? (
        <div className="stagger grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {holdings.map((h) => (
            <AdviceCard key={h.position_id} x={h} />
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">Portföyde değerlendirilecek pozisyon yok.</p>
      )}

      <h3 className="mb-2.5 mt-7 text-base font-semibold">
        Alım Adayları{" "}
        <span className="text-sm font-normal text-muted-foreground">
          — izleme listenizden, portföyde olmayanlar
        </span>
      </h3>
      {buyRated.length ? (
        <div className="stagger grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {buyRated.map((c) => (
            <AdviceCard key={c.instrument_id} x={c} candidate />
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">Şu an AL değerlendirmesi alan bir aday yok.</p>
      )}

      {other.length > 0 && (
        <details className="mt-4 group">
          <summary className="flex cursor-pointer list-none items-center gap-1.5 py-2 text-sm text-muted-foreground hover:text-foreground">
            <ChevronRight className="h-4 w-4 transition-transform group-open:rotate-90" />
            Diğer izlenen hisseler ({other.length}) — TUT/SAT eğilimli
          </summary>
          <div className="stagger mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {other.map((c) => (
              <AdviceCard key={c.instrument_id} x={c} candidate />
            ))}
          </div>
        </details>
      )}

      <p className="mt-5 border-t border-border pt-3 text-2xs leading-relaxed text-muted-foreground">
        {data.generated_note}
      </p>
    </div>
  );
}
