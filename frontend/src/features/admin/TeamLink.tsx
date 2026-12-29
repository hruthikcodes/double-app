import type { ReactNode } from "react";
import { Link } from "react-router";

import { useMe } from "@/features/auth/api";

/** A name the NextBanyan team can open. Everyone else just sees the name. */
export function TeamLink({ to, children }: { to: string; children: ReactNode }) {
  const isAdmin = useMe().data?.user.role === "admin";
  if (!isAdmin) return children;
  return (
    <Link to={to} className="underline decoration-line underline-offset-4 hover:decoration-forest">
      {children}
    </Link>
  );
}
