import clsx from "clsx";
import { useState } from "react";
import { Link } from "react-router";

import {
  Badge,
  Button,
  ButtonLink,
  Card,
  CardHeader,
  ConfirmDialog,
  EmptyState,
  inputClasses,
  PageHeader,
  Pager,
  QueryState,
  StatusBadge,
  useToast,
} from "@/components/ui";
import { useMe } from "@/features/auth/api";
import {
  INDUSTRY_LABEL,
  LAUNCH_STATUS_TEXT,
  useDeleteGroup,
  useLaunchBase,
  useLaunchCampaigns,
  usePageGroups,
} from "@/features/launch/api";
import { errorMessage } from "@/lib/api";
import { formatDate, formatINR, formatNumber } from "@/lib/format";
import type { LaunchStatus, PageGroup } from "@/lib/types";

const TABS: { value: LaunchStatus | ""; label: string }[] = [
  { value: "", label: "All" },
  { value: "active", label: "Running" },
  { value: "draft", label: "Drafts" },
  { value: "completed", label: "Completed" },
];

function SavedGroups() {
  const groups = usePageGroups();
  const remove = useDeleteGroup();
  const toast = useToast();
  const [deleting, setDeleting] = useState<PageGroup | null>(null);
  if (!groups.data?.length) return null;
  return (
    <Card className="mt-6">
      <CardHeader
        title="Saved page groups"
        description="Pages you saved after a good campaign. Invite a whole group from any line of a running campaign."
      />
      <ul className="divide-y divide-line">
        {groups.data.map((g) => (
          <li key={g.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="min-w-0">
              <p className="font-bold">{g.name}</p>
              <p className="truncate text-sm text-muted">{g.pages.map((p) => `@${p.handle}`).join(", ")}</p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => setDeleting(g)}>
              Delete
            </Button>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={deleting != null}
        title={`Delete “${deleting?.name}”?`}
        danger
        confirmLabel="Delete group"
        loading={remove.isPending}
        onCancel={() => setDeleting(null)}
        onConfirm={() =>
          deleting &&
          remove.mutate(deleting.id, {
            onSuccess: () => toast.success("Group deleted."),
            onError: (e) => toast.error(errorMessage(e)),
            onSettled: () => setDeleting(null),
          })
        }
      >
        The pages stay on NextBanyan; only your saved list goes.
      </ConfirmDialog>
    </Card>
  );
}

export default function LaunchCampaignsPage() {
  const me = useMe();
  const isAdmin = me.data?.user.role === "admin";
  const base = useLaunchBase();
  const [status, setStatus] = useState<LaunchStatus | "">("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const query = useLaunchCampaigns({ status, q, page });

  return (
    <>
      <PageHeader
        eyebrow="Launch Campaigns"
        title={isAdmin ? "All launch campaigns" : "Launch campaigns"}
        description="One campaign, many pages: meme, movie, college and city pages promote your release at once."
        action={<ButtonLink to={`${base}/new`}>{isAdmin ? "New managed campaign" : "Plan a launch campaign"}</ButtonLink>}
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label="Status" className="flex flex-wrap gap-1 rounded-full bg-paper p-1 ring-1 ring-line">
          {TABS.map((t) => (
            <button
              key={t.label}
              role="tab"
              aria-selected={status === t.value}
              className={clsx(
                "rounded-full px-3.5 py-1.5 text-sm font-semibold",
                status === t.value ? "bg-ink text-cream" : "text-ink hover:bg-mint/60",
              )}
              onClick={() => {
                setStatus(t.value);
                setPage(1);
              }}
            >
              {t.label}
            </button>
          ))}
        </div>
        {isAdmin && (
          <input
            type="search"
            className={clsx(inputClasses, "max-w-xs")}
            placeholder="Search campaign or brand"
            aria-label="Search launch campaigns"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
          />
        )}
      </div>
      <QueryState query={query}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={status ? "Nothing here" : "No launch campaigns yet"}
              description="Plan one: pick an industry, set a budget, and NextBanyan suggests the right mix of pages."
              action={<ButtonLink to={`${base}/new`}>Plan a launch campaign</ButtonLink>}
            />
          ) : (
            <>
              <Card className="p-0">
                <ul className="divide-y divide-line">
                  {data.items.map((c) => (
                    <li key={c.id}>
                      <Link to={`${base}/${c.id}`} className="flex flex-wrap items-center gap-3 px-5 py-4 hover:bg-cream">
                        <div className="min-w-0 flex-1">
                          <p className="font-bold">
                            {c.title} {c.is_managed && <Badge tone="dark">Managed</Badge>}
                          </p>
                          <p className="truncate text-sm text-muted">
                            {isAdmin && `${c.business_name} · `}
                            {INDUSTRY_LABEL[c.industry]} · {formatDate(c.starts_at)} – {formatDate(c.ends_at)}
                          </p>
                          <p className="text-xs text-muted">
                            Cap {formatINR(c.plan_total_paise)} of {formatINR(c.budget_paise)} budget
                          </p>
                        </div>
                        <div className="flex flex-col items-end gap-1 text-right text-xs text-muted">
                          <StatusBadge status={c.status} label={LAUNCH_STATUS_TEXT[c.status]} />
                          <span>
                            {formatNumber(c.pages_committed)} of {formatNumber(c.pages_needed)} pages booked
                          </span>
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              </Card>
              <Pager page={page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {!isAdmin && <SavedGroups />}
    </>
  );
}
