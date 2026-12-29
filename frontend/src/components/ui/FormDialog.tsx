import { type ReactNode, useState } from "react";

import { errorMessage } from "@/lib/api";

import { Button } from "./Button";
import { Dialog } from "./ConfirmDialog";
import { TextAreaField } from "./Field";
import { Alert } from "./States";

/** Asks for a few things, then does something. What goes wrong is said inside it, not behind it. */
export function FormDialog({
  title,
  submitLabel,
  danger,
  disabled,
  loading,
  error,
  onSubmit,
  onClose,
  children,
}: {
  title: ReactNode;
  submitLabel: string;
  danger?: boolean;
  disabled?: boolean;
  loading?: boolean;
  error?: unknown;
  onSubmit: () => void;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <Dialog open onClose={onClose} title={title}>
      <form
        noValidate
        className="flex flex-col gap-4 text-ink"
        onSubmit={(e) => {
          e.preventDefault();
          if (!disabled && !loading) onSubmit();
        }}
      >
        {children}
        {error != null && <Alert tone="error">{errorMessage(error)}</Alert>}
        <div className="mt-1 flex flex-wrap justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant={danger ? "danger" : "primary"} disabled={disabled} loading={loading}>
            {submitLabel}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** For an admin's correction: it needs a reason, which is recorded and told to whom it's about. */
export function ReasonDialog({
  hint,
  onSubmit,
  children,
  ...dialog
}: {
  title: ReactNode;
  submitLabel: string;
  hint: string;
  loading: boolean;
  error: unknown;
  onSubmit: (reason: string) => void;
  onClose: () => void;
  children: ReactNode;
}) {
  const [reason, setReason] = useState("");
  return (
    <FormDialog {...dialog} danger disabled={reason.trim().length < 3} onSubmit={() => onSubmit(reason.trim())}>
      <p className="text-muted">{children}</p>
      <TextAreaField label="Reason" hint={hint} rows={2} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
    </FormDialog>
  );
}
