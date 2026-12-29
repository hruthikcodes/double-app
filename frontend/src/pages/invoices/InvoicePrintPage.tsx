import { useEffect } from "react";
import { useParams } from "react-router";

import { Button, QueryState } from "@/components/ui";
import { OpenedBanner } from "@/features/auth/OpenedBanner";
import { useInvoice } from "@/features/invoices/api";
import { InvoiceDocument } from "@/features/invoices/InvoiceDocument";

/** `/invoices/:id/print` — the invoice alone on the page, ready for Print → Save as PDF. */
export default function InvoicePrintPage() {
  const { id = "" } = useParams();
  const invoice = useInvoice(id);
  const number = invoice.data?.number;

  useEffect(() => {
    if (!number) return;
    const previous = document.title;
    document.title = `${number} · NextBanyan`; // becomes the PDF file name in most browsers
    return () => {
      document.title = previous;
    };
  }, [number]);

  return (
    <>
      <OpenedBanner />
      <div className="min-h-dvh bg-cream px-4 py-6 print:bg-paper print:p-0 sm:py-10">
        <main id="main" className="mx-auto max-w-3xl">
          <div className="mb-4 flex items-center justify-between gap-3 print:hidden">
            <p className="text-sm text-muted">Use “Save as PDF” in the print dialog to keep a copy.</p>
            <Button size="sm" onClick={() => window.print()} disabled={!invoice.data}>
              Print
            </Button>
          </div>
          <QueryState query={invoice}>{(inv) => <InvoiceDocument invoice={inv} />}</QueryState>
        </main>
      </div>
    </>
  );
}
