import { useEffect } from "react";

const BRAND = "NextBanyan";

/** Sets the tab title ("Pricing · NextBanyan") so each page is announced and bookmarked distinctly. */
export function useDocumentTitle(title: string | null | undefined) {
  useEffect(() => {
    if (title === undefined) return;
    document.title = title ? `${title} · ${BRAND}` : `${BRAND} — local promotions you can track`;
  }, [title]);
}
