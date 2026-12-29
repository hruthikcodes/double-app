import { Alert, Badge, Card, CardHeader, CopyButton } from "@/components/ui";
import { formatDate } from "@/lib/format";
import type { InfluencerProfile } from "@/lib/types";

import { InstagramConnect } from "./InstagramConnect";

/** Proves the person on NextBanyan really runs the page: by logging in to Instagram, or with a code in the bio. */
export function OwnershipCard({ profile }: { profile: InfluencerProfile }) {
  const confirmed = profile.ownership_verified_at != null;
  const isDesigner = profile.account_type === "designer";
  const { available, username } = profile.instagram;
  return (
    <Card>
      <CardHeader
        title={isDesigner ? "Prove this account is yours" : "Prove you run this page"}
        description={`Launch Campaign offers only go to ${isDesigner ? "designers whose account" : "pages whose owner"} is confirmed.`}
        action={confirmed ? <Badge tone="green">Confirmed {formatDate(profile.ownership_verified_at)}</Badge> : <Badge tone="warn">Not checked yet</Badge>}
      />
      <div className="flex flex-col gap-5">
        {confirmed && !username && (
          <p className="text-sm text-muted">You can remove the code from your bio now. If you change your handle we'll check again.</p>
        )}
        {(available || username) && <InstagramConnect profile={profile} />}
        {!confirmed && (
          <div>
            {available && <p className="mb-2 font-bold">Or use a code</p>}
            <ol className="mb-4 list-decimal space-y-1 pl-5 text-sm">
              <li>
                Add this code anywhere in your {profile.platform === "youtube" ? "channel description" : profile.platform === "instagram" ? "Instagram bio" : "public profile"} for @{profile.handle}.
              </li>
              <li>The NextBanyan team checks it, usually within a day, and you get a notification.</li>
              <li>Then remove it. It's only needed once.</li>
            </ol>
            {profile.ownership_code ? (
              <div className="flex flex-wrap items-center gap-3">
                <code className="rounded-xl bg-cream px-4 py-2 font-mono text-lg font-bold tracking-wider">{profile.ownership_code}</code>
                <CopyButton text={profile.ownership_code} label="Copy code" />
              </div>
            ) : (
              <Alert tone="info">Your code appears here once your profile is saved.</Alert>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
