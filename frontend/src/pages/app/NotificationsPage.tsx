import clsx from "clsx";
import { useState } from "react";
import { useNavigate } from "react-router";

import { Button, Card, EmptyState, PageHeader, Pager, QueryState } from "@/components/ui";
import { ConfirmEmailNotice } from "@/features/auth/UpdatesCard";
import { useMarkRead, useNotifications } from "@/features/notifications/api";
import { formatDateTime } from "@/lib/format";
import type { Notification } from "@/lib/types";

export default function NotificationsPage() {
  const [page, setPage] = useState(1);
  const query = useNotifications(page);
  const markRead = useMarkRead();
  const navigate = useNavigate();

  function open(n: Notification) {
    if (!n.read_at) markRead.mutate([n.id]);
    if (n.link) navigate(n.link);
  }

  return (
    <>
      <PageHeader
        title="Notifications"
        action={
          <Button variant="secondary" size="sm" onClick={() => markRead.mutate(undefined)} loading={markRead.isPending}>
            Mark all as read
          </Button>
        }
      />
      <ConfirmEmailNotice />
      <QueryState query={query}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState title="You're all caught up" description="Proposals, payments and verification updates will show up here." />
          ) : (
            <>
              <Card className="p-0">
                <ul className="divide-y divide-line">
                  {data.items.map((n) => (
                    <li key={n.id}>
                      <button
                        type="button"
                        onClick={() => open(n)}
                        className="flex w-full items-start gap-3 px-5 py-4 text-left hover:bg-cream"
                      >
                        <span
                          aria-hidden="true"
                          className={clsx("mt-2 h-2.5 w-2.5 shrink-0 rounded-full", n.read_at ? "bg-line" : "bg-coral")}
                        />
                        <span className="min-w-0 flex-1">
                          <span className={clsx("block", n.read_at ? "font-semibold" : "font-bold")}>
                            {n.title}
                            {!n.read_at && <span className="sr-only"> (unread)</span>}
                          </span>
                          {n.body && <span className="mt-0.5 block text-sm text-muted">{n.body}</span>}
                          <span className="mt-1 block text-xs text-muted">{formatDateTime(n.created_at)}</span>
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </Card>
              <Pager page={page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </>
  );
}
