"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AXIS_LINE,
  AXIS_TICK,
  GRID_PROPS,
  TOOLTIP_LABEL_STYLE,
  TOOLTIP_STYLE,
  formatTickDate,
  formatTooltipDate,
} from "@/lib/chart-theme";

export interface PaperLine {
  key: string;
  name: string;
  color: string;
  /** For plans and earlier views, so they do not read as history. */
  dashed?: boolean;
  /** Mark each value, for series with only a few. */
  points?: boolean;
}

interface PaperLineChartProps {
  data: object[];
  lines: PaperLine[];
  format: (value: number) => string;
  height?: number;
  zeroLine?: boolean;
  /** Equal steps for equal percentage moves, with a tick at each power of ten. */
  log?: boolean;
  /** Shaded date ranges, drawn between the nearest points in the data. */
  bands?: { start: string; end: string }[];
}

function powersOfTen(data: object[], lines: PaperLine[]): number[] {
  const values = data.flatMap((point) => lines.map((line) => Number((point as Record<string, unknown>)[line.key])));
  const known = values.filter((value) => value > 0);
  const ticks = [];
  for (let tick = 10 ** Math.ceil(Math.log10(Math.min(...known))); tick <= Math.max(...known); tick *= 10) {
    ticks.push(tick);
  }
  return ticks;
}

/** Plain line chart in the shared ink-on-paper style, with an inline legend. */
export function PaperLineChart({ data, lines, format, height = 260, zeroLine, log, bands = [] }: PaperLineChartProps) {
  const dates = (data as { date: string }[]).map((point) => point.date);
  const shaded = bands.flatMap(({ start, end }) => {
    const first = dates.find((date) => date >= start);
    const last = dates.findLast((date) => date <= end);
    return first && last && first < last ? [{ first, last }] : [];
  });
  const ticks = log ? powersOfTen(data, lines) : undefined;
  return (
    <div>
      {lines.length > 1 && (
        <div className="mb-2 flex flex-wrap gap-x-5 gap-y-1 font-mono text-[0.6875rem] text-muted-foreground">
          {lines.map((line) => (
            <span key={line.key} className="flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="inline-block h-0 w-4 border-t-2"
                style={{ borderColor: line.color, borderStyle: line.dashed ? "dashed" : "solid" }}
              />
              {line.name}
            </span>
          ))}
        </div>
      )}
      <div style={{ height }} className="w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 24, bottom: 0, left: 0 }}>
            <CartesianGrid {...GRID_PROPS} />
            <XAxis
              dataKey="date"
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={AXIS_LINE}
              tickFormatter={formatTickDate}
              minTickGap={48}
            />
            <YAxis
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={false}
              width={58}
              scale={log ? "log" : "auto"}
              domain={log ? ["dataMin", "dataMax"] : ["auto", "auto"]}
              ticks={ticks}
              tickFormatter={format}
            />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              labelStyle={TOOLTIP_LABEL_STYLE}
              labelFormatter={(label) => formatTooltipDate(String(label))}
              formatter={(value, name) => [format(Number(value)), String(name)]}
            />
            {shaded.map(({ first, last }) => (
              <ReferenceArea key={first} x1={first} x2={last} fill="var(--muted-foreground)" fillOpacity={0.12} />
            ))}
            {zeroLine && <ReferenceLine y={0} stroke="var(--muted-foreground)" strokeOpacity={0.5} />}
            {lines.map((line) => (
              <Line
                key={line.key}
                type="linear"
                dataKey={line.key}
                name={line.name}
                stroke={line.color}
                strokeWidth={1.5}
                strokeDasharray={line.dashed ? "5 4" : undefined}
                dot={line.points ? { r: 2.5, fill: line.color, strokeWidth: 0, strokeDasharray: "0" } : false}
                isAnimationActive={false}
                connectNulls
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
