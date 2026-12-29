import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { Button, ChipGroup, SelectField, TextAreaField, TextField } from "@/components/ui";
import { useCities } from "@/features/geo/api";
import { paiseToRupeesInput, rupeesToPaise } from "@/lib/format";
import {
  ACCOUNT_TYPES,
  CONTENT_RATINGS,
  LANGUAGES,
  NICHES,
  PLATFORMS,
  type AccountType,
  type ContentRating,
  type InfluencerProfile,
  type Language,
  type Niche,
  type Platform,
} from "@/lib/types";

import { checkHandle, type ProfileInput } from "./api";

const wholeOrBlank = z
  .string()
  .trim()
  .refine((v) => v === "" || /^\d[\d,]*$/.test(v), "Enter a whole number, e.g. 40000.");
const rupeesOrBlank = z
  .string()
  .trim()
  .refine((v) => v === "" || rupeesToPaise(v) != null, "Enter an amount in rupees, e.g. 3500.");
const toNumber = (v: string) => (v.trim() === "" ? null : Number(v.replace(/,/g, "")));
const toPaise = (v: string) => (v.trim() === "" ? null : rupeesToPaise(v));

const HANDLE = /^[a-z0-9_][a-z0-9._]{1,28}[a-z0-9_]$/; // as on Instagram

const schema = z.object({
  display_name: z.string().trim().min(1, "Enter the name people know you by.").max(80),
  handle: z
    .string()
    .trim()
    .transform((v) => v.replace(/^@/, "").toLowerCase())
    .pipe(z.string().regex(HANDLE, "3–30 letters, numbers, dots or underscores.")),
  platform: z.enum(["instagram", "youtube", "other"]),
  profile_url: z
    .string()
    .trim()
    .refine((v) => v === "" || /^https?:\/\/\S+$/.test(v), "Enter a full link starting with https://"),
  niches: z.array(z.string()).min(1, "Pick at least one topic.").max(4, "Pick up to 4 topics."),
  follower_count: wholeOrBlank,
  bio: z.string().trim().max(1000),
  home_city_id: z.string(),
  account_type: z.enum(ACCOUNT_TYPES.map((a) => a.value) as [AccountType, ...AccountType[]]),
  languages: z.array(z.string()).max(5, "Pick up to 5 languages."),
  content_rating: z.enum(["family", "general", "mature"]),
  median_reach: wholeOrBlank,
  avg_shares: wholeOrBlank,
  rate_post: rupeesOrBlank,
  rate_story: rupeesOrBlank,
  rate_reel: rupeesOrBlank,
  payout_upi: z
    .string()
    .trim()
    .refine((v) => v === "" || /^[a-z0-9][a-z0-9._-]{1,255}@[a-z][a-z0-9]{1,63}$/i.test(v), "Enter a UPI ID like name@okaxis."),
});
const fullSchema = schema.superRefine((v, ctx) => {
  if (v.account_type !== "designer" && v.follower_count === "") {
    ctx.addIssue({ code: "custom", path: ["follower_count"], message: "Enter a whole number, e.g. 24000." });
  }
});
type FormIn = z.input<typeof schema>;
type FormOut = z.output<typeof schema>;

export function ProfileForm({
  initial,
  submitLabel,
  loading,
  onSubmit,
}: {
  initial?: InfluencerProfile | null;
  submitLabel: string;
  loading?: boolean;
  onSubmit: (values: ProfileInput) => void;
}) {
  const cities = useCities();
  const [handleNote, setHandleNote] = useState<string | null>(null);
  const { register, handleSubmit, control, formState, setError } = useForm<FormIn, unknown, FormOut>({
    resolver: zodResolver(fullSchema),
    defaultValues: {
      display_name: initial?.display_name ?? "",
      handle: initial?.handle ?? "",
      platform: initial?.platform ?? "instagram",
      profile_url: initial?.profile_url ?? "",
      niches: initial?.niches ?? [],
      follower_count: initial ? String(initial.follower_count) : "",
      bio: initial?.bio ?? "",
      home_city_id: initial?.home_city?.id ?? "",
      account_type: initial?.account_type ?? "influencer",
      languages: initial?.languages ?? [],
      content_rating: initial?.content_rating ?? "general",
      median_reach: initial?.median_reach != null ? String(initial.median_reach) : "",
      avg_shares: initial?.avg_shares != null ? String(initial.avg_shares) : "",
      rate_post: paiseToRupeesInput(initial?.rate_post_paise),
      rate_story: paiseToRupeesInput(initial?.rate_story_paise),
      rate_reel: paiseToRupeesInput(initial?.rate_reel_paise),
      payout_upi: initial?.payout_upi ?? "",
    },
  });
  const accountType = useWatch({ control, name: "account_type" });
  const kind = ACCOUNT_TYPES.find((a) => a.value === accountType);
  const isDesigner = accountType === "designer";
  const e = formState.errors;

  async function onHandleBlur(value: string) {
    const v = value.trim().replace(/^@/, "").toLowerCase();
    setHandleNote(null);
    if (!HANDLE.test(v)) return;
    try {
      const res = await checkHandle(v);
      if (!res.available) setError("handle", { message: "That handle is already on NextBanyan." });
      else setHandleNote(`@${res.handle} is available.`);
    } catch {
      /* ignore: the server re-checks on save */
    }
  }

  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={handleSubmit((v) =>
        onSubmit({
          display_name: v.display_name,
          handle: v.handle,
          platform: v.platform as Platform,
          profile_url: v.profile_url || null,
          niches: v.niches as Niche[],
          follower_count: toNumber(v.follower_count) ?? 0,
          bio: v.bio || null,
          home_city_id: v.home_city_id || null,
          account_type: v.account_type,
          languages: v.languages as Language[],
          content_rating: v.content_rating as ContentRating,
          median_reach: toNumber(v.median_reach),
          avg_shares: toNumber(v.avg_shares),
          rate_post_paise: toPaise(v.rate_post),
          rate_story_paise: toPaise(v.rate_story),
          rate_reel_paise: toPaise(v.rate_reel),
          payout_upi: v.payout_upi.trim() ? v.payout_upi.trim().toLowerCase() : null,
        }),
      )}
    >
      <SelectField
        label="What kind of account is this?"
        hint={kind ? `Brands book ${kind.label.toLowerCase()}s for: ${kind.promotes.toLowerCase()}.` : undefined}
        error={e.account_type?.message}
        {...register("account_type")}
      >
        {ACCOUNT_TYPES.map((a) => (
          <option key={a.value} value={a.value}>
            {a.label}
          </option>
        ))}
      </SelectField>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Display name" error={e.display_name?.message} {...register("display_name")} />
        <TextField
          label="Handle"
          prefix="@"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          hint={handleNote ?? "Used in your offer links and public profile."}
          error={e.handle?.message}
          {...register("handle", { onBlur: (ev) => void onHandleBlur(ev.target.value) })}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField label={isDesigner ? "Where you show your work" : "Main platform"} error={e.platform?.message} {...register("platform")}>
          {PLATFORMS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </SelectField>
        <TextField
          label="Followers"
          optional={isDesigner}
          inputMode="numeric"
          placeholder={isDesigner ? "0" : "24000"}
          readOnly={!!initial?.instagram.username}
          hint={initial?.instagram.username ? "Comes from Instagram once a day." : undefined}
          error={e.follower_count?.message}
          {...register("follower_count")}
        />
      </div>
      <TextField label="Profile link" type="url" placeholder="https://instagram.com/you" optional error={e.profile_url?.message} {...register("profile_url")} />
      <Controller
        control={control}
        name="niches"
        render={({ field, fieldState }) => (
          <ChipGroup
            legend={isDesigner ? "What are your memes about?" : "What do you post about?"}
            options={NICHES}
            value={field.value as Niche[]}
            onChange={field.onChange}
            error={fieldState.error?.message}
          />
        )}
      />
      <SelectField label="Home city" optional {...register("home_city_id")}>
        <option value="">Choose a city</option>
        {(cities.data ?? []).map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </SelectField>
      <TextAreaField label="Short bio" optional error={e.bio?.message} {...register("bio")} />

      <fieldset className="mt-2 flex flex-col gap-4 rounded-2xl bg-cream p-4">
        <legend className="sr-only">Launch Campaigns</legend>
        <div>
          <p className="font-bold">For Launch Campaigns</p>
          <p className="text-sm text-muted">
            {isDesigner
              ? "Brands use these to pick designers. You make the meme; the brand approves it, pays your fee, and its pages post it."
              : "Brands booking many pages at once use these to pick and price pages. Reach and shares are checked against your post insights after each campaign."}
          </p>
        </div>
        <Controller
          control={control}
          name="languages"
          render={({ field, fieldState }) => (
            <ChipGroup
              legend={isDesigner ? "Languages you write memes in" : "Languages you post in"}
              options={LANGUAGES}
              value={field.value as Language[]}
              onChange={field.onChange}
              error={fieldState.error?.message}
            />
          )}
        />
        <SelectField label="Your humour and tone" error={e.content_rating?.message} {...register("content_rating")}>
          {CONTENT_RATINGS.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}: {r.hint.toLowerCase()}
            </option>
          ))}
        </SelectField>
        {!isDesigner && (
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField
              label="Median reach of recent posts"
              optional
              inputMode="numeric"
              placeholder="40000"
              hint="From Instagram insights: the middle of your last 10 posts."
              error={e.median_reach?.message}
              {...register("median_reach")}
            />
            <TextField
              label="Average shares per post"
              optional
              inputMode="numeric"
              placeholder="600"
              error={e.avg_shares?.message}
              {...register("avg_shares")}
            />
          </div>
        )}
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField
            label={isDesigner ? "Your price per design" : "Your rate: post or meme"}
            optional
            prefix="₹"
            inputMode="decimal"
            placeholder={isDesigner ? "500" : "3000"}
            error={e.rate_post?.message}
            {...register("rate_post")}
          />
          {!isDesigner && (
            <>
              <TextField label="Story" optional prefix="₹" inputMode="decimal" placeholder="1200" error={e.rate_story?.message} {...register("rate_story")} />
              <TextField label="Reel" optional prefix="₹" inputMode="decimal" placeholder="5000" error={e.rate_reel?.message} {...register("rate_reel")} />
            </>
          )}
        </div>
        <TextField
          label="UPI ID for payments"
          optional
          autoCapitalize="none"
          placeholder="yourname@okaxis"
          hint={
            isDesigner
              ? "NextBanyan pays your fee within 48 hours of the brand approving your design. Only the NextBanyan team sees this."
              : "NextBanyan pays your base fee within 48 hours of verifying your post. Only the NextBanyan team sees this."
          }
          error={e.payout_upi?.message}
          {...register("payout_upi")}
        />
      </fieldset>
      <Button type="submit" loading={loading} className="self-start">
        {submitLabel}
      </Button>
    </form>
  );
}
