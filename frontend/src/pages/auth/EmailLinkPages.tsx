import { useMutation } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { Alert, Button, ButtonLink } from "@/components/ui";
import { confirmEmail, unsubscribe } from "@/features/auth/api";
import { errorMessage } from "@/lib/api";
import { useLinkToken } from "@/lib/useLinkToken";

import { AuthLayout } from "./AuthLayout";

/** Pages behind links in our emails. They wait for a press: some mail apps open every link. */
function EmailLinkPage(props: { title: string; text: string; button: string; done: string; act: (token: string) => Promise<void>; next: ReactNode }) {
  const token = useLinkToken();
  const run = useMutation({ mutationFn: () => props.act(token) });
  return (
    <AuthLayout title={props.title}>
      <div className="flex flex-col gap-5">
        {run.isSuccess ? (
          <>
            <Alert tone="success">{props.done}</Alert>
            {props.next}
          </>
        ) : token ? (
          <>
            <p>{props.text}</p>
            {run.isError && <Alert tone="error">{errorMessage(run.error)}</Alert>}
            <Button size="lg" block loading={run.isPending} onClick={() => run.mutate()}>
              {props.button}
            </Button>
          </>
        ) : (
          <>
            <Alert tone="error">This link is incomplete. Open it from the email again.</Alert>
            {props.next}
          </>
        )}
      </div>
    </AuthLayout>
  );
}

const openApp = (
  <ButtonLink to="/app" size="lg" block>
    Open NextBanyan
  </ButtonLink>
);

export function ConfirmEmailPage() {
  return (
    <EmailLinkPage
      title="Confirm your email"
      text="We'll email you about offers, approvals and payments on your NextBanyan account."
      button="Confirm my email"
      done="Confirmed. You'll get updates by email from now on."
      act={confirmEmail}
      next={openApp}
    />
  );
}

export function UnsubscribePage() {
  return (
    <EmailLinkPage
      title="Turn off update emails"
      text="You'll still see everything in the app. We only email you if you ask to reset your password."
      button="Turn off emails"
      done="Done. We won't email you updates any more. You can turn them on again in your account."
      act={unsubscribe}
      next={openApp}
    />
  );
}
