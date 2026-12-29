/**
 * Launch Campaign money, mirroring backend/app/services/launch_fees.py exactly (integer paise and
 * basis points), so the planner and the public calculator never disagree with the server.
 *
 * NextBanyan's fee is a share of everything the brand pays: creators + fee. With 20%, ₹40,000 of page
 * fees carries a ₹10,000 fee and a ₹50,000 cap.
 */
import { formatNumber } from "@/lib/format";

const BPS = 10_000;

/** creator × bps / (10000 − bps), rounded half up. */
export function feeFor(creatorPaise: number, feeBps: number): number {
  if (creatorPaise <= 0 || feeBps <= 0) return 0;
  const den = BPS - feeBps;
  return Math.floor((2 * creatorPaise * feeBps + den) / (2 * den));
}

/** On a design line `pages` counts designs. */
export type PlanLineInput = { pages: number; base_paise: number; bonus_paise: number; is_design?: boolean };

export type PlanTotals = {
  pages: number;
  designs: number;
  design_paise: number;
  base_paise: number;
  bonus_paise: number;
  creator_paise: number;
  fee_paise: number;
  total_paise: number;
};

/** "8 pages and 1 design"; whichever is zero is left out. */
export function planSize({ pages, designs }: Pick<PlanTotals, "pages" | "designs">): string {
  const counts: [number, string][] = [
    [pages, "page"],
    [designs, "design"],
  ];
  return counts
    .filter(([n]) => n > 0)
    .map(([n, what]) => `${formatNumber(n)} ${what}${n === 1 ? "" : "s"}`)
    .join(" and ");
}

export function planTotals(lines: PlanLineInput[], feeBps: number): PlanTotals {
  let pages = 0;
  let designs = 0;
  let design = 0;
  let base = 0;
  let bonus = 0;
  for (const line of lines) {
    const n = Math.max(0, Math.floor(line.pages || 0));
    if (line.is_design) {
      designs += n;
      design += n * (line.base_paise || 0);
      continue;
    }
    pages += n;
    base += n * (line.base_paise || 0);
    bonus += n * (line.bonus_paise || 0);
  }
  const creators = base + bonus + design;
  const fee = feeFor(creators, feeBps);
  return {
    pages,
    designs,
    design_paise: design,
    base_paise: base,
    bonus_paise: bonus,
    creator_paise: creators,
    fee_paise: fee,
    total_paise: creators + fee,
  };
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
