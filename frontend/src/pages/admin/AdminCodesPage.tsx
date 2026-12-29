import { useState } from "react";
import { Link } from "react-router";

import {
  Badge,
  Button,
  CardList,
  EmptyState,
  PageHeader,
  Pager,
  QueryState,
  ReasonDialog,
  SearchField,
  Tabs,
  type Tone,
  useToast,
} from "@/components/ui";
import { useCancelCode, useCodes } from "@/features/redeem/api";
import { formatDateTime, formatINR } from "@/lib/format";
import type { CodeStatus, OfferCode } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

const STATUS: Record<CodeStatus, { label: string; tone: Tone }> = {
  issued: { label: "Not used yet", tone: "lime" },
  redeemed: { label: "Used", tone: "green" },
  expired: { label: "Expired", tone: "neutral" },
  void: { label: "Cancelled", tone: "neutral" },
};
const TABS: { value: CodeStatus | ""; label: string }[] = [
  { value: "", label: "All" },
  ...(Object.keys(STATUS) as CodeStatus[]).map((value) => ({ value, label: STATUS[value].label })),
];

function CancelDialog({ code, onClose }: { code: OfferCode; onClose: () => void }) {
  const cancel = useCancelCode();
  const toast = useToast();
  return (
    <ReasonDialog
      title={`Cancel code ${code.code}?`}
      submitLabel="Cancel code"
      hint="Only the NextBanyan team sees it."
      loading={cancel.isPending}
      error={cancel.error}
      onClose={onClose}
      onSubmit={(reason) =>
        cancel.mutate(
          { id: code.id, reason },
          {
            onSuccess: () => {
              toast.success("Code cancelled.");
              onClose();
            },
          },
        )
      }
    >
      The customer can't use it any more. This can't be undone, but they can get a new code while the offer runs.
    </ReasonDialog>
  );
}

function CodeRow({ code: c, onCancel }: { code: OfferCode; onCancel: () => void }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
      <div className="min-w-0 flex-1 basis-60">
        <p className="font-mono text-lg font-bold">{c.code}</p>
        <p className="text-sm text-muted">
          <Link to={`/app/deals/${c.deal_id}`} className="font-semibold text-forest hover:underline">
            @{c.influencer_handle}
          </Link>{" "}
          in{" "}
          <Link to={`/admin/campaigns/${c.campaign_id}`} className="font-semibold text-forest hover:underline">
            {c.campaign_title}
          </Link>{" "}
          · {c.business_name}
        </p>
        <p className="text-xs text-muted">
          Given out {formatDateTime(c.issued_at)}
          {c.redeemed_at ? ` · used ${formatDateTime(c.redeemed_at)}` : c.status !== "void" && ` · valid until ${formatDateTime(c.expires_at)}`}
        </p>
      </div>
      <div className="flex items-center gap-3">
        {c.bill_amount_paise !== null && (
          <Link to={`/admin/bills?q=${c.code}`} className="font-semibold text-forest underline">
            {formatINR(c.bill_amount_paise)} bill
          </Link>
        )}
        <Badge tone={STATUS[c.status].tone}>{STATUS[c.status].label}</Badge>
        {c.status === "issued" && (
          <Button size="sm" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </li>
  );
}

export default function AdminCodesPage() {
  const { get, set, page, setPage } = useListParams();
  const q = get("q");
  const status = get("status") as CodeStatus | "";
  const codes = useCodes({ q, status, page });
  const [cancelling, setCancelling] = useState<OfferCode | null>(null);

  return (
    <>
      <PageHeader title="Codes" description="Every code customers got from a creator's offer link, and what became of it." />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Status" tabs={TABS} value={status} onChange={(value) => set({ status: value })} />
        <SearchField label="Search codes" placeholder="Code, business or @creator" value={q} onChange={(value) => set({ q: value })} />
      </div>
      <QueryState query={codes}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={q || status ? "No codes found" : "No codes yet"}
              description={q || status ? undefined : "A code shows up here when a customer taps a creator's offer link."}
            />
          ) : (
            <>
              <CardList>
                {data.items.map((c) => (
                  <CodeRow key={c.id} code={c} onCancel={() => setCancelling(c)} />
                ))}
              </CardList>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {cancelling && <CancelDialog code={cancelling} onClose={() => setCancelling(null)} />}
    </>
  );
}
