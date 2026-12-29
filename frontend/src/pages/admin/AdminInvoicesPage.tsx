import { useState } from "react";
import { useNavigate } from "react-router";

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
  Tabs,
  TextAreaField,
} from "@/components/ui";
import { useBusinessOptions } from "@/features/admin/api";
import { useCampaigns } from "@/features/campaigns/api";
import { useAdminInvoices, useCreateInvoice } from "@/features/invoices/api";
import { InvoiceRow } from "@/features/invoices/InvoiceRow";
import { useLaunchCampaigns } from "@/features/launch/api";
import { errorMessage } from "@/lib/api";
import { formatPeriod, recentPeriods } from "@/lib/format";
import type { InvoiceStatus } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

const STATUSES: { value: InvoiceStatus | ""; label: string }[] = [
  { value: "", label: "All" },
  { value: "draft", label: "Drafts" },
  { value: "issued", label: "Issued" },
  { value: "paid", label: "Paid" },
  { value: "void", label: "Void" },
];

function NewInvoiceDialog({ onClose }: { onClose: () => void }) {
  const [kind, setKind] = useState<"fees" | "launch">("fees");
  const [launchId, setLaunchId] = useState("");
  const launches = useLaunchCampaigns({ page: 1, pageSize: 100 }, kind === "launch");
  const businesses = useBusinessOptions();
  const [businessId, setBusinessId] = useState("");
  const [period, setPeriod] = useState(recentPeriods(2)[1]); // last month by default
  const [campaignId, setCampaignId] = useState("");
  const [notes, setNotes] = useState("");
  const campaigns = useCampaigns({ businessId, page: 1, pageSize: 100 }, !!businessId);
  const create = useCreateInvoice();
  const navigate = useNavigate();
  const missingScope = kind === "fees" && !period && !campaignId;
  const ready = kind === "launch" ? !!launchId : !!businessId && !missingScope;

  return (
    <Dialog open onClose={onClose} title="New invoice">
      <form
        noValidate
        className="mt-2 flex flex-col gap-4 text-ink"
        onSubmit={(e) => {
          e.preventDefault();
          if (!ready) return;
          const note = notes.trim() || null;
          create.mutate(
            kind === "launch"
              ? { launch_campaign_id: launchId, notes: note }
              : { business_id: businessId, period: period || null, campaign_id: campaignId || null, notes: note },
            { onSuccess: (inv) => navigate(`/admin/invoices/${inv.id}`) },
          );
        }}
      >
        <SelectField label="Invoice for" value={kind} onChange={(e) => setKind(e.target.value as "fees" | "launch")}>
          <option value="fees">Local promotions: fee per verified bill</option>
          <option value="launch">Launch campaign: finished work</option>
        </SelectField>
        <p className="text-sm text-muted">
          {kind === "launch"
            ? "Collects verified posts and earned bonuses that aren't on another invoice yet, plus NextBanyan's fee on them."
            : "Collects verified bills' NextBanyan fees that aren't on another invoice yet."}{" "}
          It starts as a draft; issuing it assigns the next number.
        </p>
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        {kind === "launch" ? (
          <SelectField label="Launch campaign" value={launchId} onChange={(e) => setLaunchId(e.target.value)}>
            <option value="">Choose a campaign…</option>
            {launches.data?.items
              .filter((c) => c.status !== "draft")
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title} · {c.business_name}
                </option>
              ))}
          </SelectField>
        ) : (
          <>
            <SelectField
              label="Business"
              value={businessId}
              onChange={(e) => {
                setBusinessId(e.target.value);
                setCampaignId("");
              }}
            >
              <option value="">Choose a business…</option>
              {businesses.data?.items.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </SelectField>
            <SelectField label="Bills verified in" value={period} onChange={(e) => setPeriod(e.target.value)}>
              <option value="">Any month</option>
              {recentPeriods(12).map((p) => (
                <option key={p} value={p}>
                  {formatPeriod(p)}
                </option>
              ))}
            </SelectField>
            <SelectField
              label="Campaign"
              optional
              value={campaignId}
              disabled={!businessId}
              onChange={(e) => setCampaignId(e.target.value)}
            >
              <option value="">All campaigns</option>
              {campaigns.data?.items.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </SelectField>
          </>
        )}
        {missingScope && <p className="-mt-2 text-sm text-danger">Choose a month, a campaign, or both.</p>}
        <TextAreaField label="Note on the invoice" optional maxLength={1000} value={notes} onChange={(e) => setNotes(e.target.value)} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={create.isPending} disabled={!ready}>
            Create draft
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export default function AdminInvoicesPage() {
  const { get, set, page, setPage } = useListParams();
  const q = get("q");
  const status = get("status") as InvoiceStatus | "";
  const [creating, setCreating] = useState(false);
  const invoices = useAdminInvoices({ page, q, status });
  return (
    <>
      <PageHeader
        title="Invoices"
        description="Local promotions: per-bill fees, by month or campaign. Mark them paid when the money arrives. Launch campaigns: finished work, paid from the payments recorded on the campaign."
        action={<Button onClick={() => setCreating(true)}>New invoice</Button>}
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Status" tabs={STATUSES} value={status} onChange={(value) => set({ status: value })} />
        <SearchField label="Search invoices" placeholder="Number or business" value={q} onChange={(value) => set({ q: value })} />
      </div>
      <QueryState query={invoices}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={q || status ? "No invoices found" : "No invoices yet"}
              description={q || status ? undefined : "Create one from a business's verified bills or a launch campaign's finished work."}
            />
          ) : (
            <>
              <CardList>
                {data.items.map((inv) => (
                  <InvoiceRow key={inv.id} invoice={inv} />
                ))}
              </CardList>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {creating && <NewInvoiceDialog onClose={() => setCreating(false)} />}
    </>
  );
}
