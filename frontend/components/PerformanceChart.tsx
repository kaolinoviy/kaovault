"use client";

import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { format } from "date-fns";
import { Snapshot } from "@/lib/api";
import { lamportsToSol } from "@/lib/solana";

interface Props {
  snapshots: Snapshot[];
}

export default function PerformanceChart({ snapshots }: Props) {
  if (!snapshots.length) {
    return (
      <div className="h-[200px] flex items-center justify-center text-muted-foreground text-sm">
        No performance data yet
      </div>
    );
  }

  const data = [...snapshots]
    .reverse()
    .map((s) => ({
      time: format(new Date(s.recorded_at), "HH:mm"),
      value: parseFloat(lamportsToSol(s.value_lamports).toFixed(4)),
      deposited: parseFloat(lamportsToSol(s.deposited_lamports).toFixed(4)),
    }));

  const isProfit =
    data.length > 1 && data[data.length - 1].value >= data[0].value;

  return (
    <ResponsiveContainer width="100%" height={200}>
      <AreaChart data={data} margin={{ top: 5, right: 5, left: 0, bottom: 5 }}>
        <defs>
          <linearGradient id="valueGrad" x1="0" y1="0" x2="0" y2="1">
            <stop
              offset="5%"
              stopColor={isProfit ? "#14f195" : "#ef4444"}
              stopOpacity={0.3}
            />
            <stop
              offset="95%"
              stopColor={isProfit ? "#14f195" : "#ef4444"}
              stopOpacity={0}
            />
          </linearGradient>
        </defs>
        <CartesianGrid
          strokeDasharray="3 3"
          stroke="hsl(216,34%,17%)"
          vertical={false}
        />
        <XAxis
          dataKey="time"
          tick={{ fill: "hsl(215.4,16.3%,56.9%)", fontSize: 11 }}
          axisLine={false}
          tickLine={false}
        />
        <YAxis
          tick={{ fill: "hsl(215.4,16.3%,56.9%)", fontSize: 11 }}
          axisLine={false}
          tickLine={false}
          domain={["auto", "auto"]}
          tickFormatter={(v) => v.toFixed(3)}
        />
        <Tooltip
          contentStyle={{
            background: "hsl(224,71%,6%)",
            border: "1px solid hsl(216,34%,17%)",
            borderRadius: "8px",
            fontSize: "13px",
          }}
          formatter={(value) => [`${value} SOL`]}
        />
        <Area
          type="monotone"
          dataKey="value"
          stroke={isProfit ? "#14f195" : "#ef4444"}
          strokeWidth={2}
          fill="url(#valueGrad)"
          dot={false}
          activeDot={{ r: 4 }}
          name="Vault Value"
        />
        <Area
          type="monotone"
          dataKey="deposited"
          stroke="hsl(215.4,16.3%,56.9%)"
          strokeWidth={1}
          strokeDasharray="4 4"
          fill="transparent"
          dot={false}
          name="Deposited"
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
