import { formatINR, formatNumber, formatPeriod } from "@/lib/format";
import type { Figure, Insights } from "@/lib/types";

export const showFigure = (f: Pick<Figure, "unit">, value: number) => (f.unit === "money" ? formatINR(value) : formatNumber(value));

/** "Up from 8": next to the number itself, against as many days before. */
export function comparedWithBefore(f: Pick<Figure, "unit" | "now" | "before">): string {
  if (f.now === f.before) return f.now === 0 ? "None before either" : "Same as before";
  return `${f.now > f.before ? "Up" : "Down"} from ${showFigure(f, f.before)}`;
}

const DAY = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
const WEEKDAY = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
/** The server's dates are days in India ("2026-12-10"): show them as they are. */
const asDay = (iso: string) => new Date(`${iso}T00:00:00Z`);

export const shortDay = (iso: string) => DAY.format(asDay(iso));

export function bucketName(start: string, bucket: Insights["bucket"]): string {
  if (bucket === "month") return formatPeriod(start.slice(0, 7));
  return bucket === "week" ? `Week of ${shortDay(start)}` : WEEKDAY.format(asDay(start));
}
