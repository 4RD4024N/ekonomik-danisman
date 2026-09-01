import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip, Legend } from "recharts";
import { fmtMoney } from "@/lib/utils";

const COLORS = [
  "#4f8cff",
  "#4caf50",
  "#f0c674",
  "#e07a5f",
  "#9b5de5",
  "#00bbf9",
  "#ff8fab",
  "#43aa8b",
  "#c77dff",
  "#f9c74f",
];

export interface Slice {
  name: string;
  value: number;
}

export function DonutChart({
  data,
  height = 240,
  showLegend = true,
  centerColorFrom = 0,
}: {
  data: Slice[];
  height?: number;
  showLegend?: boolean;
  centerColorFrom?: number;
}) {
  const total = data.reduce((a, d) => a + d.value, 0);
  return (
    <ResponsiveContainer width="100%" height={height}>
      <PieChart>
        <Pie
          data={data}
          dataKey="value"
          nameKey="name"
          innerRadius="55%"
          outerRadius="80%"
          paddingAngle={1}
          stroke="none"
        >
          {data.map((_, i) => (
            <Cell
              key={i}
              fill={
                data[i].name === "Portföyün geri kalanı"
                  ? "rgba(255,255,255,0.12)"
                  : COLORS[(i + centerColorFrom) % COLORS.length]
              }
            />
          ))}
        </Pie>
        <Tooltip
          contentStyle={{
            background: "hsl(222 16% 11%)",
            border: "1px solid hsl(222 12% 22%)",
            borderRadius: 8,
            fontSize: 12,
          }}
          formatter={(value: number) => {
            const pct = total ? ((value / total) * 100).toFixed(1) : "0";
            return [`${fmtMoney(value, "TRY")} (${pct}%)`, ""];
          }}
        />
        {showLegend && (
          <Legend
            verticalAlign="bottom"
            wrapperStyle={{ fontSize: 11, color: "hsl(210 17% 90%)" }}
          />
        )}
      </PieChart>
    </ResponsiveContainer>
  );
}
