import { zodResolver } from "@hookform/resolvers/zod";
import clsx from "clsx";
import { useForm } from "react-hook-form";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { z } from "zod";

import { Alert, Button, TextField } from "@/components/ui";
import { homePath, useMe, useSignup } from "@/features/auth/api";
import { errorMessage } from "@/lib/api";

import { AuthLayout } from "./AuthLayout";

const schema = z.object({
  full_name: z.string().trim().min(1, "Enter your name.").max(120),
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(8, "Use at least 8 characters.").max(128),
  phone: z
    .string()
    .trim()
    .refine((v) => v === "" || /^(\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}$/.test(v), "Enter a 10-digit Indian mobile number.")
    .optional(),
});
type Values = z.infer<typeof schema>;
type Kind = "business_owner" | "influencer";

export default function SignupPage() {
  const [params, setParams] = useSearchParams();
  const role: Kind = params.get("as") === "influencer" ? "influencer" : "business_owner";
  const me = useMe();
  const signup = useSignup();
  const navigate = useNavigate();
  const { register, handleSubmit, formState } = useForm<Values>({ resolver: zodResolver(schema) });

  if (me.data) return <Navigate to={homePath(me.data)} replace />;

  const onSubmit = handleSubmit(({ phone, ...values }) =>
    signup.mutate(
      { ...values, role, ...(phone ? { phone } : {}) },
      { onSuccess: (data) => navigate(homePath(data), { replace: true }) },
    ),
  );

  const options: { value: Kind; title: string; text: string }[] = [
    { value: "business_owner", title: "I'm a business or brand", text: "Café, shop, studio, brand or agency" },
    { value: "influencer", title: "I'm a creator or page", text: "Influencer, meme, movie, city or college page" },
  ];

  return (
    <AuthLayout
      title="Create your account"
      subtitle={
        <>
          Already on NextBanyan?{" "}
          <Link to="/login" className="font-semibold text-forest underline underline-offset-4">
            Log in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="flex flex-col gap-5" noValidate>
        <fieldset>
          <legend className="mb-2 text-sm font-semibold">I'm signing up as</legend>
          <div className="grid grid-cols-2 gap-3">
            {options.map((opt) => (
              <label
                key={opt.value}
                className={clsx(
                  "cursor-pointer rounded-2xl border-2 p-3.5 transition-colors",
                  "has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-forest",
                  role === opt.value ? "border-ink bg-lime-soft" : "border-line bg-paper hover:bg-mint/50",
                )}
              >
                <input
                  type="radio"
                  name="role"
                  className="sr-only"
                  checked={role === opt.value}
                  onChange={() => setParams({ as: opt.value === "influencer" ? "influencer" : "business" }, { replace: true })}
                />
                <span className="block font-bold">{opt.title}</span>
                <span className="block text-xs text-muted">{opt.text}</span>
              </label>
            ))}
          </div>
        </fieldset>
        {signup.isError && <Alert tone="error">{errorMessage(signup.error)}</Alert>}
        <TextField label="Your name" autoComplete="name" error={formState.errors.full_name?.message} {...register("full_name")} />
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          inputMode="email"
          error={formState.errors.email?.message}
          {...register("email")}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="new-password"
          hint="At least 8 characters."
          error={formState.errors.password?.message}
          {...register("password")}
        />
        <TextField
          label="Mobile number"
          type="tel"
          autoComplete="tel"
          inputMode="tel"
          optional
          error={formState.errors.phone?.message}
          {...register("phone")}
        />
        <Button type="submit" size="lg" block loading={signup.isPending}>
          Create account
        </Button>
      </form>
    </AuthLayout>
  );
}
