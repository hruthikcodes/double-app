import type { ReactElement } from "react";
import { ResponsiveContainer } from "recharts";

/** Where a chart is drawn, as wide as there's room. A click or tap mustn't focus the chart: it would
 * jump to its first bar instead of showing the one under the finger. Tab and the arrow keys still
 * work. */
export function ChartFrame({ height, children }: { height: number; children: ReactElement }) {
  return (
    <div onMouseDown={(e) => e.preventDefault()}>
      <ResponsiveContainer width="100%" height={height}>
        {children}
      </ResponsiveContainer>
    </div>
  );
}
