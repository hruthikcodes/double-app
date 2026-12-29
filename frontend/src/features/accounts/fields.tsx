import { TextAreaField, TextField } from "@/components/ui";

import type { Message } from "./api";

/** What can't be undone, or gives someone access, needs the admin's own password. */
export function YourPasswordField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <TextField
      label="Your own password"
      type="password"
      autoComplete="current-password"
      hint="So nobody else can do this on your computer."
      value={value}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

export function MessageFields({ value, onChange }: { value: Message; onChange: (value: Message) => void }) {
  return (
    <>
      <TextField label="Title" maxLength={120} value={value.title} onChange={(e) => onChange({ ...value, title: e.target.value })} />
      <TextAreaField
        label="Message"
        optional
        rows={4}
        maxLength={1000}
        value={value.body}
        onChange={(e) => onChange({ ...value, body: e.target.value })}
      />
    </>
  );
}

export const isMessage = (m: Message) => m.title.trim().length >= 3;
