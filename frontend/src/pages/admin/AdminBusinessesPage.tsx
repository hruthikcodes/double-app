import { zodResolver } from "@hookform/resolvers/zod";
import clsx from "clsx";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  Dialog,
  EmptyState,
  inputClasses,
  PageHeader,
  Pager,
  QueryState,
  SelectField,
  StatusBadge,
  TextField,
  useToast,
} from "@/components/ui";
import {
  useAdminBusiness,
  useAdminBusinesses,
  useAdminCreateBusiness,
  useSetBusinessStatus,
  useSetPricingPlan,
} from "@/features/admin/api";
import { useCities, useLocalities } from "@/features/geo/api";
import { errorMessage } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { CATEGORIES, type BusinessStatus } from "@/lib/types";

export default function AdminBusinessesPage() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<BusinessStatus | "">("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const query = useAdminBusinesses({ q: q || undefined, status, page });

  return (
    <>
      <PageHeader
        title="Businesses"
        description="Suspend businesses, switch branch pricing plans, or set up a business for a managed campaign."
        action={<Button onClick={() => setCreating(true)}>Set up a business</Button>}
      />
      <div className="mb-4 flex flex-wrap gap-3">
        <input
          type="search"
          className={clsx(inputClasses, "max-w-xs")}
          placeholder="Search name or owner email"
          aria-label="Search businesses"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(1);
          }}
        />
        <select
          className={clsx(inputClasses, "max-w-[12rem]")}
          aria-label="Filter by status"
          value={status}
          onChange={(e) => setStatus(e.target.value as BusinessStatus | "")}
        >
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="suspended">Suspended</option>
        </select>
      </div>
      <div className="grid gap-5 lg:grid-cols-[1.3fr_1fr]">
        <QueryState query={query}>
          {(data) =>
            data.items.length === 0 ? (
              <EmptyState title="No businesses yet" />
            ) : (
              <div>
                <Card className="p-0">
                  <ul className="divide-y divide-line">
                    {data.items.map((b) => (
                      <li key={b.id}>
                        <button
                          type="button"
                          onClick={() => setSelected(b.id)}
                          aria-pressed={selected === b.id}
                          className={clsx("flex w-full flex-wrap items-center gap-3 px-5 py-4 text-left hover:bg-cream", selected === b.id && "bg-mint/50")}
                        >
                          <div className="min-w-0 flex-1">
                            <p className="font-bold">{b.name}</p>
                            <p className="truncate text-sm text-muted">
                              {b.owner_name} · {b.owner_email}
                            </p>
                            <p className="text-xs text-muted">
                              {b.branch_count} branches · {b.campaign_count} campaigns · joined {formatDate(b.created_at)}
                            </p>
                          </div>
                          <StatusBadge status={b.status} />
                        </button>
                      </li>
                    ))}
                  </ul>
                </Card>
                <Pager page={page} pageSize={data.page_size} total={data.total} onChange={setPage} />
              </div>
            )
          }
        </QueryState>
        {selected ? <BusinessDetail id={selected} /> : <EmptyState title="Select a business" description="Its branches and plans appear here." />}
      </div>
      {creating && <CreateBusinessDialog onClose={() => setCreating(false)} />}
    </>
  );
}

function BusinessDetail({ id }: { id: string }) {
  const query = useAdminBusiness(id);
  const setStatus = useSetBusinessStatus();
  const setPlan = useSetPricingPlan();
  const toast = useToast();
  return (
    <QueryState query={query}>
      {(b) => (
        <Card>
          <CardHeader
            title={b.name}
            description={CATEGORIES.find((c) => c.value === b.category)?.label}
            action={
              <Button
                size="sm"
                variant={b.status === "active" ? "danger" : "primary"}
                loading={setStatus.isPending}
                onClick={() =>
                  setStatus.mutate(
                    { id: b.id, status: b.status === "active" ? "suspended" : "active" },
                    { onSuccess: () => toast.success(b.status === "active" ? "Business suspended." : "Business reactivated.") },
                  )
                }
              >
                {b.status === "active" ? "Suspend" : "Reactivate"}
              </Button>
            }
          />
          <h3 className="mb-2 text-sm font-bold">Branches and pricing plans</h3>
          <ul className="flex flex-col gap-3">
            {b.branches.map((br) => (
              <li key={br.id} className="rounded-2xl border border-line p-3">
                <p className="font-semibold">
                  {br.name} {!br.is_active && <Badge tone="coral">Inactive</Badge>}
                </p>
                <p className="text-sm text-muted">
                  {br.locality.name}, {br.locality.city.name}
                </p>
                <label className="mt-2 flex items-center gap-2 text-sm">
                  <span className="font-semibold">Plan</span>
                  <select
                    className={clsx(inputClasses, "py-1.5")}
                    value={br.pricing_plan}
                    onChange={(e) =>
                      setPlan.mutate(
                        { id: br.id, pricing_plan: e.target.value as "per_bill" | "subscription" },
                        { onSuccess: () => toast.success("Plan updated. New bills use it from now on.") },
                      )
                    }
                  >
                    <option value="per_bill">Per verified bill (₹30, capped)</option>
                    <option value="subscription">Monthly subscription (₹0 per bill)</option>
                  </select>
                </label>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </QueryState>
  );
}

const createSchema = z.object({
  owner_name: z.string().trim().min(1, "Enter the owner's name."),
  owner_email: z.string().trim().email("Enter a valid email."),
  owner_phone: z.string().trim().optional(),
  name: z.string().trim().min(1, "Enter the business name."),
  category: z.string(),
  branch_name: z.string().trim().min(1, "Enter a branch name."),
  address: z.string().trim().min(3, "Enter the address."),
  locality_id: z.string().min(1, "Choose an area."),
});
type CreateValues = z.infer<typeof createSchema>;

function CreateBusinessDialog({ onClose }: { onClose: () => void }) {
  const create = useAdminCreateBusiness();
  const cities = useCities();
  const hyderabad = cities.data?.find((c) => c.name === "Hyderabad")?.id;
  const [cityId, setCityId] = useState<string>("");
  const localities = useLocalities(cityId || hyderabad || null);
  const form = useForm<CreateValues>({ resolver: zodResolver(createSchema), defaultValues: { category: "cafe" } });
  const e = form.formState.errors;

  if (create.isSuccess) {
    return (
      <Dialog open onClose={onClose} title="Business created" footer={<Button onClick={onClose}>Done</Button>}>
        <p className="text-ink">
          Share the owner's login: <strong>{create.data.owner_email}</strong> / temporary password{" "}
          <code className="rounded bg-cream px-1.5 py-0.5 font-mono">{create.data.temporary_password}</code>. It is shown only once.
        </p>
        <p className="mt-2">You can now create a managed campaign for {create.data.business.name}.</p>
      </Dialog>
    );
  }
  return (
    <Dialog open onClose={onClose} title="Set up a business">
      <form
        noValidate
        className="mt-3 flex flex-col gap-3 text-ink"
        onSubmit={form.handleSubmit((v) =>
          create.mutate({
            owner_name: v.owner_name,
            owner_email: v.owner_email,
            owner_phone: v.owner_phone || null,
            business: { name: v.name, category: v.category },
            branch: { name: v.branch_name, address: v.address, locality_id: v.locality_id },
          }),
        )}
      >
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <div className="grid gap-3 sm:grid-cols-2">
          <TextField label="Owner name" error={e.owner_name?.message} {...form.register("owner_name")} />
          <TextField label="Owner email" type="email" error={e.owner_email?.message} {...form.register("owner_email")} />
        </div>
        <TextField label="Owner mobile" type="tel" optional {...form.register("owner_phone")} />
        <div className="grid gap-3 sm:grid-cols-2">
          <TextField label="Business name" error={e.name?.message} {...form.register("name")} />
          <SelectField label="Type" {...form.register("category")}>
            {CATEGORIES.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </SelectField>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <TextField label="Branch name" error={e.branch_name?.message} {...form.register("branch_name")} />
          <TextField label="Address" error={e.address?.message} {...form.register("address")} />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <SelectField label="City" value={cityId || hyderabad || ""} onChange={(ev) => setCityId(ev.target.value)}>
            {(cities.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </SelectField>
          <SelectField label="Area" error={e.locality_id?.message} {...form.register("locality_id")}>
            <option value="">Choose an area</option>
            {(localities.data ?? []).map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </SelectField>
        </div>
        <div className="mt-2 flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={create.isPending}>
            Create business
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
