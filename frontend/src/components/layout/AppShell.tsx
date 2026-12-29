import clsx from "clsx";
import { useEffect, useRef, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router";

import { BellIcon, LogoutIcon, MenuIcon } from "@/components/icons";
import { Logo } from "@/components/Logo";
import { Dialog } from "@/components/ui";
import { useLogout, useMe } from "@/features/auth/api";
import { OpenedBanner } from "@/features/auth/OpenedBanner";
import { useUnreadCount } from "@/features/notifications/api";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

import { currentItem, navFor, SECONDARY_NAV, type NavGroup, type NavItem } from "./nav";

/** "Meera Rao" → "MR"; words that don't start with a letter or digit ("·", "(demo)") are skipped. */
function initials(name: string) {
  return name
    .split(/\s+/)
    .filter((word) => /^[\p{L}\p{N}]/u.test(word))
    .slice(0, 2)
    .map((word) => word[0].toUpperCase())
    .join("");
}

type MenuProps = { current?: NavItem; onClick?: () => void; compact?: boolean };

function SideLink({ item, current, onClick, compact }: MenuProps & { item: NavItem }) {
  const Icon = item.icon;
  const isCurrent = item === current;
  const ref = useRef<HTMLAnchorElement>(null);
  // The admin menu is longer than most screens.
  useEffect(() => {
    if (isCurrent) ref.current?.scrollIntoView({ block: "nearest" });
  }, [isCurrent]);
  return (
    <Link
      ref={ref}
      to={item.to}
      onClick={onClick}
      aria-current={isCurrent ? "page" : undefined}
      className={clsx(
        "flex items-center gap-3 rounded-xl px-3 font-semibold transition-colors",
        compact ? "py-1.5" : "py-2.5",
        isCurrent ? "bg-ink text-cream" : "text-ink hover:bg-mint/70",
      )}
    >
      <Icon size={20} />
      {item.label}
    </Link>
  );
}

function Groups({ groups, ...menu }: MenuProps & { groups: NavGroup[] }) {
  return groups.map((group) => (
    <div key={group.label ?? "main"}>
      {group.label && <p className="px-3 pb-1 pt-3 text-xs font-bold uppercase tracking-wide text-muted">{group.label}</p>}
      <ul aria-label={group.label} className="flex flex-col gap-1">
        {group.items.map((item) => (
          <li key={item.to}>
            <SideLink item={item} {...menu} />
          </li>
        ))}
      </ul>
    </div>
  ));
}

export function NotificationBell() {
  const unread = useUnreadCount();
  const count = unread.data?.count ?? 0;
  return (
    <Link
      to="/app/notifications"
      className="relative inline-flex h-10 w-10 items-center justify-center rounded-full text-ink hover:bg-mint/70"
      aria-label={count ? `Notifications, ${count} unread` : "Notifications"}
    >
      <BellIcon size={22} />
      {count > 0 && (
        <span className="absolute right-1 top-1 inline-flex min-w-5 items-center justify-center rounded-full bg-coral px-1 text-[0.7rem] font-bold leading-5 text-ink">
          {count > 99 ? "99+" : count}
        </span>
      )}
    </Link>
  );
}

export function AppShell() {
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const groups = me.data ? navFor(me.data) : [];
  const items = groups.flatMap((g) => g.items);
  const current = currentItem([...items, ...SECONDARY_NAV], pathname);
  useDocumentTitle(current?.label ?? "Your account");
  if (!me.data) return null;
  const { user, opened_by } = me.data;
  const bottom = items.slice(0, 4);
  const compact = groups.length > 1;

  const logoutButton = !opened_by && ( // while an account is open, the way out is back to admin
    <button
      type="button"
      onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) })}
      className={clsx(
        "flex items-center gap-3 rounded-xl px-3 text-left font-semibold text-ink hover:bg-mint/70",
        compact ? "py-1.5" : "py-2.5",
      )}
    >
      <LogoutIcon size={20} /> Log out
    </button>
  );

  return (
    <div className="min-h-dvh">
      <a
        href="#main"
        className="sr-only z-50 rounded-full bg-ink px-4 py-2 text-cream focus:not-sr-only focus:fixed focus:left-4 focus:top-3"
      >
        Skip to content
      </a>

      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-line bg-paper px-4 py-5 md:flex">
        <Link to="/app" className={clsx("px-2", compact ? "mb-4" : "mb-8")} aria-label="NextBanyan home">
          <Logo />
        </Link>
        <nav aria-label="Main" className="-mx-4 min-h-0 flex-1 overflow-y-auto px-4 pb-4">
          <Groups groups={groups} current={current} compact={compact} />
        </nav>
        <div className="flex flex-col gap-1 border-t border-line pt-4">
          <Groups groups={[{ items: SECONDARY_NAV }]} current={current} compact={compact} />
          {logoutButton}
        </div>
      </aside>

      <div className="md:pl-64">
        <div className="sticky top-0 z-20">
          <OpenedBanner />
          <header className="flex h-16 items-center justify-between gap-3 border-b border-line/70 bg-cream/90 px-4 backdrop-blur md:px-8">
            <Link to="/app" className="md:hidden" aria-label="NextBanyan home">
              <Logo />
            </Link>
            <p className="hidden truncate text-sm text-muted md:block">
              {!opened_by && (
                <>
                  Signed in as <span className="font-semibold text-ink">{user.full_name}</span>
                </>
              )}
            </p>
            <div className="flex items-center gap-1">
              <NotificationBell />
              <Link
                to="/app/account"
                className="inline-flex h-10 w-10 items-center justify-center rounded-full bg-mint text-sm font-bold text-forest hover:bg-lime"
                aria-label={`${initials(user.full_name) || "?"}: ${opened_by ? "their" : "your"} account`}
              >
                {initials(user.full_name) || "?"}
              </Link>
            </div>
          </header>
        </div>
        <main id="main" tabIndex={-1} className="mx-auto max-w-6xl px-4 pb-28 pt-6 outline-none md:px-8 md:pb-12">
          <Outlet />
        </main>
      </div>

      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-paper pb-[env(safe-area-inset-bottom)] md:hidden"
      >
        <ul className="grid" style={{ gridTemplateColumns: `repeat(${bottom.length + 1}, minmax(0, 1fr))` }}>
          {bottom.map((item) => {
            const Icon = item.icon;
            const isCurrent = item === current;
            return (
              <li key={item.to}>
                <Link
                  to={item.to}
                  aria-current={isCurrent ? "page" : undefined}
                  className={clsx(
                    "flex h-16 flex-col items-center justify-center gap-1 text-[0.72rem] font-semibold",
                    isCurrent ? "text-ink" : "text-muted",
                  )}
                >
                  <span className={clsx("rounded-full px-3 py-0.5", isCurrent && "bg-lime")}>
                    <Icon size={22} />
                  </span>
                  {item.label}
                </Link>
              </li>
            );
          })}
          <li>
            <button
              type="button"
              onClick={() => setMenuOpen(true)}
              className="flex h-16 w-full flex-col items-center justify-center gap-1 text-[0.72rem] font-semibold text-muted"
              aria-haspopup="dialog"
            >
              <span className="px-3 py-0.5">
                <MenuIcon size={22} />
              </span>
              Menu
            </button>
          </li>
        </ul>
      </nav>

      <Dialog open={menuOpen} onClose={() => setMenuOpen(false)} title="Menu">
        <nav aria-label="All pages" className="-mx-2 mt-2 flex flex-col gap-1 text-base text-ink">
          <Groups
            groups={compact ? [...groups, { label: "You", items: SECONDARY_NAV }] : [{ items: [...items, ...SECONDARY_NAV] }]}
            current={current}
            onClick={() => setMenuOpen(false)}
          />
          {logoutButton}
        </nav>
      </Dialog>
    </div>
  );
}

export function FocusLayout({ children }: { children: React.ReactNode }) {
  const logout = useLogout();
  const navigate = useNavigate();
  const opened = !!useMe().data?.opened_by;
  return (
    <div className="min-h-dvh">
      <OpenedBanner />
      <header className="mx-auto flex max-w-3xl items-center justify-between px-4 py-5">
        <Link to="/" aria-label="NextBanyan home">
          <Logo />
        </Link>
        {!opened && (
          <button
            type="button"
            className="text-sm font-semibold text-muted underline-offset-4 hover:underline"
            onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) })}
          >
            Log out
          </button>
        )}
      </header>
      <main id="main" className="mx-auto max-w-3xl px-4 pb-16">
        {children}
      </main>
    </div>
  );
}

export function Steps({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="mb-6 flex flex-wrap items-center gap-2 text-sm" aria-label="Progress">
      {steps.map((label, i) => {
        const state = i < current ? "done" : i === current ? "current" : "todo";
        return (
          <li key={label} className="flex items-center gap-2" aria-current={state === "current" ? "step" : undefined}>
            <span
              className={clsx(
                "inline-flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold",
                state === "done" && "bg-forest text-cream",
                state === "current" && "bg-lime text-ink",
                state === "todo" && "bg-paper text-muted ring-1 ring-line",
              )}
            >
              {state === "done" ? "✓" : i + 1}
            </span>
            <span className={clsx("font-semibold", state === "todo" ? "text-muted" : "text-ink")}>{label}</span>
            {i < steps.length - 1 && <span className="mx-1 h-px w-6 bg-line" aria-hidden="true" />}
          </li>
        );
      })}
    </ol>
  );
}
