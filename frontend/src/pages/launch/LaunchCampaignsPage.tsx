import { useState } from "react";

import {
  Button,
  ButtonLink,
  Card,
  CardHeader,
  CardList,
  ConfirmDialog,
  EmptyState,
  PageHeader,
  Pager,
  QueryState,
  SearchField,
  Tabs,
  useToast,
} from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useDeleteGroup, useLaunchBase, useLaunchCampaigns, usePageGroups } from "@/features/launch/api";
import { LaunchCampaignRow } from "@/features/launch/LaunchCampaignRow";
import { errorMessage } from "@/lib/api";
import type { LaunchStatus, PageGroup } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

const TABS: { value: LaunchStatus | ""; label: string }[] = [
  { value: "", label: "All" },
  { value: "active", label: "Running" },
  { value: "draft", label: "Drafts" },
  { value: "completed", label: "Completed" },
  { value: "cancelled", label: "Cancelled" },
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
  const isAdmin = useMe().data?.user.role === "admin";
  const base = useLaunchBase();
  const { get, set, page, setPage } = useListParams();
  const q = get("q");
  const status = get("status") as LaunchStatus | "";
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
        <Tabs label="Status" tabs={TABS} value={status} onChange={(value) => set({ status: value })} />
        {isAdmin && (
          <SearchField label="Search launch campaigns" placeholder="Campaign or brand" value={q} onChange={(value) => set({ q: value })} />
        )}
      </div>
      <QueryState query={query}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={status || q ? "Nothing here" : "No launch campaigns yet"}
              description="Plan one: pick an industry, set a budget, and NextBanyan suggests the right mix of pages."
              action={<ButtonLink to={`${base}/new`}>Plan a launch campaign</ButtonLink>}
            />
          ) : (
            <>
              <CardList>
                {data.items.map((c) => (
                  <LaunchCampaignRow key={c.id} campaign={c} base={base} showBusiness={isAdmin} />
                ))}
              </CardList>
              <Pager page={page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {!isAdmin && <SavedGroups />}
    </>
  );
}
