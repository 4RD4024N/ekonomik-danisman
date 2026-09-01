/** Recharts, CSS değişkenlerini doğrudan tüketemez — canlı hesaplanmış HSL
 *  değerlerini okuyup döner. Tema değişince yeniden çağrılmalı (useChartTheme). */
import { useEffect, useState } from "react";
import { useTheme } from "./theme";

function readVar(name: string): string {
  if (typeof window === "undefined") return "#888";
  const raw = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return raw ? `hsl(${raw})` : "#888";
}

export interface ChartTheme {
  grid: string;
  axis: string;
  tooltipBg: string;
  tooltipBorder: string;
  pos: string;
  neg: string;
  primary: string;
  categorical: string[];
}

export function useChartTheme(): ChartTheme {
  const { theme } = useTheme();
  const [t, setT] = useState<ChartTheme>(compute);

  useEffect(() => {
    // Sınıf değişiminden sonraki frame'de CSS değişkenleri güncel olur
    const id = requestAnimationFrame(() => setT(compute()));
    return () => cancelAnimationFrame(id);
  }, [theme]);

  return t;
}

function compute(): ChartTheme {
  return {
    grid: readVar("--border"),
    axis: readVar("--muted-foreground"),
    tooltipBg: readVar("--popover"),
    tooltipBorder: readVar("--border"),
    pos: readVar("--pos"),
    neg: readVar("--neg"),
    primary: readVar("--primary"),
    categorical: [
      readVar("--primary"),
      "hsl(142 55% 45%)",
      "hsl(38 92% 55%)",
      "hsl(14 80% 60%)",
      "hsl(270 60% 60%)",
      "hsl(190 80% 50%)",
      "hsl(340 70% 62%)",
      "hsl(160 50% 45%)",
      "hsl(280 55% 65%)",
      "hsl(48 90% 55%)",
    ],
  };
}
