import { useParams } from "react-router";

import { Alert, Button, ButtonLink, Card, Spinner, buttonClasses } from "@/components/ui";
import { usePaymentResult } from "@/features/payments/api";
import { errorMessage } from "@/lib/api";
import { formatDate, formatINR } from "@/lib/format";
import type { OnlinePayment } from "@/lib/types";

function backTo(p: OnlinePayment): { to: string; label: string } {
  if (p.invoice_id) return { to: `/app/invoices/${p.invoice_id}`, label: "Open the invoice" };
  if (p.launch_campaign_id) return { to: `/app/launch/${p.launch_campaign_id}`, label: "Open the campaign" };
  return { to: "/admin/system", label: "Back to System" };
}

function Result({ payment }: { payment: OnlinePayment }) {
  const amount = formatINR(payment.amount_paise);
  if (payment.is_test && payment.status === "paid")
    return (
      <Alert tone="success" title="The test payment worked">
        Paying, coming back and checking with Razorpay all work. No real money moved. Next: switch to live keys.
      </Alert>
    );
  if (payment.refunded_at)
    return (
      <Alert tone="success" title={`We sent ${amount} back`}>
        It was already paid, so we refunded this payment on {formatDate(payment.refunded_at)}. Banks can take a few days to show it.
      </Alert>
    );
  if (payment.is_refund_due)
    return (
      <Alert tone="info" title={`We received ${amount}, but it was already paid`}>
        You don't owe this any more, so we'll send the {amount} back. The NextBanyan team has been told.
      </Alert>
    );
  if (payment.status === "paid")
    return (
      <Alert tone="success" title={`We received ${amount}`}>
        Thank you. {payment.invoice_id ? "Your invoice is up to date." : "It's on your campaign now."}
      </Alert>
    );
  return (
    <Alert tone="info" title="This payment page has closed">
      Nothing was paid with it. Start again from {payment.invoice_id ? "the invoice" : "where you were"}.
    </Alert>
  );
}

/** Where people land after Razorpay's payment page. Only Razorpay's answer to our server counts. */
export default function PaymentPage() {
  const { id = "" } = useParams();
  const { result, looking } = usePaymentResult(id);
  const payment = result.data;
  const waiting = payment?.status === "open";

  return (
    <div className="mx-auto max-w-xl">
      <h1 className="mb-4 text-2xl font-extrabold">Your payment</h1>
      <Card>
        <div className="flex flex-col gap-5" aria-live="polite">
          {!payment && result.isError ? (
            <>
              <Alert tone="error">{errorMessage(result.error)}</Alert>
              <Button variant="secondary" loading={result.isFetching} onClick={() => void result.refetch()}>
                Check again
              </Button>
            </>
          ) : !payment || (waiting && looking) ? (
            <p className="flex items-center gap-3 font-semibold">
              <Spinner /> Checking with Razorpay…
            </p>
          ) : waiting ? (
            <>
              <Alert tone="info" title="No payment has arrived yet">
                If you've paid, there's no need to pay again: it shows up here by itself, usually within minutes.
              </Alert>
              <div className="flex flex-wrap gap-3">
                <Button loading={result.isFetching} onClick={() => void result.refetch()}>
                  Check again
                </Button>
                {payment.page_url && (
                  <a href={payment.page_url} className={buttonClasses("secondary")}>
                    Back to the payment page
                  </a>
                )}
              </div>
            </>
          ) : (
            <Result payment={payment} />
          )}
          {payment && (
            <ButtonLink to={backTo(payment).to} variant={waiting ? "ghost" : "primary"}>
              {backTo(payment).label}
            </ButtonLink>
          )}
        </div>
      </Card>
    </div>
  );
}
