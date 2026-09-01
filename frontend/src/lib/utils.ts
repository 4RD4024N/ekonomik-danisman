import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Türkçe binlik ayraçlı para formatı. */
export function fmtMoney(v: number | null | undefined, currency = ""): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return (
    v.toLocaleString("tr-TR", { maximumFractionDigits: 2 }) + (currency ? " " + currency : "")
  );
}

/** Küsüratlı miktar — gereksiz sıfır basmadan, en fazla 6 ondalık. */
export function fmtQty(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString("tr-TR", { maximumFractionDigits: 6 });
}

export function fmtNum(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString("tr-TR", { maximumFractionDigits: digits });
}

export function fmtPct(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(digits)}%`;
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return iso.replace("T", " ").slice(0, 16);
}

/** Backend zaman damgaları UTC (naive ISO). Yerel saate çevirip Date döner. */
export function parseUtc(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  // "2026-09-01T17:02:00" -> UTC olarak yorumla
  const s = iso.endsWith("Z") || /[+-]\d{2}:\d{2}$/.test(iso) ? iso : iso + "Z";
  const d = new Date(s);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** "az önce" / "12 dk önce" / "3 sa önce" / "dün" / "5 gün önce". */
export function timeAgo(iso: string | null | undefined): string {
  const d = parseUtc(iso);
  if (!d) return "";
  const diffMs = Date.now() - d.getTime();
  const mins = Math.round(diffMs / 60000);
  if (mins < 1) return "az önce";
  if (mins < 60) return `${mins} dk önce`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} sa önce`;
  const days = Math.round(hours / 24);
  if (days === 1) return "dün";
  if (days < 30) return `${days} gün önce`;
  return d.toLocaleDateString("tr-TR", { day: "numeric", month: "short" });
}

/** Tarih grubu etiketi: "Bugün" / "Dün" / "1 Eylül Pazartesi". */
export function dayLabel(iso: string | null | undefined): string {
  const d = parseUtc(iso);
  if (!d) return "Tarihsiz";
  const now = new Date();
  const startOfDay = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diffDays = Math.round((startOfDay(now) - startOfDay(d)) / 86400000);
  if (diffDays === 0) return "Bugün";
  if (diffDays === 1) return "Dün";
  return d.toLocaleDateString("tr-TR", { day: "numeric", month: "long", weekday: "long" });
}

/** Saat:dakika (yerel). */
export function fmtTime(iso: string | null | undefined): string {
  const d = parseUtc(iso);
  if (!d) return "";
  return d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
}

export function changeClass(v: number | null | undefined): string {
  if (v === null || v === undefined || v === 0) return "text-muted-foreground";
  return v > 0 ? "text-pos" : "text-neg";
}
