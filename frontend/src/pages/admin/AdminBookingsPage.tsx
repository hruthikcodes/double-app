import { CardList, EmptyState, PageHeader, Pager, QueryState, SearchField, Tabs } from "@/components/ui";
import { BookingRow } from "@/features/launch/BookingRow";
import { type BookingView, useBookings } from "@/features/launch/api";
import { useListParams } from "@/lib/useListParams";

const TABS: { value: BookingView | ""; label: string }[] = [
  { value: "", label: "All" },
  { value: "offers", label: "Offers sent" },
  { value: "active", label: "In progress" },
  { value: "done", label: "Done or closed" },
];

export default function AdminBookingsPage() {
  const { get, set, page, setPage } = useListParams();
  const q = get("q");
  const view = get("view") as BookingView | "";
  const bookings = useBookings({ view, q, page });
  return (
    <>
      <PageHeader title="Bookings" description="Every offer to a page or designer in a Launch Campaign, and how far it is." />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Bookings" tabs={TABS} value={view} onChange={(value) => set({ view: value })} />
        <SearchField label="Search bookings" placeholder="Campaign or @page" value={q} onChange={(value) => set({ q: value })} />
      </div>
      <QueryState query={bookings}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={q || view ? "No bookings found" : "No bookings yet"}
              description={q || view ? undefined : "When a Launch Campaign starts, its offers to pages show up here."}
            />
          ) : (
            <>
              <CardList>
                {data.items.map((b) => (
                  <BookingRow key={b.id} booking={b} />
                ))}
              </CardList>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </>
  );
}
