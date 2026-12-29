import { useSearchParams } from "react-router";

/** A list's filters and page, kept in the address: a link can open a filtered list, and going back
 * returns to it. */
export function useListParams() {
  const [params, setParams] = useSearchParams();

  /** Changing a filter starts again at page 1. */
  function set(changes: Record<string, string | number>) {
    setParams(
      (old) => {
        const next = new URLSearchParams(old);
        next.delete("page");
        for (const [key, value] of Object.entries(changes)) {
          if (value === "") next.delete(key);
          else next.set(key, String(value));
        }
        return next;
      },
      { replace: true },
    );
  }

  return {
    get: (key: string) => params.get(key) ?? "",
    set,
    /** For switching to another part of the page: its filters are different ones. */
    replace: (values: Record<string, string>) =>
      setParams(Object.entries(values).filter(([, value]) => value !== ""), { replace: true }),
    page: Math.max(1, Math.trunc(Number(params.get("page"))) || 1),
    setPage: (page: number) => set({ page }),
  };
}
