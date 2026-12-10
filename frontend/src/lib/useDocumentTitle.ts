import { useEffect } from "react";

const BRAND = "Double";

/** Sets the tab title ("Pricing · Double") so each page is announced and bookmarked distinctly. */
export function useDocumentTitle(title: string | null | undefined) {
  useEffect(() => {
    if (title === undefined) return;
    document.title = title ? `${title} · ${BRAND}` : `${BRAND} — local promotions you can track`;
  }, [title]);
}
