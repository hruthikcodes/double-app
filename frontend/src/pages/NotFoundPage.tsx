import { LogoMark } from "@/components/Logo";
import { ButtonLink } from "@/components/ui";
import { MarketingLayout } from "@/components/layout/MarketingLayout";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

export default function NotFoundPage() {
  useDocumentTitle("Page not found");
  return (
    <MarketingLayout>
      <section className="mx-auto flex max-w-md flex-col items-center px-6 py-24 text-center">
        <LogoMark className="h-14 w-auto" />
        <h1 className="mt-6 text-3xl font-extrabold tracking-tight">Page not found</h1>
        <p className="mt-2 text-muted">
          The page you're looking for doesn't exist or has moved. If you followed an offer link, the offer may have
          ended.
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <ButtonLink to="/">Go to the home page</ButtonLink>
          <ButtonLink to="/app" variant="secondary">
            Open your account
          </ButtonLink>
        </div>
      </section>
    </MarketingLayout>
  );
}
