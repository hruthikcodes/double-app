import { Link } from "react-router";

import { LogoMark } from "@/components/Logo";

export default function NotFoundPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center px-6 text-center">
      <LogoMark className="h-14 w-auto" />
      <h1 className="mt-6 text-3xl font-extrabold tracking-tight">Page not found</h1>
      <p className="mt-2 text-muted">The page you're looking for doesn't exist or has moved.</p>
      <Link
        to="/"
        className="mt-6 rounded-full bg-ink px-5 py-3 font-semibold text-cream hover:bg-forest"
      >
        Go to the home page
      </Link>
    </main>
  );
}
