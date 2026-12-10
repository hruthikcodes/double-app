import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";

import { Button, ChipGroup, SelectField, TextAreaField, TextField } from "@/components/ui";
import { useCities } from "@/features/geo/api";
import { NICHES, PLATFORMS, type InfluencerProfile, type Niche, type Platform } from "@/lib/types";

import { checkHandle, type ProfileInput } from "./api";

const schema = z.object({
  display_name: z.string().trim().min(1, "Enter the name your followers know you by.").max(80),
  handle: z
    .string()
    .trim()
    .transform((v) => v.replace(/^@/, "").toLowerCase())
    .pipe(
      z
        .string()
        .regex(/^[a-z0-9](?:[a-z0-9._]{1,28}[a-z0-9])$/, "3–30 letters, numbers, dots or underscores."),
    ),
  platform: z.enum(["instagram", "youtube", "other"]),
  profile_url: z
    .string()
    .trim()
    .refine((v) => v === "" || /^https?:\/\/\S+$/.test(v), "Enter a full link starting with https://"),
  niches: z.array(z.string()).min(1, "Pick at least one topic.").max(4, "Pick up to 4 topics."),
  follower_count: z
    .string()
    .trim()
    .refine((v) => /^\d[\d,]*$/.test(v), "Enter a whole number, e.g. 24000."),
  bio: z.string().trim().max(1000),
  home_city_id: z.string(),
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
    resolver: zodResolver(schema),
    defaultValues: {
      display_name: initial?.display_name ?? "",
      handle: initial?.handle ?? "",
      platform: initial?.platform ?? "instagram",
      profile_url: initial?.profile_url ?? "",
      niches: initial?.niches ?? [],
      follower_count: initial ? String(initial.follower_count) : "",
      bio: initial?.bio ?? "",
      home_city_id: initial?.home_city?.id ?? "",
    },
  });
  const e = formState.errors;

  async function onHandleBlur(value: string) {
    const v = value.trim().replace(/^@/, "").toLowerCase();
    setHandleNote(null);
    if (!/^[a-z0-9](?:[a-z0-9._]{1,28}[a-z0-9])$/.test(v)) return;
    try {
      const res = await checkHandle(v);
      if (!res.available) setError("handle", { message: "That handle is already on Double." });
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
          follower_count: Number(v.follower_count.replace(/,/g, "")),
          bio: v.bio || null,
          home_city_id: v.home_city_id || null,
        }),
      )}
    >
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
        <SelectField label="Main platform" error={e.platform?.message} {...register("platform")}>
          {PLATFORMS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </SelectField>
        <TextField
          label="Followers"
          inputMode="numeric"
          placeholder="24000"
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
            legend="What do you post about?"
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
      <Button type="submit" loading={loading} className="self-start">
        {submitLabel}
      </Button>
    </form>
  );
}
