import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router";
import { z } from "zod";

import { Alert, Badge, Button, Card, CardHeader, PageHeader, TextField, useToast } from "@/components/ui";
import { useChangePassword, useLogout, useMe, useUpdateAccount } from "@/features/auth/api";
import { UpdatesCard } from "@/features/auth/UpdatesCard";
import { errorMessage } from "@/lib/api";
import { ROLE_LABEL } from "@/lib/types";

const profileSchema = z.object({
  full_name: z.string().trim().min(1, "Enter your name.").max(120),
  phone: z
    .string()
    .trim()
    .refine((v) => v === "" || /^(\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}$/.test(v), "Enter a 10-digit Indian mobile number."),
});
const passwordSchema = z
  .object({
    current_password: z.string().min(1, "Enter your current password."),
    new_password: z.string().min(8, "Use at least 8 characters.").max(128),
    confirm: z.string(),
  })
  .refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "Passwords don't match." });

export default function AccountPage() {
  const me = useMe();
  const toast = useToast();
  const navigate = useNavigate();
  const update = useUpdateAccount();
  const logout = useLogout();
  const user = me.data!.user;
  const opened = !!me.data!.opened_by;

  const profile = useForm<z.infer<typeof profileSchema>>({
    resolver: zodResolver(profileSchema),
    values: { full_name: user.full_name, phone: user.phone ?? "" },
  });

  return (
    <>
      <PageHeader title="Your account" description={user.email} action={<Badge tone="green">{ROLE_LABEL[user.role]}</Badge>} />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader title="Details" />
          <form
            className="flex flex-col gap-4"
            noValidate
            onSubmit={profile.handleSubmit((v) =>
              update.mutate(
                { full_name: v.full_name, phone: v.phone || null },
                { onSuccess: () => toast.success("Details saved."), onError: (e) => toast.error(errorMessage(e)) },
              ),
            )}
          >
            <TextField label="Name" autoComplete="name" error={profile.formState.errors.full_name?.message} {...profile.register("full_name")} />
            <TextField label="Mobile number" type="tel" optional error={profile.formState.errors.phone?.message} {...profile.register("phone")} />
            <Button type="submit" loading={update.isPending} className="self-start">
              Save details
            </Button>
          </form>
        </Card>
        {opened ? (
          <Card>
            <CardHeader title="Only they can change this" />
            <p className="text-muted">
              Their password, and the email address and WhatsApp number they get updates on. To help with a forgotten password, go back to admin
              and create a password link on their account page.
            </p>
          </Card>
        ) : (
          <>
            <UpdatesCard />
            <PasswordCard />
          </>
        )}
      </div>
      {!opened && (
        <Button
          variant="secondary"
          className="mt-6"
          onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) })}
        >
          Log out
        </Button>
      )}
    </>
  );
}

function PasswordCard() {
  const change = useChangePassword();
  const toast = useToast();
  const password = useForm<z.infer<typeof passwordSchema>>({ resolver: zodResolver(passwordSchema) });
  return (
    <Card>
      <CardHeader title="Change password" description="Other devices will be signed out." />
      <form
        className="flex flex-col gap-4"
        noValidate
        onSubmit={password.handleSubmit((v) =>
          change.mutate(
            { current_password: v.current_password, new_password: v.new_password },
            {
              onSuccess: () => {
                password.reset();
                toast.success("Password changed.");
              },
            },
          ),
        )}
      >
        {change.isError && <Alert tone="error">{errorMessage(change.error)}</Alert>}
        <TextField
          label="Current password"
          type="password"
          autoComplete="current-password"
          error={password.formState.errors.current_password?.message}
          {...password.register("current_password")}
        />
        <TextField
          label="New password"
          type="password"
          autoComplete="new-password"
          error={password.formState.errors.new_password?.message}
          {...password.register("new_password")}
        />
        <TextField
          label="Repeat new password"
          type="password"
          autoComplete="new-password"
          error={password.formState.errors.confirm?.message}
          {...password.register("confirm")}
        />
        <Button type="submit" loading={change.isPending} className="self-start">
          Update password
        </Button>
      </form>
    </Card>
  );
}
