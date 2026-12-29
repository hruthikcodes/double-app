import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";

import {
  Alert,
  Button,
  CardList,
  Dialog,
  EmptyState,
  PageHeader,
  Pager,
  QueryState,
  SearchField,
  SelectField,
  StatusBadge,
  Tabs,
  TextField,
} from "@/components/ui";
import { useAdminBusinesses, useAdminCreateBusiness } from "@/features/admin/api";
import { useCities, useLocalities } from "@/features/geo/api";
import { errorMessage } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { CATEGORIES, type BusinessStatus } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

const TABS: { value: BusinessStatus | ""; label: string }[] = [
  { value: "", label: "All" },
  { value: "active", label: "Active" },
  { value: "suspended", label: "Suspended" },
];

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export default function AdminBusinessesPage() {
  const { get, set, page, setPage } = useListParams();
  const q = get("q");
  const status = get("status") as BusinessStatus | "";
  const [creating, setCreating] = useState(false);
  const query = useAdminBusinesses({ q, status, page });

  return (
    <>
      <PageHeader
        title="Businesses"
        description="Open one to change its details, branches, staff and plan, and to see its campaigns, results and money."
        action={<Button onClick={() => setCreating(true)}>Set up a business</Button>}
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Status" tabs={TABS} value={status} onChange={(value) => set({ status: value })} />
        <SearchField label="Search businesses" placeholder="Name or owner's email" value={q} onChange={(value) => set({ q: value })} />
      </div>
      <QueryState query={query}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState title={q || status ? "No businesses found" : "No businesses yet"} />
          ) : (
            <>
              <CardList>
                {data.items.map((b) => (
                  <li key={b.id}>
                    <Link to={`/admin/businesses/${b.id}`} className="flex flex-wrap items-center gap-3 px-5 py-4 hover:bg-cream">
                      <div className="min-w-0 flex-1">
                        <p className="font-bold">{b.name}</p>
                        <p className="truncate text-sm text-muted">
                          {b.owner_name} · {b.owner_email}
                        </p>
                        <p className="text-xs text-muted">
                          {count(b.branch_count, "branch", "branches")} · {count(b.campaign_count, "campaign", "campaigns")} · joined{" "}
                          {formatDate(b.created_at)}
                        </p>
                      </div>
                      <StatusBadge status={b.status} />
                    </Link>
                  </li>
                ))}
              </CardList>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {creating && <CreateBusinessDialog onClose={() => setCreating(false)} />}
    </>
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
        <p className="mt-2">
          You can now create a managed campaign for{" "}
          <Link to={`/admin/businesses/${create.data.business.id}`} className="font-semibold text-forest underline">
            {create.data.business.name}
          </Link>
          .
        </p>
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
