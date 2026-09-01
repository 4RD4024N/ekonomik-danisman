import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend } from "recharts";
import { fmtMoney } from "@/lib/utils";
import { useChartTheme } from "@/lib/chart-theme";

export interface Slice {
  name: string;
  value: number;
}

export function DonutChart({
  data,
  height = 240,
  showLegend = true,
  colorOffset = 0,
}: {
  data: Slice[];
  height?: number;
  showLegend?: boolean;
  colorOffset?: number;
}) {
  const t = useChartTheme();
  const total = data.reduce((a, d) => a + d.value, 0);

  return (
    <ResponsiveContainer width="100%" height={height}>
      <PieChart>
        <Pie
          data={data}
          dataKey="value"
          nameKey="name"
          innerRadius="58%"
          outerRadius="82%"
          paddingAngle={data.length > 1 ? 2 : 0}
          stroke="none"
          animationDuration={500}
        >
          {data.map((d, i) => (
            <Cell
              key={i}
              fill={
                d.name === "Portföyün geri kalanı"
                  ? "hsl(var(--muted-foreground) / 0.18)"
                  : t.categorical[(i + colorOffset) % t.categorical.length]
              }
            />
          ))}
        </Pie>
        <Tooltip
          contentStyle={{
            background: t.tooltipBg,
            border: `1px solid ${t.tooltipBorder}`,
            borderRadius: 10,
            fontSize: 12,
            boxShadow: "0 8px 24px -8px rgba(0,0,0,0.3)",
          }}
          formatter={(value: number, name: string) => {
            const pct = total ? ((value / total) * 100).toFixed(1) : "0";
            return [`${fmtMoney(value, "TRY")} · ${pct}%`, name];
          }}
        />
        {showLegend && (
          <Legend
            verticalAlign="bottom"
            iconType="circle"
            iconSize={8}
            wrapperStyle={{ fontSize: 11, paddingTop: 8 }}
          />
        )}
      </PieChart>
    </ResponsiveContainer>
  );
}
