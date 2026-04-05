"use client";

import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend } from "recharts";
import { ALLOCATION_COLORS } from "@/lib/constants";
import { bpsToPercent } from "@/lib/solana";

interface Props {
  staking: number;
  lending: number;
  trading: number;
  safeMode?: boolean;
}

const RADIAN = Math.PI / 180;

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function renderCustomLabel(props: any) {
  const { cx, cy, midAngle, innerRadius, outerRadius, percent } = props;
  if (!cx || !cy || !midAngle || !innerRadius || !outerRadius || !percent || Number(percent) < 0.05) return null;
  const radius = Number(innerRadius) + (Number(outerRadius) - Number(innerRadius)) * 0.5;
  const x = Number(cx) + radius * Math.cos(-Number(midAngle) * RADIAN);
  const y = Number(cy) + radius * Math.sin(-Number(midAngle) * RADIAN);
  return (
    <text x={x} y={y} fill="white" textAnchor="middle" dominantBaseline="central" fontSize={12} fontWeight={600}>
      {(Number(percent) * 100).toFixed(0)}%
    </text>
  );
}

export default function AllocationPie({ staking, lending, trading, safeMode }: Props) {
  const data = [
    { name: "Staking", value: staking, color: ALLOCATION_COLORS.staking },
    { name: "Lending", value: lending, color: ALLOCATION_COLORS.lending },
    { name: "Trading", value: trading, color: ALLOCATION_COLORS.trading },
  ].filter((d) => d.value > 0);

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const tooltipFormatter = (value: any, name: any): [string, string] => [
    bpsToPercent(Number(value)),
    String(name),
  ];

  return (
    <div className="relative">
      {safeMode && (
        <div className="absolute inset-0 flex items-center justify-center z-10">
          <span className="text-xs font-bold text-yellow-400 bg-yellow-400/10 border border-yellow-400/30 px-3 py-1 rounded-full">
            SAFE MODE
          </span>
        </div>
      )}
      <ResponsiveContainer width="100%" height={220}>
        <PieChart>
          <Pie
            data={data}
            cx="50%"
            cy="50%"
            innerRadius={55}
            outerRadius={85}
            paddingAngle={3}
            dataKey="value"
            labelLine={false}
            label={renderCustomLabel}
          >
            {data.map((entry, idx) => (
              <Cell
                key={idx}
                fill={entry.color}
                opacity={safeMode && entry.name !== "Staking" ? 0.3 : 1}
              />
            ))}
          </Pie>
          <Tooltip
            formatter={tooltipFormatter}
            contentStyle={{
              background: "hsl(224,71%,6%)",
              border: "1px solid hsl(216,34%,17%)",
              borderRadius: "8px",
              fontSize: "13px",
            }}
          />
          <Legend
            iconType="circle"
            iconSize={8}
            formatter={(value) => (
              <span className="text-xs text-muted-foreground">{value}</span>
            )}
          />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}
