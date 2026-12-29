import clsx from "clsx";
import { useState } from "react";

import { ScanIcon } from "@/components/icons";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  ConfirmDialog,
  EmptyState,
  PageHeader,
  QueryState,
  SelectField,
  StatusBadge,
  TextAreaField,
  TextField,
  useToast,
} from "@/components/ui";
import { QrScanner } from "@/features/redeem/QrScanner";
import { useLookup, useRedeem, useRedeemBranches, useRefund, useToday } from "@/features/redeem/api";
import { ApiError, errorMessage } from "@/lib/api";
import { formatINR, formatTime, rupeesToPaise } from "@/lib/format";
import { type CodeLookup, FLAG_LABELS, type RedeemBranch, type Redemption } from "@/lib/types";

const BRANCH_KEY = "double:branch";

function RedeemFlow({ branch }: { branch: RedeemBranch }) {
  const lookup = useLookup();
  const redeem = useRedeem();
  const toast = useToast();
  const [code, setCode] = useState("");
  const [scanning, setScanning] = useState(false);
  const [checked, setChecked] = useState<CodeLookup | null>(null);
  const [billNumber, setBillNumber] = useState("");
  const [amount, setAmount] = useState("");
  const [done, setDone] = useState<Redemption | null>(null);

  function reset() {
    setCode("");
    setChecked(null);
    setBillNumber("");
    setAmount("");
    setDone(null);
    lookup.reset();
    redeem.reset();
  }

  function check(value: string) {
    lookup.mutate(
      { branch_id: branch.id, code: value },
      { onSuccess: (data) => setChecked(data) },
    );
  }

  if (done) {
    const flagged = done.status === "flagged";
    return (
      <Card className={clsx("border-2", flagged ? "border-warn-soft" : "border-lime")}>
        <p className="text-sm font-semibold text-forest">{flagged ? "Saved for review" : "Code redeemed"}</p>
        <p className="mt-1 text-2xl font-extrabold">
          Bill {done.bill_number} · {formatINR(done.bill_amount_paise)}
        </p>
        <p className="mt-1 text-muted">
          {done.code} · shared by @{done.influencer_handle}
        </p>
        {flagged && (
          <div className="mt-3">
            <Alert tone="warn" title="NextBanyan will double-check this one">
              {done.flag_reasons.map((f) => FLAG_LABELS[f] ?? f).join(". ")}. The customer still gets the offer.
            </Alert>
          </div>
        )}
        <Button className="mt-5" size="lg" block onClick={reset}>
          Redeem another code
        </Button>
      </Card>
    );
  }

  if (checked) {
    const billPaise = rupeesToPaise(amount);
    const belowMin = billPaise != null && checked.min_bill_paise != null && billPaise < checked.min_bill_paise;
    const redeemError = redeem.error instanceof ApiError ? redeem.error : null;
    return (
      <Card>
        <div className="rounded-2xl bg-mint/60 p-4">
          <p className="text-sm font-semibold text-forest">Valid code · {checked.code}</p>
          <p className="mt-1 text-xl font-extrabold">{checked.offer_text}</p>
          <p className="text-sm text-muted">
            {checked.business_name} · shared by @{checked.influencer_handle}
          </p>
          {checked.min_bill_paise != null && checked.min_bill_paise > 0 && (
            <p className="mt-1 text-sm font-semibold">Minimum bill {formatINR(checked.min_bill_paise)}</p>
          )}
        </div>
        <form
          className="mt-5 flex flex-col gap-4"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            if (!billNumber.trim() || billPaise == null || billPaise <= 0 || belowMin) return;
            redeem.mutate(
              { branch_id: branch.id, code: checked.code, bill_number: billNumber, bill_amount_paise: billPaise },
              {
                onSuccess: (r) => {
                  setDone(r);
                  toast.success(`Bill ${r.bill_number} linked.`);
                },
              },
            );
          }}
        >
          {redeemError && <Alert tone="error">{redeemError.message}</Alert>}
          <TextField
            label="Bill number"
            autoComplete="off"
            autoCapitalize="characters"
            placeholder="B-1001"
            value={billNumber}
            onChange={(e) => setBillNumber(e.target.value)}
            error={redeem.isError && redeemError?.code === "duplicate_bill" ? "Already used at this branch." : undefined}
          />
          <TextField
            label="Bill amount (what the customer paid)"
            inputMode="decimal"
            prefix="₹"
            placeholder="600"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            error={
              amount && billPaise == null
                ? "Enter the amount in rupees."
                : belowMin
                  ? `This offer needs a bill of at least ${formatINR(checked.min_bill_paise)}.`
                  : undefined
            }
          />
          <div className="flex gap-2">
            <Button variant="secondary" onClick={reset}>
              Cancel
            </Button>
            <Button
              type="submit"
              size="lg"
              className="flex-1"
              loading={redeem.isPending}
              disabled={!billNumber.trim() || billPaise == null || billPaise <= 0 || belowMin}
            >
              Confirm
            </Button>
          </div>
        </form>
      </Card>
    );
  }

  return (
    <Card>
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          if (code.trim()) check(code);
        }}
        className="flex flex-col gap-4"
      >
        <TextField
          label="Customer's code"
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          placeholder="NXB-XXXXXX"
          className="[&_input]:py-4 [&_input]:text-center [&_input]:font-mono [&_input]:text-2xl [&_input]:tracking-widest"
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase())}
        />
        {lookup.isError && <Alert tone="error">{errorMessage(lookup.error)}</Alert>}
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => setScanning(true)} aria-label="Scan QR code">
            <ScanIcon size={20} /> Scan
          </Button>
          <Button type="submit" size="lg" className="flex-1" loading={lookup.isPending} disabled={!code.trim()}>
            Check code
          </Button>
        </div>
      </form>
      {scanning && (
        <QrScanner
          onClose={() => setScanning(false)}
          onResult={(text) => {
            setScanning(false);
            setCode(text.toUpperCase());
            check(text);
          }}
        />
      )}
    </Card>
  );
}

function TodayList({ branchId }: { branchId: string }) {
  const today = useToday(branchId);
  const refund = useRefund();
  const toast = useToast();
  const [target, setTarget] = useState<Redemption | null>(null);
  const [note, setNote] = useState("");

  return (
    <Card>
      <QueryState query={today}>
        {(list) => {
          const counted = list.filter((r) => r.status !== "refunded" && r.status !== "rejected");
          return (
            <>
              <CardHeader
                title="Today's redemptions"
                description={`${counted.length} bill${counted.length === 1 ? "" : "s"} · ${formatINR(counted.reduce((s, r) => s + r.bill_amount_paise, 0))}`}
              />
              {list.length === 0 ? (
                <EmptyState title="No codes redeemed yet today" />
              ) : (
                <ul className="-mx-5 divide-y divide-line sm:-mx-6">
                  {list.map((r) => (
                    <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-2 px-5 py-3 sm:px-6">
                      {/* basis-56: on a phone the button wraps below instead of squeezing the text */}
                      <div className="min-w-0 flex-1 basis-56">
                        <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                          <span className="font-semibold">
                            Bill {r.bill_number} · {formatINR(r.bill_amount_paise)}
                          </span>
                          {r.status === "flagged" ? <Badge tone="warn">Under review</Badge> : <StatusBadge status={r.status} />}
                        </p>
                        <p className="text-sm text-muted">
                          {formatTime(r.created_at)} · {r.code} · @{r.influencer_handle}
                          {r.redeemed_by_name && ` · ${r.redeemed_by_name}`}
                        </p>
                      </div>
                      {r.can_refund && (
                        <Button size="sm" variant="secondary" onClick={() => setTarget(r)}>
                          Mark refunded<span className="sr-only">: bill {r.bill_number}</span>
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </>
          );
        }}
      </QueryState>
      <ConfirmDialog
        open={target != null}
        title={target ? `Mark bill ${target.bill_number} refunded?` : ""}
        confirmLabel="Mark refunded"
        danger
        loading={refund.isPending}
        onCancel={() => {
          setTarget(null);
          setNote("");
        }}
        onConfirm={() =>
          target &&
          refund.mutate(
            { id: target.id, note: note.trim() || null },
            {
              onSuccess: () => {
                toast.success("Marked refunded. It won't count toward any totals.");
                setTarget(null);
                setNote("");
              },
              onError: (err) => toast.error(errorMessage(err)),
            },
          )
        }
      >
        <p>Refunded bills earn no commission and no NextBanyan fee.</p>
        <div className="mt-3 text-ink">
          <TextAreaField label="Reason" optional value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
        </div>
      </ConfirmDialog>
    </Card>
  );
}

export default function RedeemPage() {
  const branches = useRedeemBranches();
  const [chosen, setChosen] = useState<string | null>(() => {
    try {
      return localStorage.getItem(BRANCH_KEY);
    } catch {
      return null;
    }
  });

  return (
    <QueryState query={branches}>
      {(list) => {
        if (list.length === 0) {
          return (
            <>
              <PageHeader title="Redeem a code" />
              <EmptyState
                title="No branch assigned"
                description="Ask the business owner to add you to a branch, then refresh this page."
              />
            </>
          );
        }
        const branch = list.find((b) => b.id === chosen) ?? list[0];
        return (
          <>
            <PageHeader
              title="Redeem a code"
              description={list.length === 1 ? `${branch.business_name} · ${branch.name}` : "Check the code, then link it to the paid bill."}
            />
            {list.length > 1 && (
              <div className="mb-4 max-w-md">
                <SelectField
                  label="Branch"
                  value={branch.id}
                  onChange={(e) => {
                    setChosen(e.target.value);
                    try {
                      localStorage.setItem(BRANCH_KEY, e.target.value);
                    } catch {
                      // ignore
                    }
                  }}
                >
                  {list.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.business_name} · {b.name} ({b.locality_name})
                    </option>
                  ))}
                </SelectField>
              </div>
            )}
            <div className="grid gap-5 lg:grid-cols-2">
              <RedeemFlow key={branch.id} branch={branch} />
              <TodayList branchId={branch.id} />
            </div>
          </>
        );
      }}
    </QueryState>
  );
}
