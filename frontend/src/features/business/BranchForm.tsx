import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button, SelectField, TextField } from "@/components/ui";
import { useCities, useLocalities } from "@/features/geo/api";
import type { Branch } from "@/lib/types";

import type { BranchInput } from "./api";

const schema = z.object({
  name: z.string().trim().min(1, "Give this branch a name, e.g. the area.").max(120),
  address: z.string().trim().min(3, "Enter the street address.").max(300),
  locality_id: z.string().min(1, "Choose the area this branch is in."),
});

export function BranchForm({
  initial,
  submitLabel,
  loading,
  onSubmit,
  onCancel,
}: {
  initial?: Branch;
  submitLabel: string;
  loading?: boolean;
  onSubmit: (values: BranchInput) => void;
  onCancel?: () => void;
}) {
  const cities = useCities();
  const defaultCity =
    initial?.locality.city_id ?? cities.data?.find((c) => c.name === "Hyderabad")?.id ?? cities.data?.[0]?.id ?? "";
  const [cityId, setCityId] = useState<string>("");
  const effectiveCity = cityId || defaultCity;
  const localities = useLocalities(effectiveCity || null);
  const { register, handleSubmit, formState, setValue } = useForm<BranchInput>({
    resolver: zodResolver(schema),
    defaultValues: { name: initial?.name ?? "", address: initial?.address ?? "", locality_id: initial?.locality.id ?? "" },
  });
  const e = formState.errors;
  const noAreas = localities.isSuccess && localities.data.length === 0;
  return (
    <form noValidate className="flex flex-col gap-4" onSubmit={handleSubmit(onSubmit)}>
      <TextField label="Branch name" placeholder="Chandanagar" error={e.name?.message} {...register("name")} />
      <TextField label="Address" placeholder="Shop 4, Main Road" autoComplete="street-address" error={e.address?.message} {...register("address")} />
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField
          label="City"
          value={effectiveCity}
          onChange={(ev) => {
            setCityId(ev.target.value);
            setValue("locality_id", "");
          }}
        >
          {(cities.data ?? []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Area"
          error={e.locality_id?.message}
          hint={noAreas ? "We don't have areas for this city yet. Contact us to add yours." : undefined}
          {...register("locality_id")}
        >
          <option value="">Choose an area</option>
          {(localities.data ?? []).map((l) => (
            <option key={l.id} value={l.id}>
              {l.name}
            </option>
          ))}
        </SelectField>
      </div>
      <div className="flex gap-2">
        <Button type="submit" loading={loading}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
