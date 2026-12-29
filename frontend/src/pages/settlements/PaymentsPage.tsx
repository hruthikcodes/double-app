import { PageHeader } from "@/components/ui";
import { BusinessPayments } from "@/features/settlements/BusinessPayments";

export default function PaymentsPage() {
  return (
    <>
      <PageHeader
        eyebrow="Settlements"
        title="Payments to influencers"
        description="You pay influencers directly (UPI, bank transfer or cash). Record each payment here so you both see the same balance."
      />
      <BusinessPayments />
    </>
  );
}
