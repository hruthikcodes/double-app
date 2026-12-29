import { useState } from "react";
import { Link, useParams } from "react-router";

import {
  Alert,
  BackLink,
  Button,
  Card,
  CardHeader,
  CardList,
  ConfirmDialog,
  EmptyState,
  PageHeader,
  Pager,
  QueryState,
  StatusBadge,
  Tabs,
  useToast,
} from "@/components/ui";
import { useAccount } from "@/features/accounts/api";
import { OpenAccountButton } from "@/features/accounts/OpenAccountButton";
import { ActivityCard } from "@/features/activity/ActivityList";
import { useSetBusinessStatus } from "@/features/admin/api";
import { useBusinessById, useUpdateBusiness } from "@/features/business/api";
import { Branches } from "@/features/business/Branches";
import { BusinessForm } from "@/features/business/BusinessForm";
import { StaffSection } from "@/features/business/StaffSection";
import { useCampaigns } from "@/features/campaigns/api";
import { CampaignRow } from "@/features/campaigns/CampaignRow";
import { useAdminInvoices } from "@/features/invoices/api";
import { InvoiceRow } from "@/features/invoices/InvoiceRow";
import { useLaunchCampaigns } from "@/features/launch/api";
import { LaunchCampaignRow } from "@/features/launch/LaunchCampaignRow";
import { BusinessResults } from "@/features/reports/BusinessResults";
import { BusinessPayments } from "@/features/settlements/BusinessPayments";
import { errorMessage } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { type Business, CATEGORIES } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

const TABS = [
  { value: "", label: "Details" },
  { value: "campaigns", label: "Campaigns" },
  { value: "results", label: "Results" },
  { value: "money", label: "Money" },
  { value: "activity", label: "Activity" },
];

function OwnerCard({ business: b }: { business: Business }) {
  const owner = useAccount(b.owner_user_id);
  return (
    <Card>
      <CardHeader title="Owner" />
      <QueryState query={owner}>
        {(o) => (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="font-bold">
                <Link to={`/admin/users/${o.id}`} className="hover:underline">
                  {o.full_name}
                </Link>
              </p>
              <p className="break-words text-sm text-muted">
                {o.email}
                {o.phone && ` · ${o.phone}`}
              </p>
              <p className="text-xs text-muted">{o.last_login_at ? `Last login ${formatDateTime(o.last_login_at)}` : "Never logged in"}</p>
            </div>
            {o.is_active && <OpenAccountButton userId={o.id} name={o.full_name} size="sm" />}
          </div>
        )}
      </QueryState>
    </Card>
  );
}

function Details({ business: b }: { business: Business }) {
  const update = useUpdateBusiness(b.id);
  const toast = useToast();
  return (
    <div className="flex flex-col gap-5">
      <div className="grid items-start gap-5 lg:grid-cols-[1.1fr_1fr]">
        <Card>
          <CardHeader title="Details" />
          <BusinessForm
            initial={b}
            submitLabel="Save details"
            loading={update.isPending}
            onSubmit={(v) => update.mutate(v, { onSuccess: () => toast.success("Saved."), onError: (e) => toast.error(errorMessage(e)) })}
          />
        </Card>
        <div className="flex flex-col gap-5">
          <OwnerCard business={b} />
          <Branches business={b} forTeam />
        </div>
      </div>
      <StaffSection business={b} forTeam />
    </div>
  );
}

function Campaigns({ businessId }: { businessId: string }) {
  const [page, setPage] = useState(1);
  const [launchPage, setLaunchPage] = useState(1);
  const local = useCampaigns({ businessId, page });
  const launch = useLaunchCampaigns({ businessId, page: launchPage });
  return (
    <div className="flex flex-col gap-5">
      <section>
        <h2 className="mb-2 text-lg font-bold">Local Promotions</h2>
        <QueryState query={local}>
          {(data) =>
            data.items.length === 0 ? (
              <EmptyState title="No local campaigns yet" />
            ) : (
              <>
                <CardList>
                  {data.items.map((c) => (
                    <CampaignRow key={c.id} campaign={c} base="/admin/campaigns" />
                  ))}
                </CardList>
                <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
              </>
            )
          }
        </QueryState>
      </section>
      <section>
        <h2 className="mb-2 text-lg font-bold">Launch Campaigns</h2>
        <QueryState query={launch}>
          {(data) =>
            data.items.length === 0 ? (
              <EmptyState title="No Launch Campaigns yet" />
            ) : (
              <>
                <CardList>
                  {data.items.map((c) => (
                    <LaunchCampaignRow key={c.id} campaign={c} base="/admin/launch" />
                  ))}
                </CardList>
                <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setLaunchPage} />
              </>
            )
          }
        </QueryState>
      </section>
    </div>
  );
}

function Money({ businessId }: { businessId: string }) {
  const [page, setPage] = useState(1);
  const invoices = useAdminInvoices({ businessId, page });
  return (
    <div className="flex flex-col gap-5">
      <Card>
        <CardHeader title="Invoices from NextBanyan" />
        <QueryState query={invoices}>
          {(data) =>
            data.items.length === 0 ? (
              <p className="text-sm text-muted">No invoices yet.</p>
            ) : (
              <>
                <ul className="-mx-5 divide-y divide-line">
                  {data.items.map((inv) => (
                    <InvoiceRow key={inv.id} invoice={inv} />
                  ))}
                </ul>
                <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
              </>
            )
          }
        </QueryState>
      </Card>
      <BusinessPayments businessId={businessId} />
    </div>
  );
}

function SuspendButton({ business: b }: { business: Business }) {
  const [asking, setAsking] = useState(false);
  const setStatus = useSetBusinessStatus(b.id);
  const toast = useToast();
  const suspending = b.status === "active";
  return (
    <>
      <Button variant={suspending ? "danger" : "primary"} onClick={() => setAsking(true)}>
        {suspending ? "Suspend" : "Reactivate"}
      </Button>
      <ConfirmDialog
        open={asking}
        title={`${suspending ? "Suspend" : "Reactivate"} ${b.name}?`}
        confirmLabel={suspending ? "Suspend" : "Reactivate"}
        danger={suspending}
        loading={setStatus.isPending}
        onCancel={() => setAsking(false)}
        onConfirm={() =>
          setStatus.mutate(suspending ? "suspended" : "active", {
            onSuccess: () => toast.success(suspending ? "Business suspended." : "Business reactivated."),
            onError: (e) => toast.error(errorMessage(e)),
            onSettled: () => setAsking(false),
          })
        }
      >
        {suspending
          ? "Its offers stop: customers get no new codes until you reactivate it. Codes they already have, bills and what it owes stay as they are."
          : "Its running campaigns give out codes again right away."}
      </ConfirmDialog>
    </>
  );
}

export default function AdminBusinessPage() {
  const { id = "" } = useParams();
  const business = useBusinessById(id);
  const { get, replace } = useListParams();
  const tab = get("tab");
  return (
    <>
      <BackLink to="/admin/businesses">Businesses</BackLink>
      <QueryState query={business}>
        {(b) => (
          <>
            <PageHeader
              eyebrow={CATEGORIES.find((c) => c.value === b.category)?.label}
              title={
                <>
                  {b.name} <StatusBadge status={b.status} />
                </>
              }
              description={`Joined ${formatDate(b.created_at)}`}
              action={<SuspendButton business={b} />}
            />
            {b.status === "suspended" && (
              <div className="mb-5">
                <Alert tone="warn" title="This business is suspended">
                  Its offers are paused until you reactivate it.
                </Alert>
              </div>
            )}
            <div className="mb-5">
              <Tabs label="About this business" tabs={TABS} value={tab} onChange={(value) => replace({ tab: value })} />
            </div>
            {tab === "campaigns" ? (
              <Campaigns businessId={b.id} />
            ) : tab === "results" ? (
              <BusinessResults scope={{ businessId: b.id }} campaignLink={(c) => `/admin/campaigns/${c}`} />
            ) : tab === "money" ? (
              <Money businessId={b.id} />
            ) : tab === "activity" ? (
              <ActivityCard filters={{ business_id: b.id }} description="Everything about this business, its campaigns, bills and payments." />
            ) : (
              <Details key={b.id} business={b} />
            )}
          </>
        )}
      </QueryState>
    </>
  );
}
