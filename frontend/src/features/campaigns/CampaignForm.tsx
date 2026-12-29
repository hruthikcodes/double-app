import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import {
  Alert,
  Button,
  Card,
  CardHeader,
  CheckboxField,
  ChipGroup,
  SelectField,
  TextAreaField,
  TextField,
} from "@/components/ui";
import { useBusinessOptions } from "@/features/admin/api";
import { useBusinessById, useMyBusiness } from "@/features/business/api";
import type { CampaignInput } from "@/features/campaigns/api";
import { useCities, useLocalities } from "@/features/geo/api";
import { errorMessage } from "@/lib/api";
import {
  formatINR,
  istDayEnd,
  istDayStart,
  paiseToRupeesInput,
  rupeesToPaise,
  toISTDateInput,
} from "@/lib/format";
import { bpsToPercentInput, percentToBps } from "@/lib/percent";
import { AGE_BRACKETS, NICHES, type AgeBracket, type Campaign, type Niche } from "@/lib/types";

const wholeNumber = (min: number, max: number, message: string) =>
  z.string().refine((v) => {
    const s = v.trim();
    return /^\d+$/.test(s) && Number(s) >= min && Number(s) <= max;
  }, message);

const schema = z
  .object({
    business_id: z.string(),
    title: z.string().trim().min(1, "Give the campaign a name.").max(140),
    offer_text: z.string().trim().min(1, "Describe the offer customers get.").max(200),
    terms: z.string().trim().max(2000),
    target_city_id: z.string().min(1, "Choose a city."),
    target_locality_ids: z.array(z.string()).max(20, "Pick up to 20 areas."),
    target_age_brackets: z.array(z.enum(["13-17", "18-24", "25-34", "35-44", "45+"])),
    niches: z.array(z.enum(NICHES.map((n) => n.value) as [Niche, ...Niche[]])),
    commission: z.string().refine((v) => {
      const bps = percentToBps(v);
      return bps != null && bps >= 1 && bps <= 5000;
    }, "Enter a commission between 0.01% and 50%."),
    budget: z.string().refine((v) => {
      const p = rupeesToPaise(v);
      return p != null && p >= 100;
    }, "Enter a budget in rupees (at least ₹1)."),
    min_bill: z.string().refine((v) => v.trim() === "" || rupeesToPaise(v) != null, "Enter an amount in rupees."),
    max_redemptions: z.string().refine((v) => v.trim() === "" || (/^\d+$/.test(v.trim()) && Number(v) >= 1), "Enter a whole number."),
    code_expiry_hours: wholeNumber(1, 720, "Enter 1–720 hours."),
    refund_window_days: wholeNumber(0, 30, "Enter 0–30 days."),
    require_phone: z.boolean(),
    starts_on: z.string().min(1, "Pick a start date."),
    ends_on: z.string().min(1, "Pick an end date."),
    branch_ids: z.array(z.string()).min(1, "Pick at least one branch where codes can be redeemed."),
  })
  .refine((v) => v.ends_on >= v.starts_on, { path: ["ends_on"], message: "The end date can't be before the start date." });

type Values = z.infer<typeof schema>;

function defaults(initial?: Campaign): Values {
  const today = toISTDateInput(new Date());
  const in30 = toISTDateInput(new Date(Date.now() + 30 * 86400000));
  if (!initial) {
    return {
      business_id: "",
      title: "",
      offer_text: "",
      terms: "",
      target_city_id: "",
      target_locality_ids: [],
      target_age_brackets: ["18-24", "25-34"],
      niches: [],
      commission: "10",
      budget: "5000",
      min_bill: "",
      max_redemptions: "",
      code_expiry_hours: "72",
      refund_window_days: "3",
      require_phone: false,
      starts_on: today,
      ends_on: in30,
      branch_ids: [],
    };
  }
  return {
    business_id: initial.business_id,
    title: initial.title,
    offer_text: initial.offer_text,
    terms: initial.terms ?? "",
    target_city_id: initial.target_city.id,
    target_locality_ids: initial.target_localities.map((l) => l.id),
    target_age_brackets: initial.target_age_brackets,
    niches: initial.niches,
    commission: bpsToPercentInput(initial.default_commission_bps),
    budget: paiseToRupeesInput(initial.budget_paise),
    min_bill: paiseToRupeesInput(initial.min_bill_paise),
    max_redemptions: initial.max_redemptions == null ? "" : String(initial.max_redemptions),
    code_expiry_hours: String(initial.code_expiry_hours),
    refund_window_days: String(initial.refund_window_days),
    require_phone: initial.require_phone,
    starts_on: toISTDateInput(initial.starts_at),
    ends_on: toISTDateInput(initial.ends_at),
    branch_ids: initial.branches.map((b) => b.id),
  };
}

function toInput(v: Values): CampaignInput {
  return {
    business_id: v.business_id || undefined,
    title: v.title,
    offer_text: v.offer_text,
    terms: v.terms.trim() || null,
    target_city_id: v.target_city_id,
    target_locality_ids: v.target_locality_ids,
    target_age_brackets: v.target_age_brackets as AgeBracket[],
    niches: v.niches as Niche[],
    default_commission_bps: percentToBps(v.commission) ?? 0,
    budget_paise: rupeesToPaise(v.budget) ?? 0,
    min_bill_paise: v.min_bill.trim() ? rupeesToPaise(v.min_bill) : null,
    max_redemptions: v.max_redemptions.trim() ? Number(v.max_redemptions) : null,
    code_expiry_hours: Number(v.code_expiry_hours),
    refund_window_days: Number(v.refund_window_days),
    require_phone: v.require_phone,
    starts_at: istDayStart(v.starts_on),
    ends_at: istDayEnd(v.ends_on),
    branch_ids: v.branch_ids,
  };
}

export function CampaignForm({
  initial,
  isAdmin,
  submitting,
  error,
  onSubmit,
}: {
  initial?: Campaign;
  isAdmin: boolean;
  submitting: boolean;
  error: unknown;
  onSubmit: (input: CampaignInput, launch: boolean) => void;
}) {
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: defaults(initial) });
  const { register, control, setValue, formState } = form;
  const e = formState.errors;

  const cities = useCities();
  const myBusiness = useMyBusiness({ enabled: !isAdmin });
  const businessOptions = useBusinessOptions({ enabled: isAdmin });
  const pickedBusinessId = useWatch({ control, name: "business_id" });
  const businessId = initial?.business_id ?? (isAdmin ? pickedBusinessId : myBusiness.data?.id);
  const business = useBusinessById(businessId);
  const cityId = useWatch({ control, name: "target_city_id" });
  const localities = useLocalities(cityId || null);
  const commission = useWatch({ control, name: "commission" });

  // Default the target city to the city of the first branch (or Hyderabad).
  useEffect(() => {
    if (initial || form.getValues("target_city_id") || !cities.data) return;
    const firstBranchCity = business.data?.branches[0]?.locality.city.id;
    const hyderabad = cities.data.find((c) => c.name === "Hyderabad")?.id;
    const pick = firstBranchCity ?? hyderabad;
    if (pick) setValue("target_city_id", pick);
  }, [initial, cities.data, business.data, form, setValue]);

  // Pre-select every active branch for new campaigns.
  useEffect(() => {
    if (initial || !business.data) return;
    setValue(
      "branch_ids",
      business.data.branches.filter((b) => b.is_active).map((b) => b.id),
    );
  }, [initial, business.data, setValue]);

  const submit = (launch: boolean) => form.handleSubmit((v) => onSubmit(toInput(v), launch));
  const exampleBps = percentToBps(commission ?? "");

  return (
    <form noValidate onSubmit={submit(false)} className="flex flex-col gap-5">
      {error != null && <Alert tone="error">{errorMessage(error)}</Alert>}

      {isAdmin && !initial && (
        <Card>
          <CardHeader title="Business" description="Managed campaign: the NextBanyan team runs it for this business." />
          <SelectField label="Business" error={e.business_id?.message} {...register("business_id", { required: true })}>
            <option value="">Choose a business</option>
            {(businessOptions.data?.items ?? []).map((b) => (
              <option key={b.id} value={b.id}>
                {b.name} — {b.owner_email}
              </option>
            ))}
          </SelectField>
        </Card>
      )}

      <Card>
        <CardHeader title="The offer" description="What customers get when they show their code." />
        <div className="flex flex-col gap-4">
          <TextField label="Campaign name" placeholder="Lunch rush" error={e.title?.message} {...register("title")} />
          <TextField
            label="Offer"
            placeholder="Free coffee with lunch"
            error={e.offer_text?.message}
            {...register("offer_text")}
          />
          <TextAreaField
            label="Terms"
            optional
            placeholder="One per customer. Dine-in only. Not valid with other offers."
            error={e.terms?.message}
            {...register("terms")}
          />
        </div>
      </Card>

      <Card>
        <CardHeader title="Who you want to reach" description="NextBanyan ranks influencers by how many of their followers match." />
        <div className="flex flex-col gap-4">
          <SelectField
            label="City"
            error={e.target_city_id?.message}
            {...register("target_city_id", { onChange: () => setValue("target_locality_ids", []) })}
          >
            <option value="">Choose a city</option>
            {(cities.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </SelectField>
          <Controller
            control={control}
            name="target_locality_ids"
            render={({ field }) => (
              <ChipGroup
                legend="Areas"
                hint={(localities.data ?? []).length === 0 ? "No areas listed for this city yet; the city is used instead." : "Pick the areas around your branch."}
                options={(localities.data ?? []).map((l) => ({ value: l.id, label: l.name }))}
                value={field.value}
                onChange={field.onChange}
                error={e.target_locality_ids?.message}
              />
            )}
          />
          <Controller
            control={control}
            name="target_age_brackets"
            render={({ field }) => (
              <ChipGroup
                legend="Ages"
                options={AGE_BRACKETS.map((a) => ({ value: a, label: a }))}
                value={field.value}
                onChange={field.onChange}
              />
            )}
          />
          <Controller
            control={control}
            name="niches"
            render={({ field }) => (
              <ChipGroup legend="Topics" options={NICHES} value={field.value} onChange={field.onChange} />
            )}
          />
        </div>
      </Card>

      <Card>
        <CardHeader
          title="Money"
          description={`${isAdmin ? "The business pays" : "You pay"} influencers directly. NextBanyan tracks what is owed.`}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Commission"
            inputMode="decimal"
            suffix="%"
            hint={exampleBps ? `On a ₹600 bill the influencer earns ${formatINR(Math.floor((60000 * exampleBps + 5000) / 10000))}.` : undefined}
            error={e.commission?.message}
            {...register("commission")}
          />
          <TextField
            label="Commission budget"
            inputMode="decimal"
            prefix="₹"
            hint="Code issuing pauses when commission reaches this."
            error={e.budget?.message}
            {...register("budget")}
          />
          <TextField
            label="Minimum bill"
            optional
            inputMode="decimal"
            prefix="₹"
            error={e.min_bill?.message}
            {...register("min_bill")}
          />
          <TextField
            label="Maximum redemptions"
            optional
            inputMode="numeric"
            error={e.max_redemptions?.message}
            {...register("max_redemptions")}
          />
        </div>
        <p className="mt-4 rounded-2xl bg-cream px-4 py-3 text-sm text-muted">
          NextBanyan's fee: {initial ? formatINR(initial.double_fee_per_bill_paise) : "₹30"} per verified bill, capped at{" "}
          {initial ? formatINR(initial.double_fee_cap_paise) : "₹1,500"} per campaign. Invoiced separately.
        </p>
      </Card>

      <Card>
        <CardHeader title="When and where" />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Starts" type="date" error={e.starts_on?.message} {...register("starts_on")} />
          <TextField label="Ends" type="date" hint="Codes stop at 11:59 pm India time." error={e.ends_on?.message} {...register("ends_on")} />
        </div>
        <div className="mt-4">
          <Controller
            control={control}
            name="branch_ids"
            render={({ field }) => (
              <ChipGroup
                legend="Branches that accept codes"
                options={(business.data?.branches ?? []).map((b) => ({
                  value: b.id,
                  label: `${b.name} · ${b.locality.name}${b.is_active ? "" : " (inactive)"}`,
                }))}
                value={field.value}
                onChange={field.onChange}
                error={e.branch_ids?.message}
                hint={!businessId ? "Choose the business first." : undefined}
              />
            )}
          />
        </div>
      </Card>

      <Card>
        <CardHeader title="Code rules" />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Codes expire after"
            inputMode="numeric"
            suffix="hours"
            error={e.code_expiry_hours?.message}
            {...register("code_expiry_hours")}
          />
          <TextField
            label="Refund window"
            inputMode="numeric"
            suffix="days"
            hint="Bills are verified after this many days."
            error={e.refund_window_days?.message}
            {...register("refund_window_days")}
          />
        </div>
        <div className="mt-4">
          <CheckboxField
            label="Ask customers for their mobile number"
            hint="Limits each phone to one active code. NextBanyan stores only a scrambled (hashed) form."
            {...register("require_phone")}
          />
        </div>
      </Card>

      <div className="flex flex-wrap justify-end gap-2">
        {initial ? (
          <Button type="submit" loading={submitting}>
            Save changes
          </Button>
        ) : (
          <>
            <Button type="submit" variant="secondary" loading={submitting}>
              Save as draft
            </Button>
            <Button type="button" onClick={submit(true)} loading={submitting}>
              Save and launch
            </Button>
          </>
        )}
      </div>
    </form>
  );
}
