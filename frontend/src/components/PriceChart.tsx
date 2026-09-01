import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts";
import { useChartTheme } from "@/lib/chart-theme";
import { fmtNum } from "@/lib/utils";

export function PriceChart({
  data,
  height = 280,
}: {
  data: { date: string; close: number }[];
  height?: number;
}) {
  const t = useChartTheme();
  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
        <defs>
          <linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={t.primary} stopOpacity={0.28} />
            <stop offset="100%" stopColor={t.primary} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={t.grid} strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="date"
          tick={{ fontSize: 11, fill: t.axis }}
          tickFormatter={(v: string) => v.slice(5)}
          minTickGap={40}
          tickLine={false}
          axisLine={{ stroke: t.grid }}
        />
        <YAxis
          tick={{ fontSize: 11, fill: t.axis }}
          width={56}
          domain={["auto", "auto"]}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v: number) => fmtNum(v, 0)}
        />
        <Tooltip
          animationDuration={150}
          cursor={{ stroke: t.primary, strokeWidth: 1, strokeDasharray: "4 4" }}
          contentStyle={{
            background: t.tooltipBg,
            border: `1px solid ${t.tooltipBorder}`,
            borderRadius: 10,
            fontSize: 12,
            boxShadow: "0 12px 32px -8px rgba(0,0,0,0.35)",
            padding: "8px 12px",
          }}
          formatter={(v: number) => [fmtNum(v, 4), "Kapanış"]}
        />
        <Area
          type="monotone"
          dataKey="close"
          stroke={t.primary}
          strokeWidth={2}
          fill="url(#priceFill)"
          animationDuration={900}
          animationEasing="ease-out"
          activeDot={{ r: 4, strokeWidth: 2, stroke: t.tooltipBg }}
          dot={false}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
