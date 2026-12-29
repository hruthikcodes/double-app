import { useState } from "react";
import { Link } from "react-router";

import {
  Alert,
  Badge,
  Button,
  CardList,
  ChipGroup,
  CopyButton,
  Dialog,
  EmptyState,
  FormDialog,
  PageHeader,
  Pager,
  QueryState,
  SearchField,
  SelectField,
  Tabs,
  TextField,
  useToast,
} from "@/components/ui";
import { type AccountSort, useAccounts, useCreateAccount, useMessageEveryone } from "@/features/accounts/api";
import { isMessage, MessageFields, YourPasswordField } from "@/features/accounts/fields";
import { useBusinessOptions } from "@/features/admin/api";
import { useBusinessById } from "@/features/business/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import { ROLE_LABEL, type Role } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

const ROLES: { value: Role | ""; label: string }[] = [
  { value: "", label: "Everyone" },
  { value: "business_owner", label: "Business owners" },
  { value: "business_staff", label: "Counter staff" },
  { value: "influencer", label: "Creators" },
  { value: "admin", label: "Admins" },
];

const ROLE_HINT: Record<Role, string> = {
  business_owner: "They add their business when they first log in.",
  business_staff: "They can only redeem codes, at the branches you choose.",
  influencer: "They fill in their page when they first log in.",
  admin: "They can see and do everything you can. Only for people you trust completely.",
};

function StaffBranches({ value, onChange }: { value: string[]; onChange: (ids: string[]) => void }) {
  const [businessId, setBusinessId] = useState("");
  const businesses = useBusinessOptions();
  const business = useBusinessById(businessId);
  return (
    <>
      <SelectField
        label="Works at"
        value={businessId}
        onChange={(e) => {
          setBusinessId(e.target.value);
          onChange([]);
        }}
      >
        <option value="">Choose a business…</option>
        {businesses.data?.items.map((b) => (
          <option key={b.id} value={b.id}>
            {b.name}
          </option>
        ))}
      </SelectField>
      {business.data && (
        <ChipGroup
          legend="Branches"
          options={business.data.branches.map((b) => ({ value: b.id, label: b.name }))}
          value={value}
          onChange={onChange}
          hint={business.data.branches.length === 0 ? "This business has no branch yet. Add one first." : undefined}
        />
      )}
    </>
  );
}

function AddAccountDialog({ onClose }: { onClose: () => void }) {
  const [role, setRole] = useState<Role>("business_owner");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [branches, setBranches] = useState<string[]>([]);
  const [password, setPassword] = useState("");
  const create = useCreateAccount();

  if (create.isSuccess) {
    const { account, temporary_password } = create.data;
    const login = `Log in to NextBanyan at ${window.location.origin}/login\nEmail: ${account.email}\nPassword: ${temporary_password}\nChange the password after you log in.`;
    return (
      <Dialog open onClose={onClose} title="Account added" footer={<Button onClick={onClose}>Done</Button>}>
        <p>Send {account.full_name} their login. The password is only shown now.</p>
        <pre className="mt-3 whitespace-pre-wrap break-words rounded-xl bg-cream px-3 py-2 font-sans text-ink">{login}</pre>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <CopyButton text={login} label="Copy" variant="primary" />
          <Link to={`/admin/users/${account.id}`} className="font-semibold text-forest underline">
            Open the account page
          </Link>
        </div>
      </Dialog>
    );
  }
  const missing =
    !name.trim() || !/^\S+@\S+\.\S+$/.test(email.trim()) || (role === "business_staff" && !branches.length) || (role === "admin" && !password);
  return (
    <FormDialog
      title="Add an account"
      submitLabel="Add account"
      disabled={missing}
      loading={create.isPending}
      error={create.error}
      onClose={onClose}
      onSubmit={() =>
        create.mutate({
          role,
          full_name: name.trim(),
          email: email.trim(),
          phone: phone.trim() || null,
          branch_ids: role === "business_staff" ? branches : [],
          your_password: role === "admin" ? password : null,
        })
      }
    >
      <SelectField label="Kind of account" hint={ROLE_HINT[role]} value={role} onChange={(e) => setRole(e.target.value as Role)}>
        {ROLES.filter((r) => r.value).map((r) => (
          <option key={r.value} value={r.value}>
            {ROLE_LABEL[r.value as Role]}
          </option>
        ))}
      </SelectField>
      <TextField label="Name" autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
      <TextField label="Email" type="email" autoComplete="off" hint="They log in with it." value={email} onChange={(e) => setEmail(e.target.value)} />
      <TextField label="Mobile number" type="tel" autoComplete="off" optional value={phone} onChange={(e) => setPhone(e.target.value)} />
      {role === "business_staff" && <StaffBranches value={branches} onChange={setBranches} />}
      {role === "admin" && <YourPasswordField value={password} onChange={setPassword} />}
    </FormDialog>
  );
}

const AUDIENCES: { value: Role | ""; label: string }[] = [
  { value: "", label: "Everyone" },
  { value: "business_owner", label: "All business owners" },
  { value: "influencer", label: "All creators" },
  { value: "business_staff", label: "All counter staff" },
];

function MessageEveryoneDialog({ onClose }: { onClose: () => void }) {
  const [role, setRole] = useState<Role | "">("");
  const [message, setMessage] = useState({ title: "", body: "" });
  const [password, setPassword] = useState("");
  const send = useMessageEveryone();
  const toast = useToast();
  return (
    <FormDialog
      title="Message many people"
      submitLabel="Send"
      disabled={!isMessage(message) || !password}
      loading={send.isPending}
      error={send.error}
      onClose={onClose}
      onSubmit={() =>
        send.mutate(
          { ...message, role: role || null, your_password: password },
          {
            onSuccess: ({ people }) => {
              toast.success(`Sent to ${formatNumber(people)} ${people === 1 ? "person" : "people"}.`);
              onClose();
            },
          },
        )
      }
    >
      <Alert tone="warn">A message can't be taken back. People get it in the app, and by email if they turned that on.</Alert>
      <SelectField label="To" value={role} onChange={(e) => setRole(e.target.value as Role | "")}>
        {AUDIENCES.map((a) => (
          <option key={a.value} value={a.value}>
            {a.label}
          </option>
        ))}
      </SelectField>
      <MessageFields value={message} onChange={setMessage} />
      <YourPasswordField value={password} onChange={setPassword} />
    </FormDialog>
  );
}

export default function AdminAccountsPage() {
  const { get, set, page, setPage } = useListParams();
  const q = get("q");
  const role = get("role") as Role | "";
  const active = get("active");
  const sort = get("sort") as AccountSort | "";
  const accounts = useAccounts({ q, role, active, sort, page });
  const [dialog, setDialog] = useState<"add" | "message" | null>(null);

  return (
    <>
      <PageHeader
        title="Accounts"
        description="Everyone who can log in. Open one to help with it, or to use it as they would."
        action={
          <>
            <Button variant="secondary" onClick={() => setDialog("message")}>
              Message many
            </Button>
            <Button onClick={() => setDialog("add")}>Add account</Button>
          </>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Kind of account" tabs={ROLES} value={role} onChange={(value) => set({ role: value })} />
        <SearchField label="Search accounts" placeholder="Name, email or mobile number" value={q} onChange={(value) => set({ q: value })} />
        <div className="grid w-full grid-cols-2 gap-3 sm:flex sm:w-auto">
          <SelectField label="Status" hideLabel className="sm:w-40" value={active} onChange={(e) => set({ active: e.target.value })}>
            <option value="">Any status</option>
            <option value="true">Enabled</option>
            <option value="false">Disabled</option>
          </SelectField>
          <SelectField label="Order" hideLabel className="sm:w-40" value={sort} onChange={(e) => set({ sort: e.target.value })}>
            <option value="">Newest first</option>
            <option value="last_login">Last login</option>
            <option value="name">By name</option>
          </SelectField>
        </div>
      </div>
      <QueryState query={accounts}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState title="No accounts found" description="Try another name, or part of the email." />
          ) : (
            <>
              <CardList>
                {data.items.map((a) => (
                  <li key={a.id}>
                    <Link to={`/admin/users/${a.id}`} className="flex flex-wrap items-center gap-3 px-5 py-4 hover:bg-cream">
                      <div className="min-w-0 flex-1 basis-56">
                        <p className="font-bold">
                          {a.full_name} {a.belongs_to && <span className="font-normal text-muted">· {a.belongs_to}</span>}
                        </p>
                        <p className="break-words text-sm text-muted">
                          {a.email}
                          {a.phone && ` · ${a.phone}`}
                        </p>
                      </div>
                      <div className="flex flex-col gap-1 text-sm sm:items-end">
                        <span className="flex gap-1.5">
                          {!a.is_active && <Badge tone="coral">Disabled</Badge>}
                          <Badge tone={a.role === "admin" ? "dark" : "neutral"}>{ROLE_LABEL[a.role]}</Badge>
                        </span>
                        <span className="text-xs text-muted">
                          {a.last_login_at ? `Last login ${formatDateTime(a.last_login_at)}` : "Never logged in"}
                        </span>
                      </div>
                    </Link>
                  </li>
                ))}
              </CardList>
              <p className="mt-3 text-sm text-muted">
                {formatNumber(data.total)} {data.total === 1 ? "account" : "accounts"}
              </p>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {dialog === "add" && <AddAccountDialog onClose={() => setDialog(null)} />}
      {dialog === "message" && <MessageEveryoneDialog onClose={() => setDialog(null)} />}
    </>
  );
}
