import type { Audience } from "@/lib/types";

function Bars({ title, rows }: { title: string; rows: { label: string; bps: number }[] }) {
  return (
    <div>
      <h4 className="mb-2 text-sm font-bold">{title}</h4>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">Not provided.</p>
      ) : (
        <ul className="flex flex-col gap-1.5">
          {rows.map((r) => (
            <li key={r.label} className="text-sm">
              <div className="flex justify-between gap-2">
                <span>{r.label}</span>
                <span className="font-semibold tabular-nums">{r.bps / 100}%</span>
              </div>
              <div className="mt-0.5 h-1.5 rounded-full bg-line" aria-hidden="true">
                <div className="h-full rounded-full bg-forest" style={{ width: `${r.bps / 100}%` }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function AudienceSummary({ audience }: { audience: Audience }) {
  return (
    <div className="grid gap-5 sm:grid-cols-3">
      <Bars title="Cities" rows={audience.cities.map((c) => ({ label: c.city_name, bps: c.share_bps }))} />
      <Bars title="Areas" rows={audience.localities.map((l) => ({ label: l.locality_name, bps: l.share_bps }))} />
      <Bars title="Ages" rows={audience.ages.map((a) => ({ label: a.bracket, bps: a.share_bps }))} />
    </div>
  );
}
