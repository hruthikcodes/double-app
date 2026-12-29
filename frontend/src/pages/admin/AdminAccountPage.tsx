import { type ReactNode, useState } from "react";
import { Link, useParams } from "react-router";

import {
  Alert,
  BackLink,
  Badge,
  Button,
  Card,
  CardHeader,
  PageHeader,
  Pager,
  QueryState,
  StatusBadge,
  TextField,
  useToast,
} from "@/components/ui";
import { AccountActions } from "@/features/accounts/AccountActions";
import { type AccountDetails, useAccount, useAccountNotifications, useUpdateDetails } from "@/features/accounts/api";
import { YourPasswordField } from "@/features/accounts/fields";
import { OpenAccountButton } from "@/features/accounts/OpenAccountButton";
import { ActivityCard } from "@/features/activity/ActivityList";
import { errorMessage } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { type Account, ROLE_LABEL } from "@/lib/types";

function DetailsCard({ account }: { account: Account }) {
  const [name, setName] = useState(account.full_name);
  const [phone, setPhone] = useState(account.phone ?? "");
  const [email, setEmail] = useState(account.email);
  const [password, setPassword] = useState("");
  const update = useUpdateDetails(account.id);
  const toast = useToast();
  const newEmail = email.trim().toLowerCase() !== account.email;
  const changes: AccountDetails = {
    ...(name.trim() !== account.full_name && { full_name: name.trim() }),
    ...(phone.trim() !== (account.phone ?? "") && { phone: phone.trim() || null }),
    ...(newEmail && { email: email.trim(), your_password: password }),
  };
  const ready = Object.keys(changes).length > 0 && name.trim() && email.trim() && (!newEmail || password);
  return (
    <Card>
      <CardHeader title="Details" />
      <form
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!ready) return;
          update.mutate(changes, {
            onSuccess: (saved) => {
              toast.success("Details saved.");
              setPhone(saved.phone ?? "");
              setPassword("");
            },
          });
        }}
      >
        <TextField label="Name" autoComplete="off" maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
        <TextField label="Mobile number" type="tel" autoComplete="off" optional value={phone} onChange={(e) => setPhone(e.target.value)} />
        <TextField
          label="Email"
          type="email"
          autoComplete="off"
          hint={newEmail ? "They log in with the new address from now on, and have to confirm it again." : "They log in with it."}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        {newEmail && <YourPasswordField value={password} onChange={setPassword} />}
        {update.isError && <Alert tone="error">{errorMessage(update.error)}</Alert>}
        <Button type="submit" className="self-start" disabled={!ready} loading={update.isPending}>
          Save
        </Button>
      </form>
    </Card>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="font-semibold">{children}</dd>
    </div>
  );
}

const onOff = (on: boolean) => (on ? "On" : "Off");

function AboutCard({ account: a }: { account: Account }) {
  return (
    <Card>
      <CardHeader title="About this account" />
      <dl className="grid grid-cols-2 gap-4">
        {a.business && (
          <Row label="Business">
            <Link to={`/admin/businesses/${a.business.id}`} className="text-forest underline">
              {a.business.name}
            </Link>{" "}
            {a.business.status === "suspended" && <StatusBadge status="suspended" />}
          </Row>
        )}
        {a.creator && (
          <Row label="Page">
            <Link to={`/admin/verification/${a.creator.id}`} className="text-forest underline">
              @{a.creator.handle}
            </Link>{" "}
            <StatusBadge status={a.creator.verification_status} />
          </Row>
        )}
        {a.branches.length > 0 && (
          <Row label="Works at">
            {a.branches.map((b) => (
              <Link key={b.id} to={`/admin/businesses/${b.business_id}`} className="block text-forest underline">
                {b.business_name}, {b.name}
              </Link>
            ))}
          </Row>
        )}
        <Row label="Joined">{formatDate(a.created_at)}</Row>
        <Row label="Last login">{a.last_login_at ? formatDateTime(a.last_login_at) : "Never"}</Row>
        <Row label="Email confirmed">{a.email_confirmed ? "Yes" : "Not yet"}</Row>
        <Row label="Updates by email">{onOff(a.email_updates)}</Row>
        <Row label="Updates on WhatsApp">{onOff(a.whatsapp_updates)}</Row>
      </dl>
      <h3 className="mb-1 mt-5 font-bold">Logged in on</h3>
      {a.devices.length === 0 ? (
        <p className="text-sm text-muted">No devices right now.</p>
      ) : (
        <ul className="divide-y divide-line text-sm">
          {a.devices.map((d) => (
            <li key={`${d.name}:${d.since}`} className="flex flex-wrap justify-between gap-x-3 py-2">
              <span className="font-semibold">{d.name}</span>
              <span className="text-muted">
                since {formatDate(d.since)}, last used {formatDateTime(d.last_used_at)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function NotificationsCard({ id }: { id: string }) {
  const [page, setPage] = useState(1);
  const notifications = useAccountNotifications(id, page);
  return (
    <Card>
      <CardHeader title="What NextBanyan told them" />
      <QueryState query={notifications}>
        {(data) =>
          data.items.length === 0 ? (
            <p className="text-sm text-muted">Nothing yet.</p>
          ) : (
            <>
              <ul className="divide-y divide-line">
                {data.items.map((n) => (
                  <li key={n.id} className="py-3 first:pt-0">
                    <p className="font-semibold">{n.title}</p>
                    {n.body && <p className="whitespace-pre-line text-sm text-muted">{n.body}</p>}
                    <p className="mt-1 text-xs text-muted">
                      {formatDateTime(n.created_at)} · {n.read_at ? `read ${formatDateTime(n.read_at)}` : "not read in the app"}
                    </p>
                  </li>
                ))}
              </ul>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </Card>
  );
}

export default function AdminAccountPage() {
  const { id = "" } = useParams();
  const account = useAccount(id);
  return (
    <>
      <BackLink to="/admin/users">Accounts</BackLink>
      <QueryState query={account}>
        {(a) => (
          <>
            <PageHeader
              title={a.full_name}
              description={[a.email, a.belongs_to].filter(Boolean).join(" · ")}
              eyebrow={ROLE_LABEL[a.role]}
              action={
                <>
                  {!a.is_active && <Badge tone="coral">Disabled</Badge>}
                  {a.is_active && a.role !== "admin" && <OpenAccountButton userId={a.id} name={a.full_name} />}
                </>
              }
            />
            {a.login_paused_until && (
              <div className="mb-5">
                <Alert tone="warn" title={`Login paused until ${formatDateTime(a.login_paused_until)}`}>
                  Someone typed a wrong password too often. If it was them, “Sign out everywhere” lets them try again now, and a password link
                  helps if they forgot it.
                </Alert>
              </div>
            )}
            <div className="grid items-start gap-5 lg:grid-cols-2">
              <div className="flex flex-col gap-5">
                <DetailsCard key={a.id} account={a} />
                <AboutCard account={a} />
              </div>
              <div className="flex flex-col gap-5">
                <AccountActions account={a} />
                <NotificationsCard id={a.id} />
              </div>
            </div>
            <div className="mt-5">
              <ActivityCard filters={{ user_id: a.id }} description="What they did, and what was done to their account." />
            </div>
          </>
        )}
      </QueryState>
    </>
  );
}
