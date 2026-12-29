import clsx from "clsx";
import { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";

import { BellIcon, LogoutIcon, MenuIcon } from "@/components/icons";
import { Logo } from "@/components/Logo";
import { Dialog } from "@/components/ui";
import { useLogout, useMe } from "@/features/auth/api";
import { useUnreadCount } from "@/features/notifications/api";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

import { navFor, SECONDARY_NAV, type NavItem } from "./nav";

/** "Meera Rao" → "MR"; words that don't start with a letter or digit ("·", "(demo)") are skipped. */
function initials(name: string) {
  return name
    .split(/\s+/)
    .filter((word) => /^[\p{L}\p{N}]/u.test(word))
    .slice(0, 2)
    .map((word) => word[0].toUpperCase())
    .join("");
}

function SideLink({ item, onClick }: { item: NavItem; onClick?: () => void }) {
  const Icon = item.icon;
  return (
    <NavLink
      to={item.to}
      end={item.end}
      onClick={onClick}
      className={({ isActive }) =>
        clsx(
          "flex items-center gap-3 rounded-xl px-3 py-2.5 font-semibold transition-colors",
          isActive ? "bg-ink text-cream" : "text-ink hover:bg-mint/70",
        )
      }
    >
      <Icon size={20} />
      {item.label}
    </NavLink>
  );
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

/** Names the tab after the current section ("Payments · NextBanyan"). */
function SectionTitle({ items }: { items: NavItem[] }) {
  const { pathname } = useLocation();
  const current = items
    .filter((i) => (i.end ? pathname === i.to : pathname === i.to || pathname.startsWith(`${i.to}/`)))
    .sort((a, b) => b.to.length - a.to.length)[0];
  useDocumentTitle(current?.label ?? "Your account");
  return null;
}

export function AppShell() {
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  if (!me.data) return null;
  const { user } = me.data;
  const items = navFor(me.data);
  const bottom = items.slice(0, 4);

  function doLogout() {
    logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) });
  }

  return (
    <div className="min-h-dvh">
      <SectionTitle items={[...items, ...SECONDARY_NAV]} />
      <a
        href="#main"
        className="sr-only z-50 rounded-full bg-ink px-4 py-2 text-cream focus:not-sr-only focus:fixed focus:left-4 focus:top-3"
      >
        Skip to content
      </a>

      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-line bg-paper px-4 py-5 md:flex">
        <Link to="/app" className="mb-8 px-2" aria-label="NextBanyan home">
          <Logo />
        </Link>
        <nav aria-label="Main" className="flex flex-1 flex-col gap-1">
          {items.map((item) => (
            <SideLink key={item.to} item={item} />
          ))}
        </nav>
        <div className="flex flex-col gap-1 border-t border-line pt-4">
          {SECONDARY_NAV.map((item) => (
            <SideLink key={item.to} item={item} />
          ))}
          <button
            type="button"
            onClick={doLogout}
            className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-left font-semibold text-ink hover:bg-mint/70"
          >
            <LogoutIcon size={20} /> Log out
          </button>
        </div>
      </aside>

      <div className="md:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-line/70 bg-cream/90 px-4 backdrop-blur md:px-8">
          <Link to="/app" className="md:hidden" aria-label="NextBanyan home">
            <Logo />
          </Link>
          <p className="hidden truncate text-sm text-muted md:block">
            Signed in as <span className="font-semibold text-ink">{user.full_name}</span>
          </p>
          <div className="flex items-center gap-1">
            <NotificationBell />
            <Link
              to="/app/account"
              className="inline-flex h-10 w-10 items-center justify-center rounded-full bg-mint text-sm font-bold text-forest hover:bg-lime"
              aria-label={`${initials(user.full_name) || "?"}: your account`}
            >
              {initials(user.full_name) || "?"}
            </Link>
          </div>
        </header>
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
            return (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    clsx(
                      "flex h-16 flex-col items-center justify-center gap-1 text-[0.72rem] font-semibold",
                      isActive ? "text-ink" : "text-muted",
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      <span className={clsx("rounded-full px-3 py-0.5", isActive && "bg-lime")}>
                        <Icon size={22} />
                      </span>
                      {item.label}
                    </>
                  )}
                </NavLink>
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
        <nav aria-label="All pages" className="-mx-2 mt-2 flex flex-col gap-1 text-ink">
          {[...items, ...SECONDARY_NAV].map((item) => (
            <SideLink key={item.to} item={item} onClick={() => setMenuOpen(false)} />
          ))}
          <button
            type="button"
            onClick={doLogout}
            className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-left font-semibold hover:bg-mint/70"
          >
            <LogoutIcon size={20} /> Log out
          </button>
        </nav>
      </Dialog>
    </div>
  );
}

export function FocusLayout({ children }: { children: React.ReactNode }) {
  const logout = useLogout();
  const navigate = useNavigate();
  return (
    <div className="min-h-dvh">
      <header className="mx-auto flex max-w-3xl items-center justify-between px-4 py-5">
        <Link to="/" aria-label="NextBanyan home">
          <Logo />
        </Link>
        <button
          type="button"
          className="text-sm font-semibold text-muted underline-offset-4 hover:underline"
          onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) })}
        >
          Log out
        </button>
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
