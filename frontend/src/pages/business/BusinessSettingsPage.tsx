import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { Navigate } from "react-router";
import { z } from "zod";

import { PinIcon } from "@/components/icons";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  ChipGroup,
  ConfirmDialog,
  Dialog,
  EmptyState,
  PageHeader,
  QueryState,
  StatusBadge,
  TextField,
  useToast,
} from "@/components/ui";
import {
  useAddBranch,
  useAddStaff,
  useMyBusiness,
  useRemoveStaff,
  useStaff,
  useUpdateBranch,
  useUpdateBusiness,
  useUpdateStaff,
} from "@/features/business/api";
import { BranchForm } from "@/features/business/BranchForm";
import { BusinessForm } from "@/features/business/BusinessForm";
import { errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { generatePassword } from "@/lib/random";
import type { Branch, Business, Staff } from "@/lib/types";

export default function BusinessSettingsPage() {
  const business = useMyBusiness();
  return (
    <QueryState query={business}>
      {(data) => (data ? <Settings business={data} /> : <Navigate to="/app/onboarding/business" replace />)}
    </QueryState>
  );
}

function Settings({ business }: { business: Business }) {
  const update = useUpdateBusiness(business.id);
  const toast = useToast();
  return (
    <>
      <PageHeader
        title="Your business"
        description="Details, branches and the staff who redeem codes at checkout."
        action={<StatusBadge status={business.status} />}
      />
      {business.status === "suspended" && (
        <div className="mb-5">
          <Alert tone="warn" title="This business is suspended">
            Offers are paused. Contact the NextBanyan team to reactivate it.
          </Alert>
        </div>
      )}
      <div className="grid gap-5 lg:grid-cols-[1.1fr_1fr]">
        <Card>
          <CardHeader title="Details" />
          <BusinessForm
            initial={business}
            submitLabel="Save details"
            loading={update.isPending}
            onSubmit={(v) =>
              update.mutate(v, { onSuccess: () => toast.success("Saved."), onError: (e) => toast.error(errorMessage(e)) })
            }
          />
        </Card>
        <Branches business={business} />
      </div>
      <StaffSection business={business} />
    </>
  );
}

function Branches({ business }: { business: Business }) {
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Branch | null>(null);
  const add = useAddBranch(business.id);
  const update = useUpdateBranch();
  const toast = useToast();
  return (
    <Card>
      <CardHeader
        title="Branches"
        description="Codes can be redeemed at the branches you pick for each campaign."
        action={
          !adding && (
            <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>
              Add branch
            </Button>
          )
        }
      />
      {adding && (
        <div className="mb-5 rounded-2xl bg-cream p-4">
          <BranchForm
            submitLabel="Add branch"
            loading={add.isPending}
            onCancel={() => setAdding(false)}
            onSubmit={(v) =>
              add.mutate(v, {
                onSuccess: () => {
                  setAdding(false);
                  toast.success("Branch added.");
                },
                onError: (e) => toast.error(errorMessage(e)),
              })
            }
          />
        </div>
      )}
      <ul className="flex flex-col gap-3">
        {business.branches.map((b) => (
          <li key={b.id} className="rounded-2xl border border-line p-4">
            {editing?.id === b.id ? (
              <BranchForm
                initial={b}
                submitLabel="Save branch"
                loading={update.isPending}
                onCancel={() => setEditing(null)}
                onSubmit={(v) =>
                  update.mutate(
                    { id: b.id, ...v },
                    { onSuccess: () => setEditing(null), onError: (e) => toast.error(errorMessage(e)) },
                  )
                }
              />
            ) : (
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-bold">{b.name}</p>
                  <p className="flex items-center gap-1 text-sm text-muted">
                    <PinIcon size={14} className="text-coral" /> {b.locality.name}, {b.locality.city.name}
                  </p>
                  <p className="text-sm text-muted">{b.address}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <Badge tone={b.pricing_plan === "subscription" ? "dark" : "neutral"}>
                      {b.pricing_plan === "subscription" ? "Subscription plan" : "Pay per verified bill"}
                    </Badge>
                    {!b.is_active && <Badge tone="coral">Inactive</Badge>}
                  </div>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="ghost" onClick={() => setEditing(b)}>
                    Edit
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => update.mutate({ id: b.id, is_active: !b.is_active })}
                  >
                    {b.is_active ? "Deactivate" : "Activate"}
                  </Button>
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

const staffSchema = z.object({
  full_name: z.string().trim().min(1, "Enter their name."),
  email: z.string().trim().email("Enter a valid email."),
  password: z.string().min(8, "At least 8 characters."),
  branch_ids: z.array(z.string()).min(1, "Pick at least one branch."),
});
type StaffValues = z.infer<typeof staffSchema>;

function StaffSection({ business }: { business: Business }) {
  const staff = useStaff(business.id);
  const [adding, setAdding] = useState(false);
  const [created, setCreated] = useState<{ email: string; password: string } | null>(null);
  const [editing, setEditing] = useState<Staff | null>(null);
  const [removing, setRemoving] = useState<Staff | null>(null);
  const add = useAddStaff(business.id);
  const remove = useRemoveStaff(business.id);
  const toast = useToast();
  const branchOptions = business.branches.map((b) => ({ value: b.id, label: b.name }));
  const branchName = (id: string) => business.branches.find((b) => b.id === id)?.name ?? "Unknown branch";

  const form = useForm<StaffValues>({
    resolver: zodResolver(staffSchema),
    defaultValues: {
      full_name: "",
      email: "",
      password: generatePassword(),
      branch_ids: business.branches.length === 1 ? [business.branches[0].id] : [],
    },
  });

  return (
    <Card className="mt-5">
      <CardHeader
        title="Staff"
        description="Cashiers can only redeem codes at their branches and see today's redemptions."
        action={
          <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>
            Add staff
          </Button>
        }
      />
      {created && (
        <div className="mb-4">
          <Alert tone="success" title="Staff account created">
            Share these login details with them: <strong>{created.email}</strong> / password{" "}
            <code className="rounded bg-paper px-1.5 py-0.5 font-mono">{created.password}</code>. They can change it after logging in.
          </Alert>
        </div>
      )}
      <QueryState query={staff}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState title="No staff yet" description="Add your cashiers so they can redeem codes on their phones." />
          ) : (
            <ul className="divide-y divide-line">
              {list.map((s) => (
                <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="font-bold">
                      {s.full_name} {!s.is_active && <Badge tone="coral">Disabled</Badge>}
                    </p>
                    <p className="truncate text-sm text-muted">{s.email}</p>
                    <p className="text-xs text-muted">
                      {s.branch_ids.map(branchName).join(", ")} · last login {formatDateTime(s.last_login_at)}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <Button size="sm" variant="ghost" onClick={() => setEditing(s)}>
                      Edit
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setRemoving(s)}>
                      Remove
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>

      <Dialog open={adding} onClose={() => setAdding(false)} title="Add a staff member">
        <form
          noValidate
          className="mt-3 flex flex-col gap-4 text-ink"
          onSubmit={form.handleSubmit((v) =>
            add.mutate(v, {
              onSuccess: () => {
                setCreated({ email: v.email, password: v.password });
                setAdding(false);
                form.reset({ full_name: "", email: "", password: generatePassword(), branch_ids: v.branch_ids });
              },
            }),
          )}
        >
          {add.isError && <Alert tone="error">{errorMessage(add.error)}</Alert>}
          <TextField label="Name" error={form.formState.errors.full_name?.message} {...form.register("full_name")} />
          <TextField label="Email" type="email" error={form.formState.errors.email?.message} {...form.register("email")} />
          <TextField
            label="Temporary password"
            hint="Share it with them in person. They can change it later."
            error={form.formState.errors.password?.message}
            {...form.register("password")}
          />
          <Controller
            control={form.control}
            name="branch_ids"
            render={({ field, fieldState }) => (
              <ChipGroup
                legend="Branches they work at"
                options={branchOptions}
                value={field.value}
                onChange={field.onChange}
                error={fieldState.error?.message}
              />
            )}
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setAdding(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={add.isPending}>
              Create account
            </Button>
          </div>
        </form>
      </Dialog>

      {editing && (
        <EditStaffDialog business={business} staff={editing} onClose={() => setEditing(null)} branchOptions={branchOptions} />
      )}

      <ConfirmDialog
        open={!!removing}
        title={`Remove ${removing?.full_name ?? "staff member"}?`}
        confirmLabel="Remove"
        danger
        loading={remove.isPending}
        onCancel={() => setRemoving(null)}
        onConfirm={() =>
          removing &&
          remove.mutate(removing.id, {
            onSuccess: () => {
              setRemoving(null);
              toast.success("Staff member removed.");
            },
          })
        }
      >
        Their account will be disabled and they won't be able to redeem codes.
      </ConfirmDialog>
    </Card>
  );
}

function EditStaffDialog({
  business,
  staff,
  onClose,
  branchOptions,
}: {
  business: Business;
  staff: Staff;
  onClose: () => void;
  branchOptions: { value: string; label: string }[];
}) {
  const update = useUpdateStaff(business.id);
  const toast = useToast();
  const [branches, setBranches] = useState<string[]>(staff.branch_ids);
  const [password, setPassword] = useState("");
  return (
    <Dialog open onClose={onClose} title={`Edit ${staff.full_name}`}>
      <div className="mt-3 flex flex-col gap-4 text-ink">
        {update.isError && <Alert tone="error">{errorMessage(update.error)}</Alert>}
        <ChipGroup legend="Branches" options={branchOptions} value={branches} onChange={setBranches} />
        <div className="flex items-end gap-2">
          <TextField
            className="flex-1"
            label="New password"
            optional
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            hint="Leave empty to keep their current password."
          />
          <Button variant="secondary" onClick={() => setPassword(generatePassword())}>
            Generate
          </Button>
        </div>
        <div className="flex flex-wrap justify-between gap-2">
          <Button variant="ghost" onClick={() => update.mutate({ id: staff.id, is_active: !staff.is_active }, { onSuccess: onClose })}>
            {staff.is_active ? "Disable account" : "Enable account"}
          </Button>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button
              loading={update.isPending}
              disabled={branches.length === 0 || (password !== "" && password.length < 8)}
              onClick={() =>
                update.mutate(
                  { id: staff.id, branch_ids: branches, ...(password ? { password } : {}) },
                  {
                    onSuccess: () => {
                      toast.success(password ? `Saved. New password: ${password}` : "Saved.");
                      onClose();
                    },
                  },
                )
              }
            >
              Save
            </Button>
          </div>
        </div>
      </div>
    </Dialog>
  );
}
