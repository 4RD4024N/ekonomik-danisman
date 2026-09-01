import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";

export function PriceChart({ data }: { data: { date: string; close: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={data} margin={{ top: 5, right: 5, bottom: 5, left: 0 }}>
        <defs>
          <linearGradient id="price" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="hsl(217 91% 66%)" stopOpacity={0.35} />
            <stop offset="100%" stopColor="hsl(217 91% 66%)" stopOpacity={0} />
          </linearGradient>
        </defs>
        <XAxis
          dataKey="date"
          tick={{ fontSize: 11, fill: "hsl(215 12% 60%)" }}
          minTickGap={40}
          tickLine={false}
        />
        <YAxis
          tick={{ fontSize: 11, fill: "hsl(215 12% 60%)" }}
          width={55}
          domain={["auto", "auto"]}
          tickLine={false}
        />
        <Tooltip
          contentStyle={{
            background: "hsl(222 16% 11%)",
            border: "1px solid hsl(222 12% 22%)",
            borderRadius: 8,
            fontSize: 12,
          }}
        />
        <Area
          type="monotone"
          dataKey="close"
          stroke="hsl(217 91% 66%)"
          strokeWidth={1.5}
          fill="url(#price)"
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
