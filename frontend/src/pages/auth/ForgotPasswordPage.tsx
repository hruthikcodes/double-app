import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";

import { Alert, Button, TextField } from "@/components/ui";
import { forgotPassword } from "@/features/auth/api";
import { errorMessage } from "@/lib/api";

import { AuthLayout } from "./AuthLayout";

const schema = z.object({ email: z.string().trim().email("Enter a valid email address.") });

export default function ForgotPasswordPage() {
  const request = useMutation({ mutationFn: forgotPassword });
  const { register, handleSubmit, formState } = useForm<{ email: string }>({ resolver: zodResolver(schema) });
  return (
    <AuthLayout title="Reset your password" subtitle="Tell us the email you signed up with.">
      {request.isSuccess ? (
        <div className="flex flex-col gap-5">
          <Alert tone="success" title="Request received">
            {request.data.message}
          </Alert>
          <Link to="/login" className="font-semibold text-forest underline underline-offset-4">
            Back to log in
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit((v) => request.mutate(v.email))} className="flex flex-col gap-5" noValidate>
          {request.isError && <Alert tone="error">{errorMessage(request.error)}</Alert>}
          <TextField label="Email" type="email" autoComplete="email" error={formState.errors.email?.message} {...register("email")} />
          <Button type="submit" size="lg" block loading={request.isPending}>
            Send reset link
          </Button>
          <Link to="/login" className="text-center text-sm font-semibold text-forest underline-offset-4 hover:underline">
            Back to log in
          </Link>
        </form>
      )}
    </AuthLayout>
  );
}
