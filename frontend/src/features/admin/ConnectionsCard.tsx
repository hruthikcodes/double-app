import { Badge, Button, Card, CardHeader, QueryState, useToast } from "@/components/ui";
import { useConnections, useSendTestEmail } from "@/features/admin/api";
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
};

function Row({ connection }: { connection: Connection }) {
  const test = useSendTestEmail();
  const toast = useToast();
  const { name, on, off } = TEXT[connection.key];
  return (
    <li className="flex flex-wrap items-start justify-between gap-3 py-4 first:pt-0 last:pb-0">
      <div className="min-w-0 max-w-xl">
        <p className="flex items-center gap-2 font-bold">
          {name}
          {connection.is_on ? connection.problem ? <Badge tone="coral">Not working</Badge> : <Badge tone="green">On</Badge> : <Badge>Not set up</Badge>}
        </p>
        <p className="text-sm text-muted">{connection.is_on ? on : off}</p>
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
