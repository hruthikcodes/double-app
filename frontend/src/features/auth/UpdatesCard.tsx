import { useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { useEffect, useState } from "react";
import { Link } from "react-router";

import { Alert, Button, buttonClasses, Card, CardHeader, CheckboxField, useToast } from "@/components/ui";
import {
  meKey,
  useConnectWhatsapp,
  useDisconnectWhatsapp,
  useMe,
  useSendConfirmation,
  useSwitchUpdates,
} from "@/features/auth/api";
import { errorMessage } from "@/lib/api";
import type { Updates } from "@/lib/types";

function EmailRow({ email, updates }: { email: string; updates: Updates }) {
  const send = useSendConfirmation();
  const change = useSwitchUpdates();
  const toast = useToast();
  if (updates.email_confirmed) {
    return (
      <CheckboxField
        label="Email me"
        hint={`Sent to ${email}. When a lot happens at once, you get one email.`}
        checked={updates.email_on}
        disabled={change.isPending}
        onChange={(e) => change.mutate({ email_on: e.target.checked }, { onError: (err) => toast.error(errorMessage(err)) })}
      />
    );
  }
  return (
    <div>
      <p className="font-medium">Email</p>
      {send.isSuccess ? (
        <div className="mt-2">
          <Alert tone="success">{send.data.message}</Alert>
        </div>
      ) : (
        <>
          <p className="text-sm text-muted">Confirm {email} first, so we know it reaches you.</p>
          <Button
            size="sm"
            className="mt-3"
            loading={send.isPending}
            onClick={() => send.mutate(undefined, { onError: (err) => toast.error(errorMessage(err)) })}
          >
            Email me a link
          </Button>
        </>
      )}
    </div>
  );
}

function WhatsappRow({ updates }: { updates: Updates }) {
  const connect = useConnectWhatsapp();
  const disconnect = useDisconnectWhatsapp();
  const change = useSwitchUpdates();
  const toast = useToast();
  const qc = useQueryClient();
  const [chatUrl, setChatUrl] = useState<string | null>(null);
  const onError = (err: unknown) => toast.error(errorMessage(err));

  // The number is linked when their message reaches us, so look again while they're in WhatsApp.
  const waiting = chatUrl != null && !updates.whatsapp_number;
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => void qc.invalidateQueries({ queryKey: meKey }), 4000);
    return () => clearInterval(timer);
  }, [waiting, qc]);

  if (updates.whatsapp_number) {
    return (
      <div>
        <CheckboxField
          label="Message me on WhatsApp"
          hint={`Sent to ${updates.whatsapp_number}. Only what needs your answer or is about money. Reply STOP there at any time.`}
          checked={updates.whatsapp_on}
          disabled={change.isPending}
          onChange={(e) => change.mutate({ whatsapp_on: e.target.checked }, { onError })}
        />
        <Button
          variant="ghost"
          size="sm"
          className="mt-1"
          loading={disconnect.isPending}
          onClick={() => disconnect.mutate(undefined, { onSuccess: () => setChatUrl(null), onError })}
        >
          Remove this number
        </Button>
      </div>
    );
  }
  return (
    <div>
      <p className="font-medium">WhatsApp</p>
      {chatUrl ? (
        <>
          <p className="text-sm text-muted">
            WhatsApp opens with a message to NextBanyan. Send it as it is, from the number you want updates on.
          </p>
          <a href={chatUrl} target="_blank" rel="noreferrer" className={clsx(buttonClasses("primary", "sm"), "mt-3")}>
            Open WhatsApp
          </a>
          <p role="status" className="mt-2 text-sm text-muted">
            Waiting for your message…
          </p>
        </>
      ) : (
        <>
          <p className="text-sm text-muted">Offers and payments on your phone. You send us one message to connect your number.</p>
          <Button
            size="sm"
            className="mt-3"
            loading={connect.isPending}
            onClick={() => connect.mutate(undefined, { onSuccess: ({ url }) => setChatUrl(url), onError })}
          >
            Connect WhatsApp
          </Button>
        </>
      )}
    </div>
  );
}

/** Where updates go besides the app. Hidden until NextBanyan's email or WhatsApp is set up. */
export function UpdatesCard() {
  const me = useMe().data;
  if (!me || !(me.updates.email_available || me.updates.whatsapp_available)) return null;
  return (
    <Card>
      <CardHeader title="Updates" description="Offers, approvals and payments, sent to you as they happen." />
      <div className="flex flex-col gap-6">
        {me.updates.email_available && <EmailRow email={me.user.email} updates={me.updates} />}
        {me.updates.whatsapp_available && <WhatsappRow updates={me.updates} />}
      </div>
    </Card>
  );
}

/** On the pages people open first: offers expire, so it matters that we can reach them. */
export function ConfirmEmailNotice() {
  const me = useMe().data;
  if (!me?.updates.email_available || me.updates.email_confirmed || me.opened_by) return null;
  return (
    <div className="mb-5">
      <Alert tone="info">
        Confirm your email so you hear about offers and payments right away.{" "}
        <Link to="/app/account" className="font-semibold underline underline-offset-4">
          Open your account
        </Link>
      </Alert>
    </div>
  );
}
