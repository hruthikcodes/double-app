import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router";
import { z } from "zod";

import { Alert, Button, ButtonLink, TextField } from "@/components/ui";
import { resetPassword } from "@/features/auth/api";
import { errorMessage } from "@/lib/api";

import { AuthLayout } from "./AuthLayout";

const schema = z
  .object({
    password: z.string().min(8, "Use at least 8 characters.").max(128),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { path: ["confirm"], message: "Passwords don't match." });
type Values = z.infer<typeof schema>;

export default function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const reset = useMutation({ mutationFn: (password: string) => resetPassword(token, password) });
  const { register, handleSubmit, formState } = useForm<Values>({ resolver: zodResolver(schema) });

  if (!token) {
    return (
      <AuthLayout title="Reset link missing">
        <Alert tone="error">This link is incomplete. Ask for a new reset link.</Alert>
        <Link to="/forgot-password" className="mt-5 inline-block font-semibold text-forest underline">
          Request a new link
        </Link>
      </AuthLayout>
    );
  }
  return (
    <AuthLayout title="Choose a new password">
      {reset.isSuccess ? (
        <div className="flex flex-col gap-5">
          <Alert tone="success" title="Password updated">
            You can now log in with your new password.
          </Alert>
          <ButtonLink to="/login" size="lg" block>
            Log in
          </ButtonLink>
        </div>
      ) : (
        <form onSubmit={handleSubmit((v) => reset.mutate(v.password))} className="flex flex-col gap-5" noValidate>
          {reset.isError && <Alert tone="error">{errorMessage(reset.error)}</Alert>}
          <TextField
            label="New password"
            type="password"
            autoComplete="new-password"
            error={formState.errors.password?.message}
            {...register("password")}
          />
          <TextField
            label="Repeat new password"
            type="password"
            autoComplete="new-password"
            error={formState.errors.confirm?.message}
            {...register("confirm")}
          />
          <Button type="submit" size="lg" block loading={reset.isPending}>
            Save new password
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
