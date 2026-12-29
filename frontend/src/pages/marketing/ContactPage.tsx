import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert, Button, TextAreaField, TextField } from "@/components/ui";
import { MarketingLayout } from "@/components/layout/MarketingLayout";
import { useCreateLead } from "@/features/marketing/api";
import { CheckList } from "@/features/marketing/blocks";
import { ApiError, errorMessage } from "@/lib/api";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

const optional = (max: number) => z.string().trim().max(max).optional();

const schema = z.object({
  name: z.string().trim().min(1, "Tell us your name.").max(120),
  email: z.string().trim().email("Enter a valid email address."),
  phone: z
    .string()
    .trim()
    .refine((v) => v === "" || /^(\+?91)?[6-9]\d{9}$/.test(v.replace(/[\s-]/g, "")), "Enter a 10-digit Indian mobile number.")
    .optional(),
  business_name: optional(120),
  city: optional(80),
  message: optional(2000),
});
type Values = z.infer<typeof schema>;

export default function ContactPage() {
  useDocumentTitle("Run it for me");
  const lead = useCreateLead();
  const form = useForm<Values>({ resolver: zodResolver(schema) });
  const { errors } = form.formState;
  const tooMany = lead.error instanceof ApiError && lead.error.status === 429;

  return (
    <MarketingLayout>
      <section className="mx-auto grid max-w-6xl gap-10 px-5 py-12 sm:py-16 lg:grid-cols-[1fr_1.1fr]">
        <div>
          <p className="text-sm font-bold uppercase tracking-widest text-forest">Managed campaigns</p>
          <h1 className="mt-2 text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">Want us to run it for you?</h1>
          <p className="mt-4 text-lg text-muted">
            Tell us about your business. The NextBanyan team will set up the campaign, choose the right local influencers
            and invite them for you. You still see every verified bill.
          </p>
          <h2 className="mt-8 text-lg font-bold">What happens next</h2>
          <div className="mt-3">
            <CheckList
              items={[
                "We call or email you within one working day.",
                "We agree the offer, budget and commission with you.",
                "We invite influencers whose followers live near your branches.",
                "Your staff redeem codes; you see results as bills are verified.",
              ]}
            />
          </div>
        </div>

        <div className="rounded-[var(--radius-card)] bg-paper p-6 shadow-card ring-1 ring-line sm:p-8">
          {lead.isSuccess ? (
            <div role="status" className="py-8 text-center">
              <p className="text-2xl font-extrabold">Thank you!</p>
              <p className="mt-2 text-muted">{lead.data.message}</p>
            </div>
          ) : (
            <form
              noValidate
              className="flex flex-col gap-4"
              onSubmit={form.handleSubmit((v) =>
                lead.mutate({
                  name: v.name,
                  email: v.email,
                  phone: v.phone ? v.phone.replace(/\D/g, "").slice(-10) : null,
                  business_name: v.business_name || null,
                  city: v.city || null,
                  message: v.message || null,
                }),
              )}
            >
              <h2 className="text-xl font-bold">Tell us about your business</h2>
              {lead.isError && (
                <Alert tone="error">
                  {tooMany ? "You've sent a few requests already. Please try again in an hour." : errorMessage(lead.error)}
                </Alert>
              )}
              <TextField label="Your name" autoComplete="name" error={errors.name?.message} {...form.register("name")} />
              <div className="grid gap-4 sm:grid-cols-2">
                <TextField label="Email" type="email" autoComplete="email" error={errors.email?.message} {...form.register("email")} />
                <TextField
                  label="Mobile"
                  optional
                  type="tel"
                  inputMode="tel"
                  autoComplete="tel"
                  error={errors.phone?.message}
                  {...form.register("phone")}
                />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <TextField label="Business name" optional autoComplete="organization" {...form.register("business_name")} />
                <TextField label="City" optional autoComplete="address-level2" placeholder="e.g. Hyderabad" {...form.register("city")} />
              </div>
              <TextAreaField
                label="What would you like to promote?"
                optional
                rows={4}
                maxLength={2000}
                placeholder="E.g. a new branch in KPHB, weekday lunch offers…"
                {...form.register("message")}
              />
              <Button type="submit" loading={lead.isPending} className="self-start">
                Send
              </Button>
              <p className="text-xs text-muted">We use these details only to contact you about NextBanyan.</p>
            </form>
          )}
        </div>
      </section>
    </MarketingLayout>
  );
}
