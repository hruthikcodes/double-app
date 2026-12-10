import { useState } from "react";

import { Card, EmptyState, PageHeader, Pager, QueryState, SelectField } from "@/components/ui";
import { useAuditLog } from "@/features/admin/api";
import { formatDateTime } from "@/lib/format";

const AREAS = [
  { value: "", label: "Everything" },
  { value: "deal.", label: "Deals" },
  { value: "redemption.", label: "Redemptions" },
  { value: "payout.", label: "Payments to influencers" },
  { value: "invoice.", label: "Invoices" },
  { value: "influencer.", label: "Influencer verification" },
  { value: "campaign.", label: "Campaigns" },
  { value: "business.", label: "Businesses" },
  { value: "branch.", label: "Branches" },
  { value: "settings.", label: "Platform settings" },
  { value: "lead.", label: "Leads" },
  { value: "verification_job.", label: "Verification job" },
];

export default function AdminAuditPage() {
  const [action, setAction] = useState("");
  const [page, setPage] = useState(1);
  const log = useAuditLog({ page, action });
  return (
    <>
      <PageHeader title="Audit log" description="Every state change on deals, redemptions, payments, invoices, verification and settings." />
      <SelectField
        label="Show"
        className="mb-4 max-w-xs"
        value={action}
        onChange={(e) => {
          setAction(e.target.value);
          setPage(1);
        }}
      >
        {AREAS.map((a) => (
          <option key={a.value || "all"} value={a.value}>
            {a.label}
          </option>
        ))}
      </SelectField>
      <Card>
        <QueryState query={log}>
          {(data) =>
            data.items.length === 0 ? (
              <EmptyState title="Nothing recorded yet" />
            ) : (
              <>
                <ul className="-mx-5 divide-y divide-line sm:-mx-6">
                  {data.items.map((e) => (
                    <li key={e.id} className="px-5 py-3 sm:px-6">
                      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                        <p className="font-bold">
                          <code className="rounded bg-cream px-1.5 py-0.5 text-sm">{e.action}</code>
                        </p>
                        <p className="text-sm text-muted">{formatDateTime(e.created_at)}</p>
                      </div>
                      <p className="mt-1 text-sm text-muted">
                        {e.actor_name ? `${e.actor_name} (${e.actor_email})` : "System"} · {e.entity_type.replace(/_/g, " ")}
                        {e.entity_id && <span className="break-all"> {e.entity_id}</span>}
                        {e.ip && ` · ${e.ip}`}
                      </p>
                      {Object.keys(e.data).length > 0 && (
                        <details className="mt-1 text-sm">
                          <summary className="cursor-pointer font-semibold text-forest">Details</summary>
                          <pre tabIndex={0} className="mt-1 overflow-x-auto rounded-xl bg-cream p-3 text-xs">{JSON.stringify(e.data, null, 2)}</pre>
                        </details>
                      )}
                    </li>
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
