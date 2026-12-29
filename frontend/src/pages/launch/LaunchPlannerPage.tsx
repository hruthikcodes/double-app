import clsx from "clsx";
import { useEffect, useMemo, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router";

import {
  Alert,
  Button,
  Card,
  CardHeader,
  CheckboxField,
  ChipGroup,
  PageHeader,
  PageSpinner,
  SelectField,
  TextAreaField,
  TextField,
  useToast,
} from "@/components/ui";
import { useBusinessOptions } from "@/features/admin/api";
import { useMe } from "@/features/auth/api";
import { useCities } from "@/features/geo/api";
import {
  BONUS_METRICS,
  OBJECTIVES,
  type LaunchInput,
  useLaunchBase,
  useLaunchCampaign,
  useLaunchTemplates,
  useRecommend,
  useSaveLaunch,
} from "@/features/launch/api";
import { OfferPreview } from "@/features/launch/OfferPreview";
import { PlanSummary } from "@/features/launch/PlanSummary";
import { errorMessage } from "@/lib/api";
import { formatINR, istDayEnd, istDayStart, paiseToRupeesInput, rupeesToPaise, toISTDateInput } from "@/lib/format";
import { bonusCondition, bonusForBase, planSize, planTotals } from "@/lib/launchFees";
import {
  ACCOUNT_TYPES,
  AGE_BRACKETS,
  CONTENT_RATINGS,
  LANGUAGES,
  type AccountType,
  type AgeBracket,
  type BonusMetric,
  type ContentRating,
  type Language,
  type LaunchCampaign,
  type LaunchIndustry,
  type LaunchObjective,
  type LaunchTemplates,
} from "@/lib/types";

type WaveDraft = { key: string; name: string; brief: string; from: string; until: string };
type LineDraft = { key: string; wave: number; account_type: AccountType; pages: string; base: string; bonus: string };
type Draft = {
  business_id: string;
  industry: LaunchIndustry;
  title: string;
  objective: LaunchObjective;
  brief: string;
  deliverables: string;
  dos_and_donts: string;
  destination_url: string;
  target_states: string[];
  target_city_ids: string[];
  target_age_brackets: AgeBracket[];
  languages: Language[];
  max_content_rating: ContentRating;
  budget: string;
  bonus_metric: BonusMetric;
  bonus_threshold: string;
  bonus_window_hours: string;
  result_label: string;
  wave_template: string;
  launch_day: string;
  waves: WaveDraft[];
  lines: LineDraft[];
};

let keySeq = 0;
const newKey = () => `k${++keySeq}`;
const addDays = (day: string, n: number) => toISTDateInput(new Date(new Date(`${day}T12:00:00+05:30`).getTime() + n * 86_400_000));

function wavesFor(templates: LaunchTemplates, key: string, launchDay: string): WaveDraft[] {
  const tpl = templates.wave_templates.find((w) => w.key === key);
  if (!tpl || key === "single") {
    return [{ key: newKey(), name: tpl?.steps[0]?.name ?? "Main drop", brief: "", from: launchDay, until: addDays(launchDay, 2) }];
  }
  return tpl.steps.map((s) => {
    const day = addDays(launchDay, s.day_offset);
    return { key: newKey(), name: s.name, brief: s.brief, from: day, until: day };
  });
}

function defaultLines(templates: LaunchTemplates, industry: LaunchIndustry): LineDraft[] {
  const tpl = templates.industries.find((i) => i.industry === industry);
  const first = tpl?.mix[0];
  if (!first) return [];
  return [
    {
      key: newKey(),
      wave: 0,
      account_type: first.account_type,
      pages: "10",
      base: paiseToRupeesInput(first.base_paise),
      bonus: paiseToRupeesInput(first.bonus_paise),
    },
  ];
}

function fromTemplate(templates: LaunchTemplates, industry: LaunchIndustry): Partial<Draft> {
  const t = templates.industries.find((i) => i.industry === industry)!;
  return {
    industry,
    title: t.example_title,
    objective: t.objective,
    brief: t.example_brief,
    deliverables: t.deliverables,
    bonus_metric: t.bonus_metric,
    bonus_threshold: String(t.bonus_threshold),
    bonus_window_hours: String(t.bonus_window_hours),
    result_label: t.result_label,
  };
}

function initialDraft(templates: LaunchTemplates, existing?: LaunchCampaign): Draft {
  if (existing) {
    const waveIndex = new Map(existing.waves.map((w, i) => [w.id, i]));
    return {
      business_id: existing.business_id,
      industry: existing.industry,
      title: existing.title,
      objective: existing.objective,
      brief: existing.brief,
      deliverables: existing.deliverables,
      dos_and_donts: existing.dos_and_donts ?? "",
      destination_url: existing.destination_url ?? "",
      target_states: existing.target_states,
      target_city_ids: existing.target_cities.map((c) => c.id),
      target_age_brackets: existing.target_age_brackets,
      languages: existing.languages,
      max_content_rating: existing.max_content_rating,
      budget: paiseToRupeesInput(existing.budget_paise),
      bonus_metric: existing.bonus_metric,
      bonus_threshold: existing.bonus_threshold ? String(existing.bonus_threshold) : "",
      bonus_window_hours: String(existing.bonus_window_hours),
      result_label: existing.result_label ?? "",
      wave_template: "custom",
      launch_day: toISTDateInput(existing.launch_date ?? existing.starts_at),
      waves: existing.waves.map((w) => ({
        key: newKey(),
        name: w.name,
        brief: w.brief ?? "",
        from: toISTDateInput(w.publish_from),
        until: toISTDateInput(w.publish_until),
      })),
      lines: existing.lines.map((l) => ({
        key: newKey(),
        wave: waveIndex.get(l.wave_id) ?? 0,
        account_type: l.account_type,
        pages: String(l.pages_needed),
        base: paiseToRupeesInput(l.base_paise),
        bonus: paiseToRupeesInput(l.bonus_paise),
      })),
    };
  }
  const launchDay = addDays(toISTDateInput(new Date()), 7);
  return {
    business_id: "",
    target_states: ["Telangana", "Andhra Pradesh"],
    target_city_ids: [],
    target_age_brackets: ["18-24", "25-34"],
    languages: ["telugu"],
    max_content_rating: "general",
    budget: "50000",
    dos_and_donts: "",
    destination_url: "",
    wave_template: "single",
    launch_day: launchDay,
    waves: wavesFor(templates, "single", launchDay),
    lines: defaultLines(templates, "movie"),
    ...(fromTemplate(templates, "movie") as Pick<
      Draft,
      "industry" | "title" | "objective" | "brief" | "deliverables" | "bonus_metric" | "bonus_threshold" | "bonus_window_hours" | "result_label"
    >),
  };
}

function validate(d: Draft, isAdmin: boolean): string[] {
  const errors: string[] = [];
  const today = toISTDateInput(new Date());
  if (isAdmin && !d.business_id) errors.push("Choose the brand this campaign is for.");
  if (!d.title.trim()) errors.push("Give the campaign a name.");
  if (!d.brief.trim()) errors.push("Say what pages should make.");
  if (!d.deliverables.trim()) errors.push("List the deliverables.");
  const budget = rupeesToPaise(d.budget);
  if (budget == null || budget < 100_000) errors.push("Enter a budget of at least ₹1,000.");
  if (d.waves.length === 0) errors.push("Add at least one wave.");
  d.waves.forEach((w, i) => {
    if (!w.name.trim()) errors.push(`Name wave ${i + 1}.`);
    if (!w.from || !w.until || w.until < w.from) errors.push(`Wave ${i + 1}: the last posting day can't be before the first.`);
    else if (w.until < today) errors.push(`“${w.name || `Wave ${i + 1}`}” ends before today. Move it, or the release day, later.`);
  });
  if (d.lines.length === 0) errors.push("Add at least one line of pages.");
  d.lines.forEach((l, i) => {
    const pages = Number(l.pages);
    const base = rupeesToPaise(l.base);
    const isDesign = l.account_type === "designer";
    if (!Number.isInteger(pages) || pages < 1 || pages > 500) errors.push(`Line ${i + 1}: ${isDesign ? "designs" : "pages"} must be 1–500.`);
    if (base == null || base < 10_000) errors.push(`Line ${i + 1}: the ${isDesign ? "fee per design" : "base fee"} must be at least ₹100.`);
    if (!isDesign && d.bonus_metric !== "none" && l.bonus.trim() && rupeesToPaise(l.bonus) == null) errors.push(`Line ${i + 1}: enter the bonus in rupees.`);
  });
  if (d.bonus_metric !== "none") {
    const t = Number(d.bonus_threshold);
    if (!Number.isInteger(t) || t < 1) errors.push("Say how many results earn the bonus.");
    const hours = Number(d.bonus_window_hours);
    if (!Number.isInteger(hours) || hours < 1 || hours > 720) errors.push("The results window must be 1–720 hours.");
  }
  if (d.bonus_metric === "link_clicks" && !/^https?:\/\/\S+$/.test(d.destination_url.trim()))
    errors.push("Add the link that tracking links open, such as the booking page.");
  if (d.destination_url.trim() && !/^https?:\/\/\S+$/.test(d.destination_url.trim())) errors.push("The destination link must start with https://");
  return errors;
}

function toInput(d: Draft): LaunchInput {
  const noBonus = d.bonus_metric === "none";
  return {
    business_id: d.business_id || undefined,
    title: d.title.trim(),
    industry: d.industry,
    objective: d.objective,
    brief: d.brief.trim(),
    deliverables: d.deliverables.trim(),
    dos_and_donts: d.dos_and_donts.trim() || null,
    destination_url: d.destination_url.trim() || null,
    target_city_ids: d.target_city_ids,
    target_states: d.target_states,
    target_age_brackets: d.target_age_brackets,
    languages: d.languages,
    max_content_rating: d.max_content_rating,
    launch_date: d.launch_day ? istDayStart(d.launch_day) : null,
    budget_paise: rupeesToPaise(d.budget) ?? 0,
    bonus_metric: d.bonus_metric,
    bonus_threshold: noBonus ? null : Number(d.bonus_threshold),
    bonus_window_hours: Number(d.bonus_window_hours) || 24,
    result_label: noBonus ? null : d.result_label.trim() || null,
    waves: d.waves.map((w) => ({
      name: w.name.trim(),
      brief: w.brief.trim() || null,
      publish_from: istDayStart(w.from),
      publish_until: istDayEnd(w.until),
    })),
    lines: d.lines.map((l) => ({
      wave: l.wave,
      account_type: l.account_type,
      pages_needed: Number(l.pages),
      base_paise: rupeesToPaise(l.base) ?? 0,
      bonus_paise: noBonus || l.account_type === "designer" ? 0 : rupeesToPaise(l.bonus) ?? 0,
    })),
  };
}

export default function LaunchPlannerPage() {
  const { id } = useParams();
  const base = useLaunchBase();
  const templates = useLaunchTemplates();
  const existing = useLaunchCampaign(id ?? "", !!id);
  if (templates.isPending || (id && existing.isPending)) return <PageSpinner />;
  if (templates.isError) return <Alert tone="error">{errorMessage(templates.error)}</Alert>;
  if (id && existing.isError) return <Alert tone="error">{errorMessage(existing.error)}</Alert>;
  if (id && existing.data && existing.data.status !== "draft") return <Navigate to={`${base}/${id}`} replace />;
  return <Planner key={id ?? "new"} templates={templates.data} existing={id ? existing.data : undefined} />;
}

function Planner({ templates, existing }: { templates: LaunchTemplates; existing?: LaunchCampaign }) {
  const me = useMe();
  const isAdmin = me.data?.user.role === "admin";
  const base = useLaunchBase();
  const navigate = useNavigate();
  const toast = useToast();
  const cities = useCities();
  const businesses = useBusinessOptions({ enabled: isAdmin });
  const save = useSaveLaunch(existing?.id);
  const recommend = useRecommend();
  const [d, setD] = useState<Draft>(() => initialDraft(templates, existing));
  const [errors, setErrors] = useState<string[]>([]);
  const [notes, setNotes] = useState<string[]>([]);
  const [preview, setPreview] = useState(false);
  const [wantDesigns, setWantDesigns] = useState(() => !!existing?.lines.some((l) => l.account_type === "designer"));
  const set = (patch: Partial<Draft>) => setD((prev) => ({ ...prev, ...patch }));
  const tpl = templates.industries.find((i) => i.industry === d.industry)!;
  const feeBps = existing?.fee_bps ?? templates.fee_bps;

  const states = useMemo(() => [...new Set((cities.data ?? []).map((c) => c.state))].sort(), [cities.data]);
  const noBonus = d.bonus_metric === "none";
  const plan = planTotals(
    d.lines.map((l) => ({
      pages: Number(l.pages) || 0,
      base_paise: rupeesToPaise(l.base) ?? 0,
      bonus_paise: noBonus ? 0 : rupeesToPaise(l.bonus) ?? 0,
      is_design: l.account_type === "designer",
    })),
    feeBps,
  );
  const budgetPaise = rupeesToPaise(d.budget);
  const firstLine = d.lines.find((l) => l.account_type !== "designer");

  useEffect(() => {
    if (errors.length) setErrors(validate(d, isAdmin));
  }, [d]); // eslint-disable-line react-hooks/exhaustive-deps -- re-check only after a failed save

  function pickIndustry(industry: LaunchIndustry) {
    const wasExample = templates.industries.some((t) => t.example_title === d.title || t.example_brief === d.brief);
    const t = fromTemplate(templates, industry);
    set({
      ...t,
      ...(wasExample || !d.title.trim() ? {} : { title: d.title, brief: d.brief }),
      wave_template: industry === "movie" ? d.wave_template : d.wave_template === "movie_release" ? "single" : d.wave_template,
    });
    setNotes([]);
  }

  function applyWaveTemplate(key: string, requestedDay = d.launch_day) {
    // Keep every wave in the future: a release 7 days out can't have a "15 days before" wave.
    const firstOffset = Math.min(0, ...(templates.wave_templates.find((w) => w.key === key)?.steps.map((s) => s.day_offset) ?? [0]));
    const earliest = addDays(toISTDateInput(new Date()), 1 - firstOffset);
    const launchDay = requestedDay < earliest ? earliest : requestedDay;
    const waves = wavesFor(templates, key, launchDay);
    set({
      wave_template: key,
      launch_day: launchDay,
      waves,
      lines: d.lines.map((l) => ({ ...l, wave: Math.min(l.wave, waves.length - 1) })),
    });
  }

  function runRecommend() {
    const budget = rupeesToPaise(d.budget);
    if (budget == null || budget < 100_000) {
      setErrors(["Enter a budget of at least ₹1,000 first."]);
      return;
    }
    const wt = templates.wave_templates.find((w) => w.key === d.wave_template);
    const weights =
      wt && wt.steps.length === d.waves.length ? wt.steps.map((s) => s.weight) : d.waves.map(() => 1);
    recommend.mutate(
      {
        budget_paise: budget,
        industry: d.industry,
        wave_weights: weights,
        languages: d.languages,
        max_content_rating: d.max_content_rating,
        include_bonus: !noBonus,
        include_designers: wantDesigns,
      },
      {
        onSuccess: (rec) => {
          setNotes(rec.notes);
          if (rec.lines.length) {
            set({
              lines: rec.lines.map((l) => ({
                key: newKey(),
                wave: l.wave,
                account_type: l.account_type,
                pages: String(l.pages_needed),
                base: paiseToRupeesInput(l.base_paise),
                bonus: paiseToRupeesInput(l.bonus_paise),
              })),
            });
            toast.success(`Suggested ${planSize(rec.plan)} for ${formatINR(rec.plan.total_paise)}.`);
          }
        },
        onError: (err) => toast.error(errorMessage(err)),
      },
    );
  }

  function submit() {
    const errs = validate(d, isAdmin);
    setErrors(errs);
    if (errs.length) {
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    save.mutate(toInput(d), {
      onSuccess: (c) => {
        toast.success(existing ? "Draft saved." : "Draft created. Review it, then launch.");
        navigate(`${base}/${c.id}`);
      },
      onError: (err) => {
        setErrors([errorMessage(err)]);
        window.scrollTo({ top: 0, behavior: "smooth" });
      },
    });
  }

  const updateWave = (i: number, patch: Partial<WaveDraft>) =>
    set({ wave_template: "custom", waves: d.waves.map((w, j) => (j === i ? { ...w, ...patch } : w)) });
  const updateLine = (i: number, patch: Partial<LineDraft>) => set({ lines: d.lines.map((l, j) => (j === i ? { ...l, ...patch } : l)) });

  return (
    <>
      <Link to={base} className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
        ← Launch campaigns
      </Link>
      <PageHeader
        eyebrow="Launch Campaigns"
        title={existing ? "Edit draft" : "Plan a launch campaign"}
        description="Promote a release through many relevant pages in one go: fixed offers, no haggling with each admin, and you only pay for what's delivered."
      />
      {errors.length > 0 && (
        <div className="mb-5">
          <Alert tone="error" title="Fix these before saving">
            <ul className="list-disc pl-5">
              {errors.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          </Alert>
        </div>
      )}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex flex-col gap-5">
          <Card>
            <CardHeader title="1. What are you promoting?" />
            {isAdmin && (
              <div className="mb-4">
                <SelectField label="Brand" value={d.business_id} onChange={(e) => set({ business_id: e.target.value })}>
                  <option value="">Choose a business</option>
                  {(businesses.data?.items ?? []).map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </SelectField>
              </div>
            )}
            <div role="radiogroup" aria-label="Industry" className="mb-4 grid grid-cols-2 gap-2 xl:grid-cols-4">
              {templates.industries.map((t) => (
                <button
                  key={t.industry}
                  type="button"
                  role="radio"
                  aria-checked={d.industry === t.industry}
                  onClick={() => pickIndustry(t.industry)}
                  className={clsx(
                    "rounded-2xl border px-3 py-2.5 text-left text-sm font-bold transition-colors",
                    d.industry === t.industry ? "border-ink bg-lime-soft" : "border-line bg-paper hover:bg-mint/60",
                  )}
                >
                  {t.label}
                  <span className="mt-0.5 block text-xs font-normal text-muted">{t.measurement}</span>
                </button>
              ))}
            </div>
            <p className="mb-4 text-sm text-muted">
              <span className="font-semibold text-ink">Idea that works:</span> {tpl.creative_idea}.
            </p>
            {tpl.note && (
              <div className="mb-4">
                <Alert tone="info">{tpl.note}</Alert>
              </div>
            )}
            <div className="flex flex-col gap-4">
              <TextField label="Campaign name" value={d.title} maxLength={140} onChange={(e) => set({ title: e.target.value })} />
              <SelectField label="Goal" value={d.objective} onChange={(e) => set({ objective: e.target.value as LaunchObjective })}>
                {OBJECTIVES.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </SelectField>
              <TextAreaField
                label="What to make"
                hint="The idea pages riff on. Keep it short and specific; pages bring the humour."
                value={d.brief}
                maxLength={2000}
                onChange={(e) => set({ brief: e.target.value })}
              />
              <TextAreaField label="Deliverables" rows={2} value={d.deliverables} maxLength={300} onChange={(e) => set({ deliverables: e.target.value })} />
              <TextAreaField
                label="Do's and don'ts"
                optional
                rows={2}
                hint="Every offer also carries the ad-label rule and, for movies, no fake reviews or reactions."
                value={d.dos_and_donts}
                maxLength={2000}
                onChange={(e) => set({ dos_and_donts: e.target.value })}
              />
              <TextField
                label="Link people should open"
                type="url"
                optional={d.bonus_metric !== "link_clicks"}
                placeholder="https://tickets.example.com/your-film"
                hint="Each page gets its own tracking link to this page, with UTM tags so you can see bookings in your own analytics."
                value={d.destination_url}
                onChange={(e) => set({ destination_url: e.target.value })}
              />
            </div>
          </Card>

          <Card>
            <CardHeader title="2. Who should see it?" description="Pages are ranked by how much of their audience matches, not by follower count." />
            <div className="flex flex-col gap-4">
              <ChipGroup legend="States" options={states.map((s) => ({ value: s, label: s }))} value={d.target_states} onChange={(v) => set({ target_states: v })} />
              <ChipGroup
                legend="Also these cities"
                hint="Optional: for a city-specific release or event."
                options={(cities.data ?? []).filter((c) => !d.target_states.includes(c.state)).map((c) => ({ value: c.id, label: c.name }))}
                value={d.target_city_ids}
                onChange={(v) => set({ target_city_ids: v })}
              />
              <ChipGroup
                legend="Ages"
                options={AGE_BRACKETS.map((a) => ({ value: a, label: a }))}
                value={d.target_age_brackets}
                onChange={(v) => set({ target_age_brackets: v })}
              />
              <ChipGroup
                legend="Languages"
                hint="Only pages that post in one of these get offers."
                options={LANGUAGES}
                value={d.languages}
                onChange={(v) => set({ languages: v })}
              />
              <SelectField
                label="Edgiest tone you're happy with"
                value={d.max_content_rating}
                onChange={(e) => set({ max_content_rating: e.target.value as ContentRating })}
              >
                {CONTENT_RATINGS.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}: {r.hint.toLowerCase()}
                  </option>
                ))}
              </SelectField>
            </div>
          </Card>

          <Card>
            <CardHeader title="3. When should pages post?" description="Each wave is a posting window. Pages are booked per wave." />
            <div className="mb-4 grid gap-4 xl:grid-cols-2">
              <SelectField label="Schedule" value={d.wave_template} onChange={(e) => applyWaveTemplate(e.target.value)}>
                {templates.wave_templates.map((w) => (
                  <option key={w.key} value={w.key}>
                    {w.label}
                  </option>
                ))}
                <option value="custom">Custom</option>
              </SelectField>
              <TextField
                label={d.industry === "movie" ? "Release day" : "Launch day"}
                type="date"
                value={d.launch_day}
                onChange={(e) =>
                  d.wave_template === "custom" ? set({ launch_day: e.target.value }) : applyWaveTemplate(d.wave_template, e.target.value)
                }
              />
            </div>
            <ol className="flex flex-col gap-3">
              {d.waves.map((w, i) => (
                <li key={w.key} className="rounded-2xl bg-cream p-3">
                  <div className="grid grid-cols-2 gap-3 xl:grid-cols-[1.4fr_1fr_1fr_auto] xl:items-end">
                    <TextField
                      label={`Wave ${i + 1}`}
                      className="col-span-2 xl:col-span-1"
                      value={w.name}
                      maxLength={80}
                      onChange={(e) => updateWave(i, { name: e.target.value })}
                    />
                    <TextField label="First day" type="date" value={w.from} onChange={(e) => updateWave(i, { from: e.target.value })} />
                    <TextField label="Last day" type="date" value={w.until} onChange={(e) => updateWave(i, { until: e.target.value })} />
                    {d.waves.length > 1 && (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="justify-self-start"
                        aria-label={`Remove wave ${i + 1}`}
                        onClick={() =>
                          set({
                            wave_template: "custom",
                            waves: d.waves.filter((_, j) => j !== i),
                            lines: d.lines.filter((l) => l.wave !== i).map((l) => ({ ...l, wave: l.wave > i ? l.wave - 1 : l.wave })),
                          })
                        }
                      >
                        Remove
                      </Button>
                    )}
                  </div>
                  {w.brief && <p className="mt-2 text-xs text-muted">{w.brief}</p>}
                </li>
              ))}
            </ol>
            {d.waves.length < 10 && (
              <Button
                variant="secondary"
                size="sm"
                className="mt-3"
                onClick={() =>
                  set({
                    wave_template: "custom",
                    waves: [...d.waves, { key: newKey(), name: `Wave ${d.waves.length + 1}`, brief: "", from: d.launch_day, until: d.launch_day }],
                  })
                }
              >
                + Add a wave
              </Button>
            )}
            {d.industry === "movie" && (
              <p className="mt-3 text-xs text-muted">
                Use authorised promotional material and original humour. Paid posts must never fake public reactions or reviews.
              </p>
            )}
          </Card>

          <Card>
            <CardHeader
              title="4. Budget and pages"
              description="Set your budget and let NextBanyan suggest a mix at what matching pages usually charge, or set lines yourself."
            />
            <div className="mb-4 flex flex-wrap items-end gap-3">
              <TextField
                label="Total budget (including NextBanyan's fee)"
                prefix="₹"
                inputMode="decimal"
                className="w-56"
                value={d.budget}
                onChange={(e) => set({ budget: e.target.value })}
              />
              <Button variant="accent" loading={recommend.isPending} onClick={runRecommend}>
                Recommend a mix
              </Button>
            </div>
            <div className="mb-4">
              <CheckboxField
                label="Include meme designers"
                hint="They make original memes that you approve and your pages post. Good when pages are busy or you want one look."
                checked={wantDesigns}
                onChange={(e) => setWantDesigns(e.target.checked)}
              />
            </div>
            {notes.length > 0 && (
              <div className="mb-4">
                <Alert tone="info" title="About this suggestion">
                  <ul className="list-disc pl-5">
                    {notes.map((n) => (
                      <li key={n}>{n}</li>
                    ))}
                  </ul>
                </Alert>
              </div>
            )}
            <div className="flex flex-col gap-3">
              {d.lines.map((l, i) => {
                const pages = Number(l.pages) || 0;
                const isDesign = l.account_type === "designer";
                const lineTotal = pages * ((rupeesToPaise(l.base) ?? 0) + (noBonus || isDesign ? 0 : rupeesToPaise(l.bonus) ?? 0));
                return (
                  <div key={l.key} className="rounded-2xl bg-cream p-3">
                    <div className="grid grid-cols-2 gap-3 xl:grid-cols-[1.2fr_1.3fr_0.6fr_0.8fr_0.8fr]">
                      <SelectField label="Wave" className="col-span-2 xl:col-span-1" value={l.wave} onChange={(e) => updateLine(i, { wave: Number(e.target.value) })}>
                        {d.waves.map((w, j) => (
                          <option key={w.key} value={j}>
                            {w.name || `Wave ${j + 1}`}
                          </option>
                        ))}
                      </SelectField>
                      <SelectField
                        label="Pages or designers"
                        className="col-span-2 xl:col-span-1"
                        value={l.account_type}
                        onChange={(e) => {
                          const t = e.target.value as AccountType;
                          const def = templates.account_types.find((a) => a.value === t)!.default_base_paise;
                          updateLine(i, { account_type: t, base: paiseToRupeesInput(def), bonus: t === "designer" ? "0" : paiseToRupeesInput(bonusForBase(def)) });
                        }}
                      >
                        {ACCOUNT_TYPES.map((a) => (
                          <option key={a.value} value={a.value}>
                            {templates.account_types.find((x) => x.value === a.value)?.label ?? a.label}
                          </option>
                        ))}
                      </SelectField>
                      <TextField label={isDesign ? "Designs" : "How many"} inputMode="numeric" value={l.pages} onChange={(e) => updateLine(i, { pages: e.target.value })} />
                      <TextField label={isDesign ? "Fee per design" : "Base per page"} prefix="₹" inputMode="decimal" value={l.base} onChange={(e) => updateLine(i, { base: e.target.value })} />
                      <TextField
                        label={isDesign ? "Bonus" : "Bonus per page"}
                        prefix="₹"
                        inputMode="decimal"
                        disabled={noBonus || isDesign}
                        value={noBonus || isDesign ? "0" : l.bonus}
                        onChange={(e) => updateLine(i, { bonus: e.target.value })}
                      />
                    </div>
                    <div className="mt-2 flex items-center justify-between text-sm">
                      <span className="text-muted">
                        Up to {formatINR(lineTotal)} for these {isDesign ? "designs, due before the wave starts" : "pages"}
                      </span>
                      <Button variant="ghost" size="sm" onClick={() => set({ lines: d.lines.filter((_, j) => j !== i) })}>
                        Remove
                      </Button>
                    </div>
                  </div>
                );
              })}
            </div>
            <Button
              variant="secondary"
              size="sm"
              className="mt-3"
              onClick={() => {
                const t = tpl.mix[Math.min(d.lines.length, tpl.mix.length - 1)] ?? tpl.mix[0];
                set({
                  lines: [
                    ...d.lines,
                    { key: newKey(), wave: 0, account_type: t.account_type, pages: "5", base: paiseToRupeesInput(t.base_paise), bonus: paiseToRupeesInput(t.bonus_paise) },
                  ],
                });
              }}
            >
              + Add pages
            </Button>
          </Card>

          <Card>
            <CardHeader
              title="5. Performance bonus"
              description="A fixed fee plus a bonus for results works best: pages get a guaranteed fee and a reason to push."
            />
            <div className="grid gap-4 sm:grid-cols-2">
              <SelectField label="What earns the bonus" value={d.bonus_metric} onChange={(e) => set({ bonus_metric: e.target.value as BonusMetric })}>
                {BONUS_METRICS.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </SelectField>
              {!noBonus && (
                <TextField
                  label="Called (shown to pages)"
                  value={d.result_label}
                  maxLength={60}
                  placeholder={d.bonus_metric === "link_clicks" ? "valid ticket-link clicks" : "confirmed test drives"}
                  onChange={(e) => set({ result_label: e.target.value })}
                />
              )}
              {!noBonus && (
                <TextField label="How many earn it" inputMode="numeric" value={d.bonus_threshold} onChange={(e) => set({ bonus_threshold: e.target.value })} />
              )}
              {!noBonus && (
                <TextField
                  label="Within (hours after posting)"
                  inputMode="numeric"
                  value={d.bonus_window_hours}
                  onChange={(e) => set({ bonus_window_hours: e.target.value })}
                />
              )}
            </div>
            {d.bonus_metric === "link_clicks" && (
              <p className="mt-3 text-sm text-muted">
                NextBanyan counts one click per person per day, ignores bots and link previews, and holds bonuses with unusual click
                patterns for a human check. Clicks are easy to fake, so where you can confirm sales or bookings, prefer that.
              </p>
            )}
            {d.bonus_metric === "conversions" && (
              <p className="mt-3 text-sm text-muted">You'll enter how many results each page brought; the bonus is decided as soon as it's reached.</p>
            )}
          </Card>
        </div>

        <aside className="flex flex-col gap-4 lg:sticky lg:top-20 lg:self-start">
          <Card>
            <CardHeader title="Your plan" as="h3" />
            <PlanSummary plan={plan} feeBps={feeBps} budgetPaise={budgetPaise} />
            <div className="mt-4 flex flex-col gap-2">
              <Button block loading={save.isPending} onClick={submit}>
                {existing ? "Save draft" : "Save draft"}
              </Button>
              <Button block variant="secondary" onClick={() => setPreview((p) => !p)} disabled={!firstLine}>
                {preview ? "Hide the page owner's offer" : "Preview a page owner's offer →"}
              </Button>
            </div>
            <p className="mt-3 text-xs text-muted">Nothing is sent to pages until you launch from the next screen.</p>
          </Card>
          {preview && firstLine && (
            <Card>
              <OfferPreview
                offer={{
                  title: d.title || "Your campaign",
                  waveName: d.waves[firstLine.wave]?.name,
                  publishFrom: d.waves[firstLine.wave] ? istDayStart(d.waves[firstLine.wave].from) : null,
                  publishUntil: d.waves[firstLine.wave] ? istDayEnd(d.waves[firstLine.wave].until) : null,
                  basePaise: rupeesToPaise(firstLine.base) ?? 0,
                  bonusPaise: noBonus ? 0 : rupeesToPaise(firstLine.bonus) ?? 0,
                  brief: d.brief,
                  deliverables: d.deliverables,
                  bonusCondition: bonusCondition(d.bonus_metric, Number(d.bonus_threshold), Number(d.bonus_window_hours) || 24, d.result_label),
                  paymentTerms: templates.payment_terms,
                  guidelines: [...tpl.guidelines],
                  dosAndDonts: d.dos_and_donts || null,
                }}
                footer={
                  <Button variant="secondary" size="sm" onClick={() => setPreview(false)}>
                    ← Edit campaign
                  </Button>
                }
              />
            </Card>
          )}
        </aside>
      </div>
    </>
  );
}
