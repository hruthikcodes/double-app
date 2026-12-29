import clsx from "clsx";
import { useEffect, useId, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation } from "react-router";

import { MenuIcon } from "@/components/icons";
import { Logo } from "@/components/Logo";
import { ButtonLink } from "@/components/ui";
import { useMe } from "@/features/auth/api";

const LINKS = [
  { to: "/how-it-works", label: "How it works" },
  { to: "/launch", label: "Launch campaigns" },
  { to: "/pricing", label: "Pricing" },
  { to: "/contact", label: "Run it for me" },
];

function navClass({ isActive }: { isActive: boolean }) {
  return clsx(
    "rounded-full px-3 py-2 text-sm font-semibold transition-colors hover:bg-mint/60",
    isActive ? "text-ink underline decoration-lime decoration-4 underline-offset-8" : "text-muted",
  );
}

function AccountActions({ block = false }: { block?: boolean }) {
  const me = useMe();
  if (me.data) {
    return (
      <ButtonLink to="/app" size="sm" block={block}>
        Open NextBanyan
      </ButtonLink>
    );
  }
  return (
    <>
      <ButtonLink to="/login" variant="ghost" size="sm" block={block}>
        Log in
      </ButtonLink>
      <ButtonLink to="/signup" size="sm" block={block}>
        Get started
      </ButtonLink>
    </>
  );
}

export function MarketingLayout({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const { pathname } = useLocation();
  useEffect(() => setOpen(false), [pathname]);

  return (
    <div className="flex min-h-dvh flex-col bg-cream">
      <a
        href="#main"
        className="sr-only z-50 rounded-full bg-ink px-4 py-2 text-cream focus:not-sr-only focus:fixed focus:left-4 focus:top-3"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-30 border-b border-line/70 bg-cream/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-5">
          <Link to="/" aria-label="NextBanyan home" className="shrink-0">
            <Logo className="h-8" />
          </Link>
          <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
            {LINKS.map((l) => (
              <NavLink key={l.to} to={l.to} className={navClass}>
                {l.label}
              </NavLink>
            ))}
          </nav>
          <div className="hidden items-center gap-2 md:flex">
            <AccountActions />
          </div>
          <button
            type="button"
            className="grid size-11 place-items-center rounded-full hover:bg-mint/60 md:hidden"
            aria-expanded={open}
            aria-controls={menuId}
            aria-label={open ? "Close menu" : "Open menu"}
            onClick={() => setOpen((o) => !o)}
          >
            <MenuIcon size={24} />
          </button>
        </div>
        {open && (
          <div id={menuId} className="border-t border-line bg-paper px-5 pb-5 pt-2 md:hidden">
            <nav aria-label="Main" className="flex flex-col">
              {LINKS.map((l) => (
                <NavLink key={l.to} to={l.to} className={({ isActive }) => clsx("py-3 text-lg font-semibold", isActive ? "text-ink" : "text-muted")}>
                  {l.label}
                </NavLink>
              ))}
            </nav>
            <div className="mt-3 grid grid-cols-2 gap-2">
              <AccountActions block />
            </div>
          </div>
        )}
      </header>

      <main id="main" tabIndex={-1} className="flex-1 outline-none">
        {children}
      </main>

      <footer className="bg-ink text-cream">
        <div className="mx-auto grid max-w-6xl gap-8 px-5 py-12 sm:grid-cols-[1.4fr_1fr_1fr]">
          <div>
            <Logo tone="light" className="h-8" />
            <p className="mt-3 max-w-xs text-cream/80">From a Reel to a receipt: local promotions that both sides can track.</p>
          </div>
          <nav aria-label="Product" className="flex flex-col gap-2">
            <p className="font-bold text-lime">Product</p>
            <Link to="/how-it-works" className="text-cream/80 hover:text-cream">
              How it works
            </Link>
            <Link to="/pricing" className="text-cream/80 hover:text-cream">
              Pricing
            </Link>
            <Link to="/signup?as=business" className="text-cream/80 hover:text-cream">
              For businesses
            </Link>
            <Link to="/signup?as=influencer" className="text-cream/80 hover:text-cream">
              For influencers
            </Link>
          </nav>
          <nav aria-label="Company" className="flex flex-col gap-2">
            <p className="font-bold text-lime">NextBanyan</p>
            <Link to="/contact" className="text-cream/80 hover:text-cream">
              Contact us
            </Link>
            <Link to="/login" className="text-cream/80 hover:text-cream">
              Log in
            </Link>
          </nav>
        </div>
        <p className="mx-auto max-w-6xl border-t border-cream/15 px-5 py-5 text-sm text-cream/70">
          © {new Date().getFullYear()} NextBanyan · Made in Hyderabad
        </p>
      </footer>
    </div>
  );
}
