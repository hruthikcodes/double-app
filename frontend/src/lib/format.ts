/** Formatting helpers. Money arrives from the API as integer paise; percentages as basis points. */

const INR_WHOLE = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
});
const INR_PAISE = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const NUMBER = new Intl.NumberFormat("en-IN");

export const IST = "Asia/Kolkata";

/** 60000 → "₹600"; 33333 → "₹333.33"; 10000000 → "₹1,00,000". */
export function formatINR(paise: number | null | undefined): string {
  if (paise == null) return "—";
  return paise % 100 === 0 ? INR_WHOLE.format(paise / 100) : INR_PAISE.format(paise / 100);
}

export function formatNumber(n: number | null | undefined): string {
  return n == null ? "—" : NUMBER.format(n);
}

/** 1000 → "10%"; 1250 → "12.5%". */
export function formatBps(bps: number | null | undefined): string {
  if (bps == null) return "—";
  const pct = bps / 100;
  return `${Number.isInteger(pct) ? pct : pct.toFixed(2).replace(/0+$/, "")}%`;
}

/** Rupees typed by a person ("600", "333.33") → integer paise, or null when invalid. */
export function rupeesToPaise(input: string): number | null {
  const s = input.replace(/[,₹\s]/g, "");
  if (!/^\d+(\.\d{1,2})?$/.test(s)) return null;
  const [whole, frac = ""] = s.split(".");
  return Number(whole) * 100 + Number(frac.padEnd(2, "0"));
}

export function paiseToRupeesInput(paise: number | null | undefined): string {
  if (paise == null) return "";
  return paise % 100 === 0 ? String(paise / 100) : (paise / 100).toFixed(2);
}

const DATE_TIME = new Intl.DateTimeFormat("en-IN", {
  timeZone: IST,
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "numeric",
  minute: "2-digit",
});
const DATE = new Intl.DateTimeFormat("en-IN", {
  timeZone: IST,
  day: "numeric",
  month: "short",
  year: "numeric",
});
const TIME = new Intl.DateTimeFormat("en-IN", { timeZone: IST, hour: "numeric", minute: "2-digit" });

/** All timestamps are stored in UTC and shown in India time. */
export function formatDateTime(iso: string | null | undefined): string {
  return iso ? DATE_TIME.format(new Date(iso)) : "—";
}
export function formatDate(iso: string | null | undefined): string {
  return iso ? DATE.format(new Date(iso)) : "—";
}
export function formatTime(iso: string | null | undefined): string {
  return iso ? TIME.format(new Date(iso)) : "—";
}

const ISO_DAY = new Intl.DateTimeFormat("en-CA", { timeZone: IST, year: "numeric", month: "2-digit", day: "2-digit" });

/** A timestamp → "YYYY-MM-DD" in India time, for <input type="date">. */
export function toISTDateInput(iso: string | Date): string {
  return ISO_DAY.format(typeof iso === "string" ? new Date(iso) : iso);
}

/** "2026-12-10" → start or end of that day in India time, as an ISO string with offset. */
export function istDayStart(day: string): string {
  return `${day}T00:00:00+05:30`;
}
export function istDayEnd(day: string): string {
  return `${day}T23:59:59+05:30`;
}

/** The current month in India time, as "YYYY-MM". */
export function currentPeriod(now: Date = new Date()): string {
  return toISTDateInput(now).slice(0, 7);
}

const MONTH = new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric", timeZone: "UTC" });

/** "2026-12" → "December 2026". */
export function formatPeriod(period: string | null | undefined): string {
  if (!period) return "—";
  const [y, m] = period.split("-").map(Number);
  return MONTH.format(new Date(Date.UTC(y, m - 1, 15)));
}

/** The last `count` months, newest first: ["2026-12", "2026-11", …]. */
export function recentPeriods(count = 12, from: string = currentPeriod()): string[] {
  const [y, m] = from.split("-").map(Number);
  return Array.from({ length: count }, (_, i) => {
    const d = new Date(Date.UTC(y, m - 1 - i, 1));
    return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
  });
}
