import clsx from "clsx";
import { useId, useMemo, useState } from "react";

import { Button, inputClasses } from "@/components/ui";
import { useCities, useLocalities } from "@/features/geo/api";
import { bpsToPercentInput, percentToBps } from "@/lib/percent";
import { AGE_BRACKETS, type AgeBracket, type Audience } from "@/lib/types";

import type { AudienceInput } from "./api";

type Row = { key: string; id: string; pct: string };
let rowSeq = 0;
const newRow = (id = "", pct = ""): Row => ({ key: `r${++rowSeq}`, id, pct });

function groupTotal(pcts: string[]): { bps: number; invalid: boolean } {
  let bps = 0;
  let invalid = false;
  for (const p of pcts) {
    const v = percentToBps(p);
    if (v == null) invalid = true;
    else bps += v;
  }
  return { bps, invalid };
}

function TotalBar({ bps, invalid }: { bps: number; invalid: boolean }) {
  const over = bps > 10000;
  return (
    <div className="mt-2" aria-live="polite">
      <div className="h-2 overflow-hidden rounded-full bg-line" aria-hidden="true">
        <div
          className={clsx("h-full rounded-full transition-all", over ? "bg-coral" : "bg-forest")}
          style={{ width: `${Math.min(100, bps / 100)}%` }}
        />
      </div>
      <p className={clsx("mt-1 text-sm font-semibold", over || invalid ? "text-danger" : "text-muted")}>
        Total {bps / 100}%{" "}
        {over ? "— must add up to 100% or less" : invalid ? "— check the numbers (0–100, up to 2 decimals)" : "of 100%"}
      </p>
    </div>
  );
}

function PercentInput({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) {
  const invalid = percentToBps(value) == null;
  return (
    <div className="relative w-28 shrink-0">
      <input
        className={clsx(inputClasses, "pr-8 text-right")}
        inputMode="decimal"
        aria-label={label}
        aria-invalid={invalid || undefined}
        value={value}
        placeholder="0"
        onChange={(e) => onChange(e.target.value)}
      />
      <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-muted">%</span>
    </div>
  );
}

function ShareRows({
  title,
  description,
  rows,
  setRows,
  options,
  addLabel,
  emptyLabel,
}: {
  title: string;
  description: string;
  rows: Row[];
  setRows: (rows: Row[]) => void;
  options: { id: string; label: string; group?: string }[];
  addLabel: string;
  emptyLabel: string;
}) {
  const headingId = useId();
  const total = groupTotal(rows.map((r) => r.pct));
  const groups = useMemo(() => {
    const map = new Map<string, { id: string; label: string }[]>();
    for (const o of options) map.set(o.group ?? "", [...(map.get(o.group ?? "") ?? []), o]);
    return [...map.entries()];
  }, [options]);
  const used = new Set(rows.map((r) => r.id));
  return (
    <section aria-labelledby={headingId} className="rounded-2xl border border-line p-4">
      <h3 id={headingId} className="font-bold">
        {title}
      </h3>
      <p className="mb-3 text-sm text-muted">{description}</p>
      <ul className="flex flex-col gap-2">
        {rows.length === 0 && <li className="text-sm text-muted">{emptyLabel}</li>}
        {rows.map((row, i) => {
          const label = options.find((o) => o.id === row.id)?.label ?? `row ${i + 1}`;
          return (
            <li key={row.key} className="flex items-center gap-2">
              <select
                className={clsx(inputClasses, "min-w-0 flex-1")}
                aria-label={`${title}: choose`}
                value={row.id}
                onChange={(e) => setRows(rows.map((r) => (r.key === row.key ? { ...r, id: e.target.value } : r)))}
              >
                <option value="">Choose…</option>
                {groups.map(([group, opts]) => {
                  const items = opts.map((o) => (
                    <option key={o.id} value={o.id} disabled={used.has(o.id) && o.id !== row.id}>
                      {o.label}
                    </option>
                  ));
                  return group ? (
                    <optgroup key={group} label={group}>
                      {items}
                    </optgroup>
                  ) : (
                    items
                  );
                })}
              </select>
              <PercentInput
                label={`Share for ${label}`}
                value={row.pct}
                onChange={(pct) => setRows(rows.map((r) => (r.key === row.key ? { ...r, pct } : r)))}
              />
              <Button
                variant="ghost"
                size="sm"
                aria-label={`Remove ${label}`}
                onClick={() => setRows(rows.filter((r) => r.key !== row.key))}
              >
                ✕
              </Button>
            </li>
          );
        })}
      </ul>
      <Button variant="secondary" size="sm" className="mt-3" onClick={() => setRows([...rows, newRow()])}>
        {addLabel}
      </Button>
      <TotalBar bps={total.bps} invalid={total.invalid} />
    </section>
  );
}

export function AudienceEditor({
  initial,
  submitLabel,
  loading,
  onSubmit,
}: {
  initial?: Audience | null;
  submitLabel: string;
  loading?: boolean;
  onSubmit: (value: AudienceInput) => void;
}) {
  const cities = useCities();
  const localities = useLocalities(null);
  const [cityRows, setCityRows] = useState<Row[]>(() =>
    initial?.cities.length
      ? initial.cities.map((c) => newRow(c.city_id, bpsToPercentInput(c.share_bps)))
      : [newRow()],
  );
  const [locRows, setLocRows] = useState<Row[]>(() =>
    initial?.localities.length
      ? initial.localities.map((l) => newRow(l.locality_id, bpsToPercentInput(l.share_bps)))
      : [newRow(), newRow()],
  );
  const [ages, setAges] = useState<Record<AgeBracket, string>>(() => {
    const base = Object.fromEntries(AGE_BRACKETS.map((b) => [b, ""])) as Record<AgeBracket, string>;
    for (const a of initial?.ages ?? []) base[a.bracket] = bpsToPercentInput(a.share_bps);
    return base;
  });

  const cityTotal = groupTotal(cityRows.map((r) => r.pct));
  const locTotal = groupTotal(locRows.map((r) => r.pct));
  const ageTotal = groupTotal(Object.values(ages));
  const incomplete = [...cityRows, ...locRows].some((r) => (r.id === "") !== (percentToBps(r.pct) === 0));
  const valid =
    !incomplete &&
    [cityTotal, locTotal, ageTotal].every((t) => !t.invalid && t.bps <= 10000) &&
    cityTotal.bps + locTotal.bps + ageTotal.bps > 0;

  function submit() {
    const pick = (rows: Row[]) => rows.filter((r) => r.id && (percentToBps(r.pct) ?? 0) > 0);
    onSubmit({
      cities: pick(cityRows).map((r) => ({ city_id: r.id, share_bps: percentToBps(r.pct)! })),
      localities: pick(locRows).map((r) => ({ locality_id: r.id, share_bps: percentToBps(r.pct)! })),
      ages: AGE_BRACKETS.filter((b) => (percentToBps(ages[b]) ?? 0) > 0).map((b) => ({
        bracket: b,
        share_bps: percentToBps(ages[b])!,
      })),
    });
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">
        Copy these from your Instagram Insights (Audience → Top locations and Age range). Each group can add up to 100%;
        you don't need to list every place.
      </p>
      <ShareRows
        title="Top cities"
        description="What share of your followers live in each city?"
        rows={cityRows}
        setRows={setCityRows}
        options={(cities.data ?? []).map((c) => ({ id: c.id, label: c.name }))}
        addLabel="Add city"
        emptyLabel="No cities added."
      />
      <ShareRows
        title="Top areas"
        description="Areas are what local businesses search for. Add the ones you know."
        rows={locRows}
        setRows={setLocRows}
        options={(localities.data ?? []).map((l) => ({ id: l.id, label: l.name, group: l.city.name }))}
        addLabel="Add area"
        emptyLabel="No areas added."
      />
      <section className="rounded-2xl border border-line p-4" aria-labelledby="ages-title">
        <h3 id="ages-title" className="font-bold">
          Age range
        </h3>
        <p className="mb-3 text-sm text-muted">Share of your followers in each age bracket.</p>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          {AGE_BRACKETS.map((b) => (
            <label key={b} className="flex flex-col gap-1 text-sm font-semibold">
              {b}
              <PercentInput label={`Followers aged ${b}`} value={ages[b]} onChange={(v) => setAges({ ...ages, [b]: v })} />
            </label>
          ))}
        </div>
        <TotalBar bps={ageTotal.bps} invalid={ageTotal.invalid} />
      </section>
      {incomplete && <p className="text-sm font-semibold text-danger">Each row needs both a place and a percentage.</p>}
      <Button onClick={submit} disabled={!valid} loading={loading} className="self-start">
        {submitLabel}
      </Button>
    </div>
  );
}
