import { useState } from "react";

import { Button, Card, EmptyState, PageHeader, Pager, QueryState, SelectField, StatusBadge, TextAreaField, useToast } from "@/components/ui";
import { useLeads, useUpdateLead } from "@/features/admin/api";
import { errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Lead, LeadStatus } from "@/lib/types";

const FILTERS: { value: LeadStatus | ""; label: string }[] = [
  { value: "new", label: "New" },
  { value: "contacted", label: "Contacted" },
  { value: "closed", label: "Closed" },
  { value: "", label: "All" },
];

function LeadCard({ lead }: { lead: Lead }) {
  const update = useUpdateLead();
  const toast = useToast();
  const [status, setStatus] = useState<LeadStatus>(lead.status);
  const [notes, setNotes] = useState(lead.notes ?? "");
  const dirty = status !== lead.status || notes.trim() !== (lead.notes ?? "");
  return (
    <li className="px-5 py-4 sm:px-6">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-bold">
            {lead.business_name || lead.name} {lead.business_name && <span className="font-normal text-muted">· {lead.name}</span>}
          </p>
          <p className="text-sm text-muted">
            <a href={`mailto:${lead.email}`} className="font-semibold text-forest hover:underline">
              {lead.email}
            </a>
            {lead.phone && (
              <>
                {" · "}
                <a href={`tel:${lead.phone}`} className="font-semibold text-forest hover:underline">
                  {lead.phone}
                </a>
              </>
            )}
            {lead.city && ` · ${lead.city}`} · {formatDateTime(lead.created_at)}
          </p>
        </div>
        <StatusBadge status={lead.status === "new" ? "pending" : lead.status === "contacted" ? "issued" : "completed"} label={lead.status} />
      </div>
      {lead.message && <p className="mt-2 whitespace-pre-line rounded-2xl bg-cream px-4 py-3 text-sm">{lead.message}</p>}
      <form
        className="mt-3 grid gap-3 sm:grid-cols-[12rem_1fr_auto] sm:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          update.mutate(
            { id: lead.id, status, notes: notes.trim() || null },
            { onSuccess: () => toast.success("Lead updated."), onError: (err) => toast.error(errorMessage(err)) },
          );
        }}
      >
        <SelectField label="Status" value={status} onChange={(e) => setStatus(e.target.value as LeadStatus)}>
          <option value="new">New</option>
          <option value="contacted">Contacted</option>
          <option value="closed">Closed</option>
        </SelectField>
        <TextAreaField label="Notes" optional rows={1} maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />
        <Button type="submit" size="sm" variant="secondary" loading={update.isPending} disabled={!dirty}>
          Save
        </Button>
      </form>
    </li>
  );
}

export default function AdminLeadsPage() {
  const [status, setStatus] = useState<LeadStatus | "">("new");
  const [page, setPage] = useState(1);
  const leads = useLeads({ page, status });
  return (
    <>
      <PageHeader title="Leads" description="Businesses that asked NextBanyan to run a campaign for them, from the contact form." />
      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by status">
        {FILTERS.map((f) => (
          <Button
            key={f.value || "all"}
            size="sm"
            variant={status === f.value ? "primary" : "secondary"}
            aria-pressed={status === f.value}
            onClick={() => {
              setStatus(f.value);
              setPage(1);
            }}
          >
            {f.label}
          </Button>
        ))}
      </div>
      <Card>
        <QueryState query={leads}>
          {(data) =>
            data.items.length === 0 ? (
              <EmptyState title="No leads here" description="Enquiries from the “Want us to run it for you?” form appear here." />
            ) : (
              <>
                <ul className="-mx-5 divide-y divide-line sm:-mx-6">
                  {data.items.map((l) => (
                    <LeadCard key={`${l.id}:${l.status}:${l.notes ?? ""}`} lead={l} />
                  ))}
                </ul>
                <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
              </>
            )
          }
        </QueryState>
      </Card>
    </>
  );
}
