import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { z } from "zod";

import { Alert, Button, TextField } from "@/components/ui";
import { homePath, useLogin, useMe } from "@/features/auth/api";
import { errorMessage } from "@/lib/api";
import { safeNext } from "@/lib/nav";

import { AuthLayout } from "./AuthLayout";

const schema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});
type Values = z.infer<typeof schema>;

export default function LoginPage() {
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const me = useMe();
  const login = useLogin();
  const navigate = useNavigate();
  const { register, handleSubmit, formState } = useForm<Values>({ resolver: zodResolver(schema) });

  if (me.data) return <Navigate to={next ?? homePath(me.data)} replace />;

  const onSubmit = handleSubmit((values) =>
    login.mutate(values, { onSuccess: (data) => navigate(next ?? homePath(data), { replace: true }) }),
  );

  return (
    <AuthLayout
      title="Welcome back"
      subtitle={
        <>
          New to NextBanyan?{" "}
          <Link to="/signup" className="font-semibold text-forest underline underline-offset-4">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="flex flex-col gap-5" noValidate>
        {login.isError && <Alert tone="error">{errorMessage(login.error)}</Alert>}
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
          autoComplete="current-password"
          error={formState.errors.password?.message}
          {...register("password")}
        />
        <Button type="submit" size="lg" block loading={login.isPending}>
          Log in
        </Button>
        <Link to="/forgot-password" className="text-center text-sm font-semibold text-forest underline-offset-4 hover:underline">
          Forgot your password?
        </Link>
      </form>
    </AuthLayout>
  );
}
