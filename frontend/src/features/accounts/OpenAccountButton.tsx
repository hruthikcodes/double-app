import { type ReactNode, useState } from "react";

import { Alert, Button, ConfirmDialog } from "@/components/ui";
import { useAdminInfluencer } from "@/features/admin/api";
import { useOpenAccount } from "@/features/auth/api";
import { errorMessage } from "@/lib/api";

/** Lets an admin use someone's account, starting at `then` or their home page. */
export function OpenAccountButton({
  userId,
  name,
  then,
  children = "Open account",
  variant = "primary",
  size = "md",
}: {
  userId: string;
  name: string;
  then?: string;
  children?: ReactNode;
  variant?: "primary" | "secondary";
  size?: "sm" | "md";
}) {
  const [asking, setAsking] = useState(false);
  const open = useOpenAccount();
  return (
    <>
      <Button variant={variant} size={size} onClick={() => setAsking(true)}>
        {children}
      </Button>
      <ConfirmDialog
        open={asking}
        title={`Open ${name}'s account?`}
        confirmLabel="Open it"
        loading={open.isPending || open.isSuccess}
        onCancel={() => setAsking(false)}
        onConfirm={() => open.mutate({ id: userId, then })}
      >
        <p>
          You see and do everything as they would, for up to an hour. What you do is recorded under your own name, and they get a notice
          that the NextBanyan team opened their account.
        </p>
        {open.isError && (
          <div className="mt-3 text-ink">
            <Alert tone="error">{errorMessage(open.error)}</Alert>
          </div>
        )}
      </ConfirmDialog>
    </>
  );
}

/** The same for a creator, on pages that only know their page. For admins only. */
export function OpenCreatorButton({ profileId, then, children }: { profileId: string; then: string; children: ReactNode }) {
  const creator = useAdminInfluencer(profileId).data;
  if (!creator) return null;
  return (
    <OpenAccountButton userId={creator.user_id} name={creator.user_full_name} then={then} variant="secondary" size="sm">
      {children}
    </OpenAccountButton>
  );
}
