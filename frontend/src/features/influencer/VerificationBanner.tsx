import { Alert } from "@/components/ui";
import type { InfluencerProfile } from "@/lib/types";

export function VerificationBanner({ profile }: { profile: InfluencerProfile }) {
  const isDesigner = profile.account_type === "designer";
  if (profile.verification_status === "verified") {
    return (
      <Alert tone="success" title="You're verified">
        {isDesigner ? "Brands can offer you design work in their launch campaigns." : "Businesses can find you in their search and send you proposals."}
      </Alert>
    );
  }
  if (profile.verification_status === "rejected") {
    return (
      <Alert tone="error" title="Your verification needs changes">
        {profile.verification_note ?? (isDesigner ? "Please update your portfolio." : "Please update your audience data and upload a clearer screenshot.")}{" "}
        {isDesigner ? "Change your portfolio on your profile page" : "Upload a new screenshot below"} when you're ready and we'll check again.
      </Alert>
    );
  }
  if (!profile.submitted_at) {
    return (
      <Alert tone="warn" title="Finish your profile">
        {isDesigner
          ? "Add at least 3 pieces of your work so the NextBanyan team can verify you."
          : "Add your audience data and an insights screenshot so the NextBanyan team can verify you."}
      </Alert>
    );
  }
  return (
    <Alert tone="info" title="Pending verification">
      {profile.verification_note ??
        (isDesigner
          ? "The NextBanyan team is looking at your portfolio. This usually takes a day."
          : "The NextBanyan team is checking your insights screenshot against your audience data. This usually takes a day.")}
    </Alert>
  );
}
