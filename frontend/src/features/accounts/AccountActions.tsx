import { type ReactNode, useState } from "react";
import { Link, useNavigate } from "react-router";

import { Alert, Button, Card, CardHeader, CopyButton, Dialog, FormDialog, TextField, useToast } from "@/components/ui";
import { formatDateTime } from "@/lib/format";
import type { Account } from "@/lib/types";

import { useDeleteAccount, usePasswordLink, useSendMessage, useSetActive, useSignOut } from "./api";
import { isMessage, MessageFields, YourPasswordField } from "./fields";

type DialogProps = { account: Account; onClose: () => void };

function MessageDialog({ account, onClose }: DialogProps) {
  const [message, setMessage] = useState({ title: "", body: "" });
  const send = useSendMessage(account.id);
  const toast = useToast();
  return (
    <FormDialog
      title={`Message ${account.full_name}`}
      submitLabel="Send"
      disabled={!isMessage(message)}
      loading={send.isPending}
      error={send.error}
      onClose={onClose}
      onSubmit={() =>
        send.mutate(message, {
          onSuccess: () => {
            toast.success("Message sent.");
            onClose();
          },
        })
      }
    >
      <p className="text-muted">They get it in the app, and by email if they turned that on.</p>
      <MessageFields value={message} onChange={setMessage} />
    </FormDialog>
  );
}

function PasswordLinkDialog({ account, onClose }: DialogProps) {
  const [password, setPassword] = useState("");
  const create = usePasswordLink(account.id);
  if (create.isSuccess)
    return (
      <Dialog open onClose={onClose} title="Password link" footer={<Button onClick={onClose}>Done</Button>}>
        <p>
          Send this to {account.full_name}. They choose a new password with it. It works once, until {formatDateTime(create.data.expires_at)}.
        </p>
        <p className="mt-3 break-all rounded-xl bg-cream px-3 py-2 font-mono text-ink">{create.data.url}</p>
        <div className="mt-3">
          <CopyButton text={create.data.url} label="Copy link" variant="primary" />
        </div>
      </Dialog>
    );
  return (
    <FormDialog
      title={`Create a password link for ${account.full_name}?`}
      submitLabel="Create link"
      disabled={!password}
      loading={create.isPending}
      error={create.error}
      onClose={onClose}
      onSubmit={() => create.mutate(password)}
    >
      <p className="text-muted">
        Whoever has the link can choose a new password and log in. So make sure it's really them who asked: call the number you know.
      </p>
      <YourPasswordField value={password} onChange={setPassword} />
    </FormDialog>
  );
}

function SignOutDialog({ account, onClose }: DialogProps) {
  const signOut = useSignOut(account.id);
  const toast = useToast();
  return (
    <FormDialog
      title={`Sign ${account.full_name} out everywhere?`}
      submitLabel="Sign out"
      loading={signOut.isPending}
      error={signOut.error}
      onClose={onClose}
      onSubmit={() =>
        signOut.mutate(undefined, {
          onSuccess: () => {
            toast.success("Signed out on all devices.");
            onClose();
          },
        })
      }
    >
      <p className="text-muted">
        They have to log in again on every device. Their password stays the same: if someone else knows it, create a password link too.
      </p>
    </FormDialog>
  );
}

function StatusDialog({ account, onClose }: DialogProps) {
  const [reason, setReason] = useState("");
  const change = useSetActive(account.id);
  const toast = useToast();
  const disabling = account.is_active;
  return (
    <FormDialog
      title={`${disabling ? "Disable" : "Enable"} ${account.full_name}'s account?`}
      submitLabel={disabling ? "Disable" : "Enable"}
      danger={disabling}
      loading={change.isPending}
      error={change.error}
      onClose={onClose}
      onSubmit={() =>
        change.mutate(
          { is_active: !disabling, reason: reason.trim() || null },
          {
            onSuccess: () => {
              toast.success(disabling ? "Account disabled." : "Account enabled again.");
              onClose();
            },
          },
        )
      }
    >
      {disabling ? (
        <>
          <p className="text-muted">
            They're signed out right away and can't log in until you enable the account again.
            {(account.creator || account.business) && " What's already running goes on."}
            {account.creator && " Their public page is hidden, and their live deals and bookings stay until you end them."}
            {account.business && (
              <>
                {" "}
                To stop the campaigns of {account.business.name} too,{" "}
                <Link to={`/admin/businesses/${account.business.id}`} className="font-semibold text-forest underline">
                  suspend the business
                </Link>
                .
              </>
            )}
          </p>
          <TextField
            label="Reason"
            optional
            maxLength={300}
            hint="Only the NextBanyan team sees it."
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </>
      ) : (
        <p className="text-muted">They can log in again with the same password.</p>
      )}
    </FormDialog>
  );
}

function DeleteDialog({ account, onClose }: DialogProps) {
  const [password, setPassword] = useState("");
  const remove = useDeleteAccount(account.id);
  const toast = useToast();
  const navigate = useNavigate();
  return (
    <FormDialog
      title={`Delete ${account.full_name}'s account?`}
      submitLabel="Delete for good"
      danger
      disabled={!password}
      loading={remove.isPending}
      error={remove.error}
      onClose={onClose}
      onSubmit={() =>
        remove.mutate(password, {
          onSuccess: () => {
            toast.success("Account deleted.");
            navigate("/admin/users", { replace: true });
          },
        })
      }
    >
      <p className="text-muted">
        This can't be undone. It only works for accounts without campaigns, deals, bills or payments, because those records have to stay.
        {account.business && ` ${account.business.name}, its branches and its staff accounts are deleted too.`}
        {account.creator && ` The page @${account.creator.handle} is deleted too.`}
      </p>
      <YourPasswordField value={password} onChange={setPassword} />
    </FormDialog>
  );
}

const DIALOGS = {
  message: MessageDialog,
  link: PasswordLinkDialog,
  signOut: SignOutDialog,
  status: StatusDialog,
  delete: DeleteDialog,
};

function Action({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0">
      <div className="min-w-0 flex-1 basis-48">
        <p className="font-semibold">{title}</p>
        <p className="text-sm text-muted">{text}</p>
      </div>
      {children}
    </li>
  );
}

/** What an admin can do about someone's account, besides opening it. */
export function AccountActions({ account }: { account: Account }) {
  const [open, setOpen] = useState<keyof typeof DIALOGS | null>(null);
  const OpenDialog = open && DIALOGS[open];
  if (account.is_you)
    return (
      <Card>
        <CardHeader title="This is you" />
        <Alert tone="info">
          Change your password on{" "}
          <Link to="/app/account" className="font-semibold underline">
            your account page
          </Link>
          . You can't disable or delete your own account, so there's always an admin left. Another admin can.
        </Alert>
      </Card>
    );
  return (
    <Card>
      <CardHeader
        title="Actions"
        description={`Everything you do here is recorded.${account.role === "admin" ? " Admin accounts can't be opened or deleted." : ""}`}
      />
      <ul className="divide-y divide-line">
        <Action title="Message" text="In the app, and by email if they turned that on.">
          <Button size="sm" variant="secondary" onClick={() => setOpen("message")}>
            Write
          </Button>
        </Action>
        {account.is_active && (
          <Action title="Forgotten password" text="A link they can choose a new password with.">
            <Button size="sm" variant="secondary" onClick={() => setOpen("link")}>
              Create link
            </Button>
          </Action>
        )}
        {(account.devices.length > 0 || account.login_paused_until) && (
          <Action title="Sign out everywhere" text="Also lets them try again after too many wrong passwords.">
            <Button size="sm" variant="secondary" onClick={() => setOpen("signOut")}>
              Sign out
            </Button>
          </Action>
        )}
        <Action
          title={account.is_active ? "Disable the account" : "Enable the account"}
          text={account.is_active ? "Nobody can log in to it until you enable it again." : "They can log in again."}
        >
          <Button size="sm" variant={account.is_active ? "danger" : "primary"} onClick={() => setOpen("status")}>
            {account.is_active ? "Disable" : "Enable"}
          </Button>
        </Action>
        {account.role !== "admin" && (
          <Action title="Delete the account" text="For accounts that were never used for anything.">
            <Button size="sm" variant="ghost" onClick={() => setOpen("delete")}>
              Delete
            </Button>
          </Action>
        )}
      </ul>
      {OpenDialog && <OpenDialog account={account} onClose={() => setOpen(null)} />}
    </Card>
  );
}
