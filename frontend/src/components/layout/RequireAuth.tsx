import { Navigate, Outlet, useLocation } from "react-router";

import { PageSpinner } from "@/components/ui";
import { homePath, useMe } from "@/features/auth/api";
import type { Role } from "@/lib/types";

export function RequireAuth() {
  const me = useMe();
  const location = useLocation();
  if (me.isPending) return <PageSpinner />;
  if (!me.data) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  return <Outlet />;
}

export function RequireRole({ roles }: { roles: Role[] }) {
  const me = useMe();
  if (!me.data) return null;
  if (!roles.includes(me.data.user.role)) return <Navigate to={homePath(me.data)} replace />;
  return <Outlet />;
}

export function AppHome() {
  const me = useMe();
  if (!me.data) return <PageSpinner />;
  return <Navigate to={homePath(me.data)} replace />;
}
