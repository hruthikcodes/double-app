import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button, SelectField, TextAreaField, TextField } from "@/components/ui";
import { CATEGORIES, type Business, type BusinessCategory } from "@/lib/types";

import type { BusinessInput } from "./api";

const CATEGORY_VALUES = CATEGORIES.map((c) => c.value) as [BusinessCategory, ...BusinessCategory[]];

const schema = z.object({
  name: z.string().trim().min(1, "Enter your business name.").max(120),
  category: z.enum(CATEGORY_VALUES),
  description: z.string().trim().max(2000).optional(),
  gstin: z
    .string()
    .trim()
    .toUpperCase()
    .refine((v) => v === "" || /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(v), "GSTIN should look like 36AABCU9603R1ZM.")
    .optional(),
  logo_url: z
    .string()
    .trim()
    .refine((v) => v === "" || /^https?:\/\/\S+$/.test(v), "Enter a full link starting with https://")
    .optional(),
});
type Values = z.infer<typeof schema>;

export function BusinessForm({
  initial,
  submitLabel,
  loading,
  onSubmit,
}: {
  initial?: Business | null;
  submitLabel: string;
  loading?: boolean;
  onSubmit: (values: BusinessInput) => void;
}) {
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: initial?.name ?? "",
      category: initial?.category ?? "cafe",
      description: initial?.description ?? "",
      gstin: initial?.gstin ?? "",
      logo_url: initial?.logo_url ?? "",
    },
  });
  const e = formState.errors;
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={handleSubmit((v) =>
        onSubmit({
          name: v.name,
          category: v.category,
          description: v.description || null,
          gstin: v.gstin || null,
          logo_url: v.logo_url || null,
        }),
      )}
    >
      <TextField label="Business name" placeholder="Café Mocha" error={e.name?.message} {...register("name")} />
      <SelectField
        label="Type of business"
        hint="Brands and agencies run Launch Campaigns across many pages and don't need a branch."
        error={e.category?.message}
        {...register("category")}
      >
        <optgroup label="Local business">
          {CATEGORIES.filter((c) => c.group === "local").map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </optgroup>
        <optgroup label="Brand or agency">
          {CATEGORIES.filter((c) => c.group === "brand").map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </optgroup>
      </SelectField>
      <TextAreaField
        label="Short description"
        optional
        placeholder="What makes your place special?"
        error={e.description?.message}
        {...register("description")}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="GSTIN" optional error={e.gstin?.message} {...register("gstin")} />
        <TextField label="Logo link" optional type="url" placeholder="https://" error={e.logo_url?.message} {...register("logo_url")} />
      </div>
      <Button type="submit" loading={loading} className="self-start">
        {submitLabel}
      </Button>
    </form>
  );
}
