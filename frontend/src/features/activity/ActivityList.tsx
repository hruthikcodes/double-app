import { useState } from "react";
import { Link } from "react-router";

import { Badge, Card, CardHeader, Pager, QueryState } from "@/components/ui";
import { formatDate, formatTime, toISTDateInput } from "@/lib/format";
import type { ActivityEntry } from "@/lib/types";

import { type ActivityFilters, useActivity } from "./api";

function dayName(iso: string): string {
  const day = toISTDateInput(iso);
  const now = Date.now();
  if (day === toISTDateInput(new Date(now))) return "Today";
  if (day === toISTDateInput(new Date(now - 24 * 60 * 60 * 1000))) return "Yesterday";
  return formatDate(iso);
}

function Entry({ entry: e }: { entry: ActivityEntry }) {
  return (
    <li className="px-5 py-3">
      <div className="flex items-baseline justify-between gap-3">
        <p className="min-w-0 break-words">
          {e.actor_id ? (
            <Link to={`/admin/users/${e.actor_id}`} className="font-bold hover:underline">
              {e.who}
            </Link>
          ) : (
            <span className="font-bold">{e.who}</span>
          )}{" "}
          {e.link ? (
            <Link to={e.link} className="text-forest underline decoration-line underline-offset-4 hover:decoration-forest">
              {e.text}
            </Link>
          ) : (
            e.text
          )}
        </p>
        <time dateTime={e.created_at} className="shrink-0 text-sm text-muted">
          {formatTime(e.created_at)}
        </time>
      </div>
      {(e.by_team || e.for_name) && (
        <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
          {e.by_team && <Badge>NextBanyan team</Badge>}
          {e.for_name && `in ${e.for_name}'s account`}
        </p>
      )}
      {(e.details.length > 0 || e.ip) && (
        <details className="mt-1 text-sm">
          <summary className="cursor-pointer font-semibold text-forest">Details</summary>
          <dl className="mt-1 grid gap-x-4 gap-y-1 rounded-xl bg-cream px-3 py-2 sm:grid-cols-[max-content_1fr]">
            {e.details.map((d) => (
              <div key={d.label} className="contents">
                <dt className="text-muted">{d.label}</dt>
                <dd className="mb-1 break-words sm:mb-0">
                  {d.old !== null && <span className="text-muted">{d.old || "nothing"} → </span>}
                  {d.value || "nothing"}
                </dd>
              </div>
            ))}
            {e.ip && (
              <div className="contents">
                <dt className="text-muted">IP address</dt>
                <dd className="break-all">{e.ip}</dd>
              </div>
            )}
          </dl>
        </details>
      )}
    </li>
  );
}

/** Newest first, under a heading for each day. */
export function ActivityList({ entries }: { entries: ActivityEntry[] }) {
  const days: { day: string; entries: ActivityEntry[] }[] = [];
  for (const entry of entries) {
    const day = dayName(entry.created_at);
    if (days.at(-1)?.day !== day) days.push({ day, entries: [] });
    days.at(-1)!.entries.push(entry);
  }
  return (
    <div className="-mx-5 -mb-5">
      {days.map((d) => (
        <section key={d.day} aria-label={d.day}>
          <h3 className="border-y border-line bg-cream px-5 py-1.5 text-sm font-bold">{d.day}</h3>
          <ul className="divide-y divide-line">
            {d.entries.map((e) => (
              <Entry key={e.id} entry={e} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

/** What was done by or about one person, business or creator. */
export function ActivityCard({ filters, description }: { filters: ActivityFilters; description?: string }) {
  const [page, setPage] = useState(1);
  const activity = useActivity(filters, page, 10);
  return (
    <Card>
      <CardHeader title="Activity" description={description} />
      <QueryState query={activity}>
        {(data) =>
          data.items.length === 0 ? (
            <p className="text-sm text-muted">Nothing recorded yet.</p>
          ) : (
            <>
              <ActivityList entries={data.items} />
              {data.total > data.page_size && (
                <div className="-mx-5 -mb-5 mt-5 border-t border-line px-5 pb-4">
                  <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
                </div>
              )}
            </>
          )
        }
      </QueryState>
    </Card>
  );
}
