import { useState } from "react";

import { Button, CardList, ConfirmDialog, EmptyState, FormDialog, PageHeader, QueryState, TextField, useToast } from "@/components/ui";
import { type PlaceValues, useAreaUse, useCityUse, useRemovePlace, useSaveArea, useSaveCity } from "@/features/insights/api";
import { errorMessage } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import type { AreaUse, CityUse } from "@/lib/types";

const count = (n: number, one: string, many: string) => `${formatNumber(n)} ${n === 1 ? one : many}`;

type DialogProps = { onClose: () => void };

function PlaceDialog({
  title,
  initial,
  withState,
  save,
  onClose,
}: DialogProps & {
  title: string;
  initial?: PlaceValues;
  withState?: boolean;
  save: ReturnType<typeof useSaveCity> | ReturnType<typeof useSaveArea>;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [state, setState] = useState(initial?.state ?? "");
  const toast = useToast();
  const missing = name.trim().length < 2 || (withState && state.trim().length < 2);
  return (
    <FormDialog
      title={title}
      submitLabel="Save"
      disabled={missing}
      loading={save.isPending}
      error={save.error}
      onClose={onClose}
      onSubmit={() =>
        save.mutate(
          { name: name.trim(), state: state.trim() },
          {
            onSuccess: () => {
              toast.success("Saved.");
              onClose();
            },
          },
        )
      }
    >
      <TextField label="Name" maxLength={80} autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
      {withState && (
        <TextField label="State" maxLength={80} autoComplete="off" value={state} onChange={(e) => setState(e.target.value)} />
      )}
    </FormDialog>
  );
}

function CityDialog({ city, onClose }: DialogProps & { city?: CityUse }) {
  const save = useSaveCity(city?.id);
  return <PlaceDialog title={city ? `Rename ${city.name}` : "Add a city"} initial={city} withState save={save} onClose={onClose} />;
}

function AreaDialog({ city, area, onClose }: DialogProps & { city: CityUse; area?: AreaUse }) {
  const save = useSaveArea(city.id, area?.id);
  const title = area ? `Rename ${area.name}` : `Add an area in ${city.name}`;
  return <PlaceDialog title={title} initial={area && { name: area.name, state: "" }} save={save} onClose={onClose} />;
}

function RemoveButton({ kind, id, name }: { kind: "cities" | "areas"; id: string; name: string }) {
  const [asking, setAsking] = useState(false);
  const remove = useRemovePlace();
  const toast = useToast();
  return (
    <>
      <Button size="sm" variant="ghost" aria-label={`Delete ${name}`} onClick={() => setAsking(true)}>
        Delete
      </Button>
      <ConfirmDialog
        open={asking}
        title={`Delete ${name}?`}
        confirmLabel="Delete"
        danger
        loading={remove.isPending}
        onCancel={() => setAsking(false)}
        onConfirm={() =>
          remove.mutate(
            { kind, id },
            {
              onSuccess: () => toast.success(`${name} deleted.`),
              onError: (e) => toast.error(errorMessage(e)),
              onSettled: () => setAsking(false),
            },
          )
        }
      >
        Nobody uses it yet. You can add it again later.
      </ConfirmDialog>
    </>
  );
}

function Areas({ city }: { city: CityUse }) {
  const areas = useAreaUse(city.id);
  const [editing, setEditing] = useState<AreaUse | "new" | null>(null);
  return (
    <div className="border-t border-line bg-cream px-5 py-4">
      <QueryState query={areas}>
        {(list) => (
          <>
            {list.length === 0 && <p className="text-sm text-muted">No areas yet. Businesses need one to add a branch here.</p>}
            <ul className="grid gap-x-6 sm:grid-cols-2">
              {list.map((a) => (
                <li key={a.id} className="flex items-center justify-between gap-2 border-b border-line py-1.5">
                  <span className="min-w-0 break-words">
                    {a.name} {a.branches > 0 && <span className="text-sm text-muted">· {count(a.branches, "branch", "branches")}</span>}
                  </span>
                  <span className="flex shrink-0">
                    <Button size="sm" variant="ghost" aria-label={`Rename ${a.name}`} onClick={() => setEditing(a)}>
                      Rename
                    </Button>
                    {a.branches === 0 && <RemoveButton kind="areas" id={a.id} name={a.name} />}
                  </span>
                </li>
              ))}
            </ul>
            <Button size="sm" className="mt-3" onClick={() => setEditing("new")}>
              Add area
            </Button>
          </>
        )}
      </QueryState>
      {editing && <AreaDialog city={city} area={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
    </div>
  );
}

export default function AdminPlacesPage() {
  const cities = useCityUse();
  const [openId, setOpenId] = useState<string | null>(null);
  const [editing, setEditing] = useState<CityUse | "new" | null>(null);
  return (
    <>
      <PageHeader
        title="Cities and areas"
        description="Where businesses can have branches and creators can have followers. A place in use can be renamed, not deleted."
        action={<Button onClick={() => setEditing("new")}>Add city</Button>}
      />
      <QueryState query={cities}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState title="No cities yet" description="Add the first one, then its areas." />
          ) : (
            <CardList>
              {list.map((c) => {
                const uses = [
                  c.areas > 0 && count(c.areas, "area", "areas"),
                  c.branches > 0 && count(c.branches, "branch", "branches"),
                  c.creators > 0 && count(c.creators, "creator", "creators"),
                ].filter(Boolean);
                return (
                  <li key={c.id}>
                    <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                      <div className="min-w-0 flex-1 basis-52">
                        <p className="font-bold">
                          {c.name} <span className="font-normal text-muted">· {c.state}</span>
                        </p>
                        <p className="text-sm text-muted">{uses.join(" · ") || "Not used yet"}</p>
                      </div>
                      <div className="flex flex-wrap gap-1">
                        <Button
                          size="sm"
                          variant="secondary"
                          aria-expanded={openId === c.id}
                          aria-label={`Areas in ${c.name}`}
                          onClick={() => setOpenId(openId === c.id ? null : c.id)}
                        >
                          {openId === c.id ? "Hide areas" : "Areas"}
                        </Button>
                        <Button size="sm" variant="ghost" aria-label={`Rename ${c.name}`} onClick={() => setEditing(c)}>
                          Rename
                        </Button>
                        {uses.length === 0 && <RemoveButton kind="cities" id={c.id} name={c.name} />}
                      </div>
                    </div>
                    {openId === c.id && <Areas city={c} />}
                  </li>
                );
              })}
            </CardList>
          )
        }
      </QueryState>
      {editing && <CityDialog city={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
    </>
  );
}
