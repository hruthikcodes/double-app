import { useState } from "react";

import { Alert, Button, Card, CardHeader, PageHeader, QueryState, TextField, useToast } from "@/components/ui";
import { useSettings, useUpdateSettings } from "@/features/admin/api";
import { ConnectionsCard } from "@/features/admin/ConnectionsCard";
import { errorMessage } from "@/lib/api";
import { formatBps, formatINR, paiseToRupeesInput, rupeesToPaise } from "@/lib/format";
import { bpsToPercentInput, percentToBps } from "@/lib/percent";
import type { PlatformSetting } from "@/lib/types";

/** Settings are stored as integers; show them in the unit people think in. */
type Unit = "paise" | "bps" | "count";
const unitOf = (key: string): Unit => (key.endsWith("_paise") ? "paise" : key.endsWith("_bps") ? "bps" : "count");

const toInput = (s: PlatformSetting, value = s.value) =>
  unitOf(s.key) === "paise" ? paiseToRupeesInput(value) : unitOf(s.key) === "bps" ? bpsToPercentInput(value) : String(value);

function parse(key: string, input: string): number | null {
  const unit = unitOf(key);
  if (unit === "paise") return rupeesToPaise(input);
  if (unit === "bps") return percentToBps(input);
  return /^\d+$/.test(input.trim()) ? Number(input.trim()) : null;
}

const show = (key: string, value: number) =>
  unitOf(key) === "paise" ? formatINR(value) : unitOf(key) === "bps" ? formatBps(value) : String(value);

function SettingsForm({ settings }: { settings: PlatformSetting[] }) {
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(settings.map((s) => [s.key, toInput(s)])));
  const update = useUpdateSettings();
  const toast = useToast();

  const errors: Record<string, string> = {};
  const changed: Record<string, number> = {};
  for (const s of settings) {
    const v = parse(s.key, values[s.key] ?? "");
    if (v == null) errors[s.key] = "Enter a valid number.";
    else if (v < s.minimum || v > s.maximum) errors[s.key] = `Between ${show(s.key, s.minimum)} and ${show(s.key, s.maximum)}.`;
    else if (v !== s.value) changed[s.key] = v;
  }
  const hasErrors = Object.keys(errors).length > 0;
  const dirty = Object.keys(changed).length > 0;

  return (
    <form
      noValidate
      className="flex flex-col gap-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (hasErrors || !dirty) return;
        update.mutate(changed, {
          onSuccess: (fresh) => {
            setValues(Object.fromEntries(fresh.map((s) => [s.key, toInput(s)])));
            toast.success("Settings saved. New campaigns use them from now on.");
          },
        });
      }}
    >
      {update.isError && <Alert tone="error">{errorMessage(update.error)}</Alert>}
      <div className="grid gap-5 md:grid-cols-2">
        {settings.map((s) => {
          const unit = unitOf(s.key);
          return (
            <TextField
              key={s.key}
              label={s.label}
              inputMode={unit === "count" ? "numeric" : "decimal"}
              prefix={unit === "paise" ? "₹" : undefined}
              suffix={unit === "bps" ? "%" : undefined}
              value={values[s.key] ?? ""}
              onChange={(e) => setValues((v) => ({ ...v, [s.key]: e.target.value }))}
              error={errors[s.key]}
              hint={`${s.help} Default: ${show(s.key, s.default)}.`}
            />
          );
        })}
      </div>
      <div className="flex justify-end">
        <Button type="submit" loading={update.isPending} disabled={!dirty || hasErrors}>
          Save settings
        </Button>
      </div>
    </form>
  );
}

export default function AdminSettingsPage() {
  const settings = useSettings();
  return (
    <>
      <PageHeader title="Platform settings" description="Pilot pricing and defaults. Every change is written to the audit log." />
      <div className="flex flex-col gap-5">
        <Card>
          <CardHeader
            title="Pricing and defaults"
            description="Fee settings are copied onto each campaign when it's created, so changing them never alters existing campaigns."
          />
          <QueryState query={settings}>{(list) => <SettingsForm settings={list} />}</QueryState>
        </Card>
        <ConnectionsCard />
      </div>
    </>
  );
}
