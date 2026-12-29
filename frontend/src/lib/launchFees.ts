/**
 * Launch Campaign money, mirroring backend/app/services/launch_fees.py exactly (integer paise and
 * basis points), so the planner and the public calculator never disagree with the server.
 *
 * NextBanyan's fee is a share of everything the brand pays: creators + fee. With 20%, ₹40,000 of page
 * fees carries a ₹10,000 fee and a ₹50,000 cap.
 */

const BPS = 10_000;

/** creator × bps / (10000 − bps), rounded half up. */
export function feeFor(creatorPaise: number, feeBps: number): number {
  if (creatorPaise <= 0 || feeBps <= 0) return 0;
  const den = BPS - feeBps;
  return Math.floor((2 * creatorPaise * feeBps + den) / (2 * den));
}

export type PlanLineInput = { pages: number; base_paise: number; bonus_paise: number };

export type PlanTotals = {
  pages: number;
  base_paise: number;
  bonus_paise: number;
  creator_paise: number;
  fee_paise: number;
  total_paise: number;
};

export function planTotals(lines: PlanLineInput[], feeBps: number): PlanTotals {
  let pages = 0;
  let base = 0;
  let bonus = 0;
  for (const line of lines) {
    const n = Math.max(0, Math.floor(line.pages || 0));
    pages += n;
    base += n * (line.base_paise || 0);
    bonus += n * (line.bonus_paise || 0);
  }
  const fee = feeFor(base + bonus, feeBps);
  return { pages, base_paise: base, bonus_paise: bonus, creator_paise: base + bonus, fee_paise: fee, total_paise: base + bonus + fee };
}

/** Suggested bonus: about a seventh of the base, to the nearest ₹50 (₹3,500 → ₹500). */
export function bonusForBase(basePaise: number): number {
  const step = 5_000;
  return Math.floor((basePaise + (7 * step) / 2) / (7 * step)) * step;
}

/** "100 valid ticket-link clicks in 24 hours after posting" (same wording as the API). */
export function bonusCondition(
  metric: "none" | "link_clicks" | "conversions",
  threshold: number | null | undefined,
  windowHours: number,
  resultLabel?: string | null,
): string | null {
  if (metric === "none" || !threshold) return null;
  const window = windowHours > 24 && windowHours % 24 === 0 ? `${windowHours / 24} days` : `${windowHours} hours`;
  let label = (resultLabel || (metric === "link_clicks" ? "valid link clicks" : "confirmed results")).trim();
  if (threshold === 1 && label.endsWith("s")) label = label.slice(0, -1);
  return `${threshold.toLocaleString("en-IN")} ${label} in ${window} after posting`;
}
