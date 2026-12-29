import { Badge, Button, Card, CardHeader, QueryState, useToast } from "@/components/ui";
import { useConnections, useSendTestEmail } from "@/features/admin/api";
import { useTestPayment } from "@/features/payments/api";
import { errorMessage } from "@/lib/api";
import type { Connection } from "@/lib/types";

const TEXT: Record<Connection["key"], { name: string; on: string; off: string }> = {
  email: {
    name: "Email",
    on: "People who confirm their address get updates and password-reset links by email.",
    off: "People see updates in the app only, and you send password-reset links yourself.",
  },
  whatsapp: {
    name: "WhatsApp",
    on: "People who connect their number get offers and payments on WhatsApp.",
    off: "Nobody can connect a WhatsApp number yet.",
  },
  razorpay: {
    name: "Online payments (Razorpay)",
    on: "Brands can pay invoices and campaigns by UPI, card or net banking.",
    off: "Brands pay by bank transfer or UPI, and you record it yourself.",
  },
  instagram: {
    name: "Instagram",
    on: "Creators can log in to Instagram to prove a page is theirs. Its followers and campaign results then come from there.",
    off: "You check bio codes and insights screenshots yourself.",
  },
};

function State({ connection: c }: { connection: Connection }) {
  if (!c.is_on) return <Badge>Not set up</Badge>;
  if (c.problem) return <Badge tone="coral">Not working</Badge>;
  return c.is_test ? <Badge tone="warn">Test mode</Badge> : <Badge tone="green">On</Badge>;
}

function TestPayment() {
  const pay = useTestPayment();
  const toast = useToast();
  return (
    <Button
      variant="secondary"
      size="sm"
      loading={pay.isPending}
      onClick={() => pay.mutate(undefined, { onError: (e) => toast.error(errorMessage(e)) })}
    >
      Make a test payment
    </Button>
  );
}

function Row({ connection }: { connection: Connection }) {
  const test = useSendTestEmail();
  const toast = useToast();
  const { name, on, off } = TEXT[connection.key];
  return (
    <li className="flex flex-wrap items-start justify-between gap-3 py-4 first:pt-0 last:pb-0">
      <div className="min-w-0 max-w-xl">
        <p className="flex items-center gap-2 font-bold">
          {name}
          <State connection={connection} />
        </p>
        <p className="text-sm text-muted">
          {connection.is_on && connection.is_test ? "Set up with test keys: brands can't pay yet. Try it, then switch to live keys." : connection.is_on ? on : off}
        </p>
        {connection.problem && <p className="mt-1 break-words text-sm text-danger">{connection.problem}</p>}
      </div>
      {connection.key === "email" && connection.is_on && (
        <Button
          variant="secondary"
          size="sm"
          loading={test.isPending}
          onClick={() => test.mutate(undefined, { onSuccess: (r) => toast.success(r.message), onError: (e) => toast.error(errorMessage(e)) })}
        >
          Send me a test
        </Button>
      )}
      {connection.key === "razorpay" && connection.is_on && connection.is_test && <TestPayment />}
    </li>
  );
}

/** Which outside services work. Their keys are only ever entered on the server. */
export function ConnectionsCard() {
  const connections = useConnections();
  return (
    <Card>
      <CardHeader title="Connections" description="Set up on the server. Step by step: docs/CONNECTIONS.md in the project." />
      <QueryState query={connections}>
        {(list) => (
          <ul className="divide-y divide-line">
            {list.map((c) => (
              <Row key={c.key} connection={c} />
            ))}
          </ul>
        )}
      </QueryState>
    </Card>
  );
}
