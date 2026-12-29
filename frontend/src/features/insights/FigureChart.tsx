/**
 * One small chart per figure, each with its own scale: they count different things, so they never
 * share an axis. One colour, no legend (the card says what it is), a tooltip per bar, and the
 * exact numbers in the table below the charts.
 */
import { Bar, BarChart, Tooltip, XAxis, type TooltipProps } from "recharts";

import { ChartFrame } from "@/components/ChartFrame";
import type { Figure, Insights } from "@/lib/types";

import { bucketName, showFigure } from "./text";

// Mirrors the theme tokens in styles/index.css (SVG attributes need concrete colours).
const SERIES = "#1f7a4f"; // --color-chart
const SERIES_ACTIVE = "#2b8a5e";
const GRID = "#e4e0d5"; // --color-line
const HOVER_WASH = "#ddefe0"; // --color-mint

export function FigureChart({ figure, buckets, bucket }: { figure: Figure } & Pick<Insights, "buckets" | "bucket">) {
  const data = buckets.map((start, i) => ({ start, value: figure.series[i] }));
  const tooltip = ({ active, payload }: TooltipProps<number, string>) => {
    if (!active || !payload?.length) return null;
    const bar = payload[0].payload as (typeof data)[number];
    return (
      <div className="rounded-xl border border-line bg-paper px-3 py-2 text-sm shadow-lg">
        <p className="font-bold text-ink">{showFigure(figure, bar.value)}</p>
        <p className="text-muted">{bucketName(bar.start, bucket)}</p>
      </div>
    );
  };
  return (
    <ChartFrame height={72}>
      <BarChart
        data={data}
        margin={{ top: 4, right: 0, bottom: 0, left: 0 }}
        barCategoryGap="20%"
        accessibilityLayer
        title={`${figure.label} per ${bucket}`}
      >
        <XAxis dataKey="start" tick={false} tickLine={false} axisLine={{ stroke: GRID }} height={2} />
        <Tooltip content={tooltip} cursor={{ fill: HOVER_WASH, opacity: 0.6 }} allowEscapeViewBox={{ y: true }} wrapperStyle={{ zIndex: 10 }} />
        <Bar
          dataKey="value"
          name={figure.label}
          fill={SERIES}
          activeBar={{ fill: SERIES_ACTIVE }}
          radius={[4, 4, 0, 0]}
          maxBarSize={24}
          isAnimationActive={false}
        />
      </BarChart>
    </ChartFrame>
  );
}
