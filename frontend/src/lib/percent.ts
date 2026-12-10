/** "18.5" → 1850 bps; returns null for anything that isn't 0–100 with ≤ 2 decimals. */
export function percentToBps(input: string): number | null {
  const s = input.trim().replace("%", "");
  if (s === "") return 0;
  if (!/^\d{1,3}(\.\d{1,2})?$/.test(s)) return null;
  const [whole, frac = ""] = s.split(".");
  const bps = Number(whole) * 100 + Number(frac.padEnd(2, "0"));
  return bps <= 10000 ? bps : null;
}

/** 1850 → "18.5" (for inputs). */
export function bpsToPercentInput(bps: number | null | undefined): string {
  if (bps == null) return "";
  const pct = bps / 100;
  return Number.isInteger(pct) ? String(pct) : pct.toFixed(2).replace(/0$/, "");
}
