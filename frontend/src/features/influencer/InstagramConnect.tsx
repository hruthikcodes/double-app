import { Alert, Button, useToast } from "@/components/ui";
import { useConnectInstagram, useDisconnectInstagram } from "@/features/influencer/api";
import { errorMessage } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { InfluencerProfile } from "@/lib/types";

export function ConnectButton({ label = "Connect Instagram" }: { label?: string }) {
  const connect = useConnectInstagram();
  const toast = useToast();
  return (
    <Button loading={connect.isPending} onClick={() => connect.mutate(undefined, { onError: (e) => toast.error(errorMessage(e)) })}>
      {label}
    </Button>
  );
}

/** Connect, reconnect or disconnect the page's Instagram account. */
export function InstagramConnect({ profile }: { profile: InfluencerProfile }) {
  const { username, synced_at, needs_login, available } = profile.instagram;
  const disconnect = useDisconnectInstagram();
  const toast = useToast();

  if (!username)
    return (
      <div className="rounded-2xl bg-cream p-4">
        <p className="font-bold">{profile.ownership_verified_at ? "Skip the screenshots" : "Quickest: log in to Instagram"}</p>
        <p className="mb-3 mt-1 text-sm text-muted">
          Your follower count and campaign results then come from Instagram by themselves. NextBanyan can only read your
          profile and your posts' numbers: it can't post or see messages. Works with Business and Creator accounts.
        </p>
        <ConnectButton />
      </div>
    );

  return (
    <div className="flex flex-col gap-3">
      {needs_login ? (
        <Alert tone="info" title="Connect Instagram again">
          Instagram ended our access to @{username}, so your numbers have stopped updating.
        </Alert>
      ) : (
        <p className="text-sm">
          Connected to Instagram as <span className="font-bold">@{username}</span>. Your follower count and campaign results come
          from there. <span className="text-muted">Last read {formatDateTime(synced_at)}.</span>
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {needs_login && available && <ConnectButton label="Connect again" />}
        <Button
          variant="secondary"
          loading={disconnect.isPending}
          onClick={() =>
            disconnect.mutate(undefined, {
              onSuccess: () => toast.success("Instagram is disconnected."),
              onError: (e) => toast.error(errorMessage(e)),
            })
          }
        >
          Disconnect
        </Button>
      </div>
    </div>
  );
}
