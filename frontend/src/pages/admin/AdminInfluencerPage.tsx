import { useState } from "react";
import { Link, useParams } from "react-router";

import { Alert, Button, Card, CardHeader, PageHeader, QueryState, StatusBadge, TextAreaField, useToast } from "@/components/ui";
import { useAdminInfluencer, useDecideVerification } from "@/features/admin/api";
import { insightsUrl } from "@/features/influencer/api";
import { AudienceSummary } from "@/features/influencer/AudienceSummary";
import { errorMessage } from "@/lib/api";
import { formatDateTime, formatNumber } from "@/lib/format";

export default function AdminInfluencerPage() {
  const { id = "" } = useParams();
  const query = useAdminInfluencer(id);
  const decide = useDecideVerification(id);
  const toast = useToast();
  const [note, setNote] = useState("");

  return (
    <QueryState query={query}>
      {(p) => (
        <>
          <Link to="/admin/verification" className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
            ← Verification queue
          </Link>
          <PageHeader
            title={p.display_name}
            description={`@${p.handle} · ${p.user_full_name} · ${p.user_email}`}
            action={<StatusBadge status={p.verification_status} />}
          />
          <div className="grid gap-5 lg:grid-cols-[1.2fr_1fr]">
            <div className="flex flex-col gap-5">
              <Card>
                <CardHeader title="Profile" />
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="text-muted">Followers</dt>
                    <dd className="font-bold">{formatNumber(p.follower_count)}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Platform</dt>
                    <dd className="font-bold capitalize">{p.platform}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Topics</dt>
                    <dd className="font-bold capitalize">{p.niches.join(", ")}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Home city</dt>
                    <dd className="font-bold">{p.home_city?.name ?? "—"}</dd>
                  </div>
                  <div className="col-span-2">
                    <dt className="text-muted">Profile link</dt>
                    <dd className="truncate font-bold">
                      {p.profile_url ? (
                        <a href={p.profile_url} target="_blank" rel="noreferrer noopener" className="text-forest underline">
                          {p.profile_url}
                        </a>
                      ) : (
                        "—"
                      )}
                    </dd>
                  </div>
                  <div className="col-span-2">
                    <dt className="text-muted">Submitted</dt>
                    <dd className="font-bold">{formatDateTime(p.submitted_at)}</dd>
                  </div>
                </dl>
              </Card>
              <Card>
                <CardHeader title="Audience the influencer entered" />
                <AudienceSummary audience={p.audience} />
              </Card>
            </div>
            <div className="flex flex-col gap-5">
              <Card>
                <CardHeader title="Insights screenshot" description="Compare it with the numbers on the left." />
                {p.has_insights ? (
                  <a href={insightsUrl(p.id)} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-2xl border border-line bg-cream">
                    <img src={insightsUrl(p.id)} alt={`Insights screenshot from @${p.handle}`} className="max-h-[32rem] w-full object-contain" />
                    <span className="block px-3 py-2 text-xs text-muted">Open full size</span>
                  </a>
                ) : (
                  <Alert tone="warn">No screenshot uploaded yet.</Alert>
                )}
              </Card>
              <Card>
                <CardHeader title="Decision" />
                {p.verification_note && (
                  <p className="mb-3 text-sm text-muted">
                    Last note: <span className="text-ink">{p.verification_note}</span>
                  </p>
                )}
                <TextAreaField
                  label="Note to the influencer"
                  hint="Required when rejecting. Tell them exactly what to fix."
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
                {decide.isError && (
                  <div className="mt-3">
                    <Alert tone="error">{errorMessage(decide.error)}</Alert>
                  </div>
                )}
                <div className="mt-4 flex flex-wrap gap-2">
                  <Button
                    loading={decide.isPending && decide.variables?.status === "verified"}
                    onClick={() =>
                      decide.mutate(
                        { status: "verified", note: note || undefined },
                        { onSuccess: () => toast.success(`@${p.handle} is verified.`) },
                      )
                    }
                  >
                    Approve
                  </Button>
                  <Button
                    variant="danger"
                    disabled={!note.trim()}
                    loading={decide.isPending && decide.variables?.status === "rejected"}
                    onClick={() =>
                      decide.mutate({ status: "rejected", note }, { onSuccess: () => toast.success("Sent back with your note.") })
                    }
                  >
                    Reject
                  </Button>
                </div>
              </Card>
            </div>
          </div>
        </>
      )}
    </QueryState>
  );
}
