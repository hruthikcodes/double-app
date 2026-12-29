import { Alert } from "@/components/ui";
import type { InfluencerProfile } from "@/lib/types";

export function VerificationBanner({ profile }: { profile: InfluencerProfile }) {
  if (profile.verification_status === "verified") {
    return (
      <Alert tone="success" title="You're verified">
        Businesses can find you in their search and send you proposals.
      </Alert>
    );
  }
  if (profile.verification_status === "rejected") {
    return (
      <Alert tone="error" title="Your verification needs changes">
        {profile.verification_note ?? "Please update your audience data and upload a clearer screenshot."} Upload a new
        screenshot below when you're ready and we'll check again.
      </Alert>
    );
  }
  if (!profile.submitted_at) {
    return (
      <Alert tone="warn" title="Finish your profile">
        Add your audience data and an insights screenshot so the NextBanyan team can verify you.
      </Alert>
    );
  }
  return (
    <Alert tone="info" title="Pending verification">
      {profile.verification_note ??
        "The NextBanyan team is checking your insights screenshot against your audience data. This usually takes a day."}
    </Alert>
  );
}
