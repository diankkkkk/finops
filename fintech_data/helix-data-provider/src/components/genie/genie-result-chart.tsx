"use client";

/**
 * Renders a recharts visualization for a Genie result, given a chart spec
 * inferred by `infer-chart.ts`. Bars + lines + scatter — narrow on purpose
 * (LLM fallback will pick when shape is ambiguous; we don't try to be a
 * general-purpose chart picker here).
 *
 * Sized to fit cleanly inside the chat panel's `max-h-64` result viewport.
 */

import {
  BarChart,
  Bar,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { topNForBar, type ChartSpec, type GenieColumnSpec } from "@/components/genie/infer-chart";

interface GenieResultChartProps {
  spec: ChartSpec;
  columns: GenieColumnSpec[];
  records: Record<string, unknown>[];
}

// Helix brand-aligned palette. The chat panel is brand-blue elsewhere; the
// first series uses brand-topbar so charts feel native to Helix, with
// supporting colors for multi-series cases (future-proofing).
const BRAND_PRIMARY = "var(--brand-topbar)";
const BRAND_SECONDARY = "#94a3b8"; // slate-400

export function GenieResultChart({ spec, columns, records }: GenieResultChartProps) {
  if (spec.kind === "bar") {
    const data = topNForBar(records, spec.valueCol, 25);
    return (
      <div className="px-2 pt-3 pb-1" style={{ width: "100%", height: Math.max(160, data.length * 22 + 40) }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 4, right: 16, bottom: 4, left: 8 }}
          >
            <CartesianGrid stroke="#f1f5f9" strokeDasharray="2 2" horizontal={false} />
            <XAxis
              type="number"
              tick={{ fontSize: 11, fill: "#475569" }}
              axisLine={{ stroke: "#cbd5e1" }}
              tickLine={false}
            />
            <YAxis
              type="category"
              dataKey={spec.categoryCol}
              width={140}
              tick={{ fontSize: 11, fill: "#475569" }}
              axisLine={{ stroke: "#cbd5e1" }}
              tickLine={false}
              interval={0}
            />
            <Tooltip
              contentStyle={tooltipStyle}
              labelStyle={{ fontWeight: 600, color: "#1e293b" }}
              cursor={{ fill: "rgba(148, 163, 184, 0.08)" }}
            />
            <Bar dataKey={spec.valueCol} fill={BRAND_PRIMARY} radius={[0, 3, 3, 0]} />
          </BarChart>
        </ResponsiveContainer>
        {spec.truncated ? (
          <div className="px-2 pt-1 text-[10.5px] text-slate-400 italic">
            Top 25 by {spec.valueCol} · {records.length} total
          </div>
        ) : null}
      </div>
    );
  }

  if (spec.kind === "line") {
    return (
      <div className="px-2 pt-3 pb-1" style={{ width: "100%", height: 200 }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={records} margin={{ top: 4, right: 16, bottom: 4, left: 8 }}>
            <CartesianGrid stroke="#f1f5f9" strokeDasharray="2 2" />
            <XAxis
              dataKey={spec.timeCol}
              tick={{ fontSize: 11, fill: "#475569" }}
              axisLine={{ stroke: "#cbd5e1" }}
              tickLine={false}
              minTickGap={24}
            />
            <YAxis
              tick={{ fontSize: 11, fill: "#475569" }}
              axisLine={{ stroke: "#cbd5e1" }}
              tickLine={false}
              width={56}
            />
            <Tooltip contentStyle={tooltipStyle} labelStyle={{ fontWeight: 600, color: "#1e293b" }} />
            <Line
              type="monotone"
              dataKey={spec.valueCol}
              stroke={BRAND_PRIMARY}
              strokeWidth={1.5}
              dot={false}
              activeDot={{ r: 3 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    );
  }

  if (spec.kind === "scatter") {
    return (
      <div className="px-2 pt-3 pb-1" style={{ width: "100%", height: 220 }}>
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 4, right: 16, bottom: 12, left: 8 }}>
            <CartesianGrid stroke="#f1f5f9" strokeDasharray="2 2" />
            <XAxis
              type="number"
              dataKey={spec.xCol}
              name={spec.xCol}
              tick={{ fontSize: 11, fill: "#475569" }}
              axisLine={{ stroke: "#cbd5e1" }}
              tickLine={false}
              label={{ value: spec.xCol, position: "insideBottom", offset: -8, fontSize: 10, fill: "#64748b" }}
            />
            <YAxis
              type="number"
              dataKey={spec.yCol}
              name={spec.yCol}
              tick={{ fontSize: 11, fill: "#475569" }}
              axisLine={{ stroke: "#cbd5e1" }}
              tickLine={false}
              width={56}
              label={{ value: spec.yCol, angle: -90, position: "insideLeft", fontSize: 10, fill: "#64748b" }}
            />
            <Tooltip contentStyle={tooltipStyle} cursor={{ strokeDasharray: "3 3" }} />
            <Scatter data={records} fill={BRAND_PRIMARY} />
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    );
  }

  // Exhaustive — TypeScript will catch any new ChartSpec variant.
  return null;
}

const tooltipStyle = {
  backgroundColor: "white",
  border: "1px solid #e2e8f0",
  borderRadius: "6px",
  fontSize: "11px",
  padding: "6px 8px",
};
