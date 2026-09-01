import { useState } from "react";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend, Sector } from "recharts";
import { fmtMoney } from "@/lib/utils";
import { useChartTheme } from "@/lib/chart-theme";

export interface Slice {
  name: string;
  value: number;
}

function ActiveShape(props: any) {
  const { cx, cy, innerRadius, outerRadius, startAngle, endAngle, fill } = props;
  return (
    <g>
      <Sector
        cx={cx}
        cy={cy}
        innerRadius={innerRadius}
        outerRadius={outerRadius + 6}
        startAngle={startAngle}
        endAngle={endAngle}
        fill={fill}
        style={{ filter: `drop-shadow(0 4px 12px ${fill}66)` }}
      />
    </g>
  );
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
  const [active, setActive] = useState<number | undefined>(undefined);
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
          activeIndex={active}
          activeShape={ActiveShape}
          onMouseEnter={(_, i) => setActive(i)}
          onMouseLeave={() => setActive(undefined)}
          animationDuration={700}
          animationEasing="ease-out"
        >
          {data.map((d, i) => (
            <Cell
              key={i}
              fill={
                d.name === "Portföyün geri kalanı"
                  ? "hsl(var(--muted-foreground) / 0.18)"
                  : t.categorical[(i + colorOffset) % t.categorical.length]
              }
              style={{ transition: "opacity 0.2s", opacity: active === undefined || active === i ? 1 : 0.45 }}
            />
          ))}
        </Pie>
        <Tooltip
          animationDuration={150}
          contentStyle={{
            background: t.tooltipBg,
            border: `1px solid ${t.tooltipBorder}`,
            borderRadius: 10,
            fontSize: 12,
            boxShadow: "0 12px 32px -8px rgba(0,0,0,0.35)",
            padding: "8px 12px",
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
            wrapperStyle={{ fontSize: 11, paddingTop: 10 }}
          />
        )}
      </PieChart>
    </ResponsiveContainer>
  );
}
