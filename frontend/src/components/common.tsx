import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { cn, fmtPct, changeClass, timeAgo, fmtDateTime } from "@/lib/utils";
import { useCountUp } from "@/lib/useCountUp";
import type { ActionLabel, IngestMeta } from "@/lib/types";
import { TrendingUp, TrendingDown, Minus, Clock } from "lucide-react";

export function HeroNotice({ children }: { children: React.ReactNode }) {
  return (
    <div className="mb-6 flex gap-3 rounded-xl border border-warn/25 bg-warn/[0.07] px-4 py-3 text-sm leading-relaxed animate-fade-in-down">
      <span className="text-base leading-none">⚠️</span>
      <div>{children}</div>
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3 animate-fade-in-down">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted-foreground max-w-2xl">{subtitle}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}

export function SectionTitle({
  children,
  className,
  action,
  freshness,
}: {
  children: React.ReactNode;
  className?: string;
  action?: React.ReactNode;
  freshness?: IngestMeta | null;
}) {
  return (
    <div className={cn("mt-9 mb-3 flex flex-wrap items-center justify-between gap-x-3 gap-y-1", className)}>
      <h2 className="text-lg font-semibold tracking-tight relative inline-flex items-center after:absolute after:-bottom-1 after:left-0 after:h-0.5 after:w-8 after:rounded-full after:bg-primary/60">
        {children}
      </h2>
      <div className="flex items-center gap-2">
        {freshness !== undefined && <Freshness meta={freshness} />}
        {action}
      </div>
    </div>
  );
}

/** "Güncellendi: 3 dk önce" rozeti — bir veri kategorisinin son çekilme zamanı. */
export function Freshness({
  meta,
  label = "Güncellendi",
}: {
  meta: IngestMeta | null | undefined;
  label?: string;
}) {
  if (!meta) {
    return <span className="text-2xs text-muted-foreground">henüz çekilmedi</span>;
  }
  const ago = timeAgo(meta.ran_at);
  const stale = Date.now() - new Date(meta.ran_at + "Z").getTime() > 30 * 60_000;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-2xs",
        stale ? "bg-warn/10 text-warn" : "bg-muted text-muted-foreground",
      )}
      title={`${fmtDateTime(meta.ran_at)} UTC${
        meta.sources_total ? ` · ${meta.sources_ok}/${meta.sources_total} kaynak` : ""
      }${meta.rows_written ? ` · ${meta.rows_written} satır` : ""}`}
    >
      <Clock className="h-3 w-3" />
      {label ? `${label}: ${ago}` : ago}
    </span>
  );
}

const ACTION_VARIANT: Record<ActionLabel, "pos" | "neg" | "muted"> = {
  AL: "pos",
  SAT: "neg",
  TUT: "muted",
};

export function ActionBadge({
  action,
  strong,
  outlookLabel,
  size = "md",
  animate = false,
}: {
  action: ActionLabel;
  strong?: boolean;
  outlookLabel?: string;
  size?: "sm" | "md" | "lg";
  animate?: boolean;
}) {
  return (
    <Badge
      variant={ACTION_VARIANT[action]}
      title={outlookLabel}
      className={cn(
        "font-bold tracking-wide tabular-nums transition-transform",
        strong && "ring-1 ring-current/40",
        animate && "animate-scale-in",
        strong && animate && action !== "TUT" && "animate-pulse-ring",
        size === "lg" && "text-sm px-3 py-1",
        size === "md" && "text-xs px-2.5 py-1",
        size === "sm" && "text-2xs px-2 py-0.5",
      )}
    >
      {action}
      {strong ? " ●" : ""}
    </Badge>
  );
}

export function ChangeText({
  value,
  className,
  digits = 2,
  withIcon = false,
}: {
  value: number | null | undefined;
  className?: string;
  digits?: number;
  withIcon?: boolean;
}) {
  const Icon = value == null || value === 0 ? Minus : value > 0 ? TrendingUp : TrendingDown;
  return (
    <span
      className={cn("inline-flex items-center gap-1 tabular-nums", changeClass(value), className)}
    >
      {withIcon && <Icon className="h-3.5 w-3.5 transition-transform group-hover:scale-110" />}
      {fmtPct(value, digits)}
    </span>
  );
}

/** Animasyonlu sayı — TL/adet/yüzde biçimlendirme opsiyonlu. */
export function AnimatedNumber({
  value,
  format,
  className,
  duration = 650,
}: {
  value: number | null | undefined;
  format?: (v: number) => string;
  className?: string;
  duration?: number;
}) {
  const animated = useCountUp(value, duration);
  if (value == null || Number.isNaN(value)) return <span className={className}>—</span>;
  const text = format
    ? format(animated)
    : animated.toLocaleString("tr-TR", { maximumFractionDigits: 2 });
  return <span className={cn("tabular-nums", className)}>{text}</span>;
}

/** İstatistik kutusu — büyük değer + başlık + opsiyonel alt satır/trend. */
export function StatCard({
  label,
  value,
  sub,
  accent,
  className,
  icon,
}: {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  accent?: "pos" | "neg" | "primary";
  className?: string;
  icon?: React.ReactNode;
}) {
  return (
    <Card
      className={cn(
        "group relative overflow-hidden p-4 transition-all duration-300 ease-out-expo hover:card-shadow-lg hover:-translate-y-0.5",
        className,
      )}
    >
      {accent && (
        <span
          className={cn(
            "absolute inset-x-0 top-0 h-0.5 origin-left animate-[bar-grow_0.6s_cubic-bezier(0.16,1,0.3,1)]",
            accent === "pos" && "bg-pos",
            accent === "neg" && "bg-neg",
            accent === "primary" && "bg-primary",
          )}
        />
      )}
      <div className="flex items-center justify-between">
        <div className="text-2xs font-semibold uppercase tracking-wider text-muted-foreground">
          {label}
        </div>
        {icon && <span className="text-muted-foreground/70">{icon}</span>}
      </div>
      <div
        className={cn(
          "mt-1.5 text-2xl font-bold tracking-tight tabular-nums",
          accent === "pos" && "text-pos",
          accent === "neg" && "text-neg",
          accent === "primary" && "text-primary",
        )}
      >
        {value}
      </div>
      {sub && <div className="mt-1 text-sm text-muted-foreground">{sub}</div>}
    </Card>
  );
}

export function LoadingBlock({ label = "Yükleniyor…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-4 text-sm text-muted-foreground animate-fade-in">
      <span className="inline-block h-3.5 w-3.5 rounded-full border-2 border-current border-t-transparent animate-spin" />
      {label}
    </div>
  );
}

export function SkeletonCards({ count = 4, className }: { count?: number; className?: string }) {
  return (
    <div className={cn("grid gap-3 sm:grid-cols-2 lg:grid-cols-4", className)}>
      {Array.from({ length: count }).map((_, i) => (
        <div
          key={i}
          className="skeleton h-24"
          style={{ animationDelay: `${i * 90}ms`, opacity: 0, animation: "fade-in 0.3s ease-out forwards" }}
        />
      ))}
    </div>
  );
}

export function ErrorBlock({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div className="rounded-xl border border-neg/30 bg-neg/[0.06] px-4 py-3 text-sm text-neg animate-scale-in">
      {msg}
    </div>
  );
}

export function EmptyBlock({ children }: { children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-border bg-muted/30 py-10 text-center text-sm text-muted-foreground animate-fade-in">
      {children}
    </div>
  );
}

/** Küçük satır-içi sparkline — SVG, kütüphane yok. Çizgi giriş animasyonlu. */
export function Sparkline({
  data,
  className,
  width = 88,
  height = 30,
  animate = true,
}: {
  data: number[];
  className?: string;
  width?: number;
  height?: number;
  animate?: boolean;
}) {
  const gid = React.useId();
  const pathRef = React.useRef<SVGPolylineElement>(null);

  React.useEffect(() => {
    if (!animate || !pathRef.current) return;
    const el = pathRef.current;
    const len = el.getTotalLength?.() ?? 0;
    if (!len) return;
    el.style.strokeDasharray = String(len);
    el.style.strokeDashoffset = String(len);
    el.getBoundingClientRect(); // reflow
    el.style.transition = "stroke-dashoffset 0.7s cubic-bezier(0.16,1,0.3,1)";
    el.style.strokeDashoffset = "0";
  }, [data, animate]);

  if (!data || data.length < 2) return null;
  const min = Math.min(...data);
  const max = Math.max(...data);
  const span = max - min || 1;
  const pad = 2;
  const pts = data.map((v, i) => {
    const x = pad + (i / (data.length - 1)) * (width - pad * 2);
    const y = pad + (height - pad * 2) - ((v - min) / span) * (height - pad * 2);
    return [x, y] as const;
  });
  const line = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const area = `${pts[0][0].toFixed(1)},${height} ${line} ${pts[pts.length - 1][0].toFixed(1)},${height}`;
  const up = data[data.length - 1] >= data[0];
  const stroke = up ? "hsl(var(--pos))" : "hsl(var(--neg))";
  return (
    <svg width={width} height={height} className={cn("overflow-visible", className)} aria-hidden>
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity={0.22} />
          <stop offset="100%" stopColor={stroke} stopOpacity={0} />
        </linearGradient>
      </defs>
      <polygon points={area} fill={`url(#${gid})`} className="animate-fade-in" />
      <polyline
        ref={pathRef}
        points={line}
        fill="none"
        stroke={stroke}
        strokeWidth={1.5}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
