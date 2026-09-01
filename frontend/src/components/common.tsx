import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { cn, fmtPct, changeClass } from "@/lib/utils";
import type { ActionLabel } from "@/lib/types";

export function HeroNotice({ children }: { children: React.ReactNode }) {
  return (
    <div className="mb-5 rounded-lg border border-warn/30 bg-warn/10 px-4 py-3 text-sm">
      ⚠️ {children}
    </div>
  );
}

export function PageHeader({
  title,
  children,
}: {
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-2xl font-semibold">{title}</h1>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}

export function SectionTitle({ children, className }: { children: React.ReactNode; className?: string }) {
  return <h2 className={cn("mt-8 mb-3 text-lg font-semibold", className)}>{children}</h2>;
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
        "font-bold tracking-wide",
        strong && "ring-1",
        size === "lg" && "text-base px-3 py-1",
        size === "md" && "text-sm px-2.5 py-1",
        size === "sm" && "text-xs px-2 py-0.5",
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
}: {
  value: number | null | undefined;
  className?: string;
  digits?: number;
}) {
  return <span className={cn(changeClass(value), className)}>{fmtPct(value, digits)}</span>;
}

export function LoadingBlock({ label = "Yükleniyor…" }: { label?: string }) {
  return <p className="text-sm text-muted-foreground py-4">{label}</p>;
}

export function ErrorBlock({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : String(error);
  return <p className="text-sm text-neg py-4">Hata: {msg}</p>;
}

export function EmptyBlock({ children }: { children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-border py-8 text-center text-sm text-muted-foreground">
      {children}
    </div>
  );
}

/** Küçük satır-içi sparkline — SVG, kütüphane yok. */
export function Sparkline({ data, className }: { data: number[]; className?: string }) {
  if (!data || data.length < 2) return null;
  const w = 84;
  const h = 28;
  const min = Math.min(...data);
  const max = Math.max(...data);
  const span = max - min || 1;
  const pts = data
    .map((v, i) => {
      const x = (i / (data.length - 1)) * w;
      const y = h - ((v - min) / span) * h;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const up = data[data.length - 1] >= data[0];
  return (
    <svg width={w} height={h} className={className} aria-hidden>
      <polyline
        points={pts}
        fill="none"
        stroke={up ? "hsl(var(--pos))" : "hsl(var(--neg))"}
        strokeWidth={1.5}
      />
    </svg>
  );
}
