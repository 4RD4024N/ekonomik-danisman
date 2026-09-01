import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { cn, fmtPct, changeClass } from "@/lib/utils";
import type { ActionLabel } from "@/lib/types";
import { TrendingUp, TrendingDown, Minus } from "lucide-react";

export function HeroNotice({ children }: { children: React.ReactNode }) {
  return (
    <div className="mb-6 flex gap-3 rounded-xl border border-warn/25 bg-warn/[0.07] px-4 py-3 text-sm leading-relaxed">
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
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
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
}: {
  children: React.ReactNode;
  className?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className={cn("mt-9 mb-3 flex items-center justify-between gap-3", className)}>
      <h2 className="text-lg font-semibold tracking-tight">{children}</h2>
      {action}
    </div>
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
}: {
  action: ActionLabel;
  strong?: boolean;
  outlookLabel?: string;
  size?: "sm" | "md" | "lg";
}) {
  return (
    <Badge
      variant={ACTION_VARIANT[action]}
      title={outlookLabel}
      className={cn(
        "font-bold tracking-wide tabular-nums",
        strong && "ring-1 ring-current/40",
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
  const Icon =
    value == null || value === 0 ? Minus : value > 0 ? TrendingUp : TrendingDown;
  return (
    <span className={cn("inline-flex items-center gap-1 tabular-nums", changeClass(value), className)}>
      {withIcon && <Icon className="h-3.5 w-3.5" />}
      {fmtPct(value, digits)}
    </span>
  );
}

/** İstatistik kutusu — büyük değer + başlık + opsiyonel alt satır/trend. */
export function StatCard({
  label,
  value,
  sub,
  accent,
  className,
}: {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  accent?: "pos" | "neg" | "primary";
  className?: string;
}) {
  return (
    <Card className={cn("p-4", className)}>
      <div className="text-2xs font-semibold uppercase tracking-wider text-muted-foreground">
        {label}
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
  return <p className="py-4 text-sm text-muted-foreground animate-fade-in">{label}</p>;
}

export function SkeletonCards({ count = 4, className }: { count?: number; className?: string }) {
  return (
    <div className={cn("grid gap-3 sm:grid-cols-2 lg:grid-cols-4", className)}>
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="skeleton h-24" />
      ))}
    </div>
  );
}

export function ErrorBlock({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div className="rounded-xl border border-neg/30 bg-neg/[0.06] px-4 py-3 text-sm text-neg">
      {msg}
    </div>
  );
}

export function EmptyBlock({ children }: { children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-border bg-muted/30 py-10 text-center text-sm text-muted-foreground">
      {children}
    </div>
  );
}

/** Küçük satır-içi sparkline — SVG, kütüphane yok. */
export function Sparkline({
  data,
  className,
  width = 88,
  height = 30,
}: {
  data: number[];
  className?: string;
  width?: number;
  height?: number;
}) {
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
  const gid = React.useId();
  return (
    <svg width={width} height={height} className={cn("overflow-visible", className)} aria-hidden>
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={stroke} stopOpacity={0.22} />
          <stop offset="100%" stopColor={stroke} stopOpacity={0} />
        </linearGradient>
      </defs>
      <polygon points={area} fill={`url(#${gid})`} />
      <polyline points={line} fill="none" stroke={stroke} strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
