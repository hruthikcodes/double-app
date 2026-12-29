import { buttonClasses, Card, EmptyState, PageHeader, Pager, QueryState, SearchField, SelectField, TextField } from "@/components/ui";
import { ActivityList } from "@/features/activity/ActivityList";
import { activityCsvUrl, type ActivityFilters, useActivity } from "@/features/activity/api";
import type { ActivityArea } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

const AREAS: { value: ActivityArea; label: string }[] = [
  { value: "accounts", label: "Accounts and logins" },
  { value: "businesses", label: "Businesses and branches" },
  { value: "creators", label: "Creators" },
  { value: "local", label: "Local campaigns and deals" },
  { value: "bills", label: "Codes and bills" },
  { value: "launch", label: "Launch Campaigns" },
  { value: "money", label: "Payments and invoices" },
  { value: "enquiries", label: "Enquiries" },
  { value: "platform", label: "Settings and places" },
];

export default function AdminActivityPage() {
  const { get, set, page, setPage } = useListParams();
  const filters = {
    q: get("q"),
    area: get("area"),
    by: get("by"),
    start: get("start"),
    end: get("end"),
  } as ActivityFilters;
  const activity = useActivity(filters, page);
  const filtered = Object.values(filters).some(Boolean);

  return (
    <>
      <PageHeader
        title="Activity"
        description="Everything that happens on NextBanyan: who did what, when, and what changed."
        action={
          <a href={activityCsvUrl(filters)} download className={buttonClasses("secondary")}>
            Download
          </a>
        }
      />
      <div className="mb-4 grid grid-cols-2 items-end gap-3 sm:flex sm:flex-wrap">
        <div className="col-span-2 sm:min-w-44 sm:max-w-xs sm:flex-1">
          <SearchField
            label="Search activity"
            placeholder="Name, code or word"
            value={filters.q ?? ""}
            onChange={(q) => set({ q })}
          />
        </div>
        <SelectField label="About" className="sm:w-52" value={filters.area} onChange={(e) => set({ area: e.target.value })}>
          <option value="">Everything</option>
          {AREAS.map((a) => (
            <option key={a.value} value={a.value}>
              {a.label}
            </option>
          ))}
        </SelectField>
        <SelectField label="Done by" className="sm:w-44" value={filters.by} onChange={(e) => set({ by: e.target.value })}>
          <option value="">Anyone</option>
          <option value="people">Users</option>
          <option value="team">Our team</option>
          <option value="system">The system</option>
        </SelectField>
        <TextField label="From" type="date" className="sm:w-40" value={filters.start} max={filters.end || undefined} onChange={(e) => set({ start: e.target.value })} />
        <TextField label="To" type="date" className="sm:w-40" value={filters.end} min={filters.start || undefined} onChange={(e) => set({ end: e.target.value })} />
      </div>
      <QueryState query={activity}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={filtered ? "Nothing matches" : "Nothing recorded yet"}
              description={filtered ? "Try fewer filters or other words." : "Everything people do from now on shows up here."}
            />
          ) : (
            <>
              <Card className="overflow-hidden pt-0">
                <ActivityList entries={data.items} />
              </Card>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </>
  );
}
