import clsx from "clsx";
import {
  forwardRef,
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";

export const inputClasses = clsx(
  "w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-base text-ink",
  "placeholder:text-muted/70 focus:border-forest focus:outline-none focus:ring-2 focus:ring-lime/70",
  "aria-[invalid=true]:border-danger disabled:bg-cream disabled:text-muted [&[readonly]]:bg-cream [&[readonly]]:text-muted",
);

type FieldChrome = { label: ReactNode; hint?: ReactNode; error?: string; className?: string; optional?: boolean };

function FieldShell({
  id,
  label,
  hideLabel,
  hint,
  error,
  className,
  optional,
  children,
}: FieldChrome & { id: string; hideLabel?: boolean; children: ReactNode }) {
  return (
    <div className={clsx("flex flex-col gap-1.5", className)}>
      <label htmlFor={id} className={clsx("text-sm font-semibold text-ink", hideLabel && "sr-only")}>
        {label}
        {optional && <span className="ml-1 font-normal text-muted">(optional)</span>}
      </label>
      {children}
      {hint && !error && (
        <p id={`${id}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="text-sm font-medium text-danger">
          {error}
        </p>
      )}
    </div>
  );
}

function describedBy(id: string, hint?: ReactNode, error?: string) {
  return error ? `${id}-error` : hint ? `${id}-hint` : undefined;
}

export const TextField = forwardRef<
  HTMLInputElement,
  FieldChrome &
    Omit<InputHTMLAttributes<HTMLInputElement>, "className" | "prefix"> & { prefix?: ReactNode; suffix?: ReactNode }
>(function TextField({ label, hint, error, className, optional, prefix, suffix, id, ...rest }, ref) {
  const autoId = useId();
  const fieldId = id ?? autoId;
  const input = (
    <input
      ref={ref}
      id={fieldId}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy(fieldId, hint, error)}
      className={clsx(
        inputClasses,
        prefix != null && (typeof prefix === "string" && prefix.length > 1 ? "pl-12" : "pl-8"),
        suffix != null && "pr-16",
      )}
      {...rest}
    />
  );
  return (
    <FieldShell id={fieldId} label={label} hint={hint} error={error} className={className} optional={optional}>
      {prefix != null || suffix != null ? (
        <div className="relative">
          {prefix != null && (
            <span className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-muted">
              {prefix}
            </span>
          )}
          {input}
          {suffix != null && (
            <span className="pointer-events-none absolute inset-y-0 right-3.5 flex items-center text-sm text-muted">
              {suffix}
            </span>
          )}
        </div>
      ) : (
        input
      )}
    </FieldShell>
  );
});

export const TextAreaField = forwardRef<
  HTMLTextAreaElement,
  FieldChrome & Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "className">
>(function TextAreaField({ label, hint, error, className, optional, id, rows = 3, ...rest }, ref) {
  const autoId = useId();
  const fieldId = id ?? autoId;
  return (
    <FieldShell id={fieldId} label={label} hint={hint} error={error} className={className} optional={optional}>
      <textarea
        ref={ref}
        id={fieldId}
        rows={rows}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(fieldId, hint, error)}
        className={clsx(inputClasses, "resize-y")}
        {...rest}
      />
    </FieldShell>
  );
});

export const SelectField = forwardRef<
  HTMLSelectElement,
  /** `hideLabel`: for filters whose choices say what they're about. */
  FieldChrome & { hideLabel?: boolean } & Omit<SelectHTMLAttributes<HTMLSelectElement>, "className">
>(function SelectField({ label, hideLabel, hint, error, className, optional, id, children, ...rest }, ref) {
  const autoId = useId();
  const fieldId = id ?? autoId;
  return (
    <FieldShell id={fieldId} label={label} hideLabel={hideLabel} hint={hint} error={error} className={className} optional={optional}>
      <select
        ref={ref}
        id={fieldId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(fieldId, hint, error)}
        className={clsx(inputClasses, "appearance-none bg-[length:1.1rem] bg-[right_0.8rem_center] bg-no-repeat pr-10")}
        style={{
          backgroundImage:
            "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20' fill='%230F3D2E'%3E%3Cpath d='M5.3 7.3a1 1 0 0 1 1.4 0L10 10.6l3.3-3.3a1 1 0 1 1 1.4 1.4l-4 4a1 1 0 0 1-1.4 0l-4-4a1 1 0 0 1 0-1.4z'/%3E%3C/svg%3E\")",
        }}
        {...rest}
      >
        {children}
      </select>
    </FieldShell>
  );
});

export function CheckboxField({
  label,
  hint,
  ...rest
}: { label: ReactNode; hint?: ReactNode } & Omit<InputHTMLAttributes<HTMLInputElement>, "type">) {
  const id = useId();
  return (
    <div className="flex items-start gap-3">
      <input
        id={id}
        type="checkbox"
        className="mt-0.5 h-5 w-5 shrink-0 rounded border-line accent-forest"
        aria-describedby={hint ? `${id}-hint` : undefined}
        {...rest}
      />
      <div>
        <label htmlFor={id} className="font-medium">
          {label}
        </label>
        {hint && (
          <p id={`${id}-hint`} className="text-sm text-muted">
            {hint}
          </p>
        )}
      </div>
    </div>
  );
}

/** A group of toggle chips (checkbox semantics) for picking several options. */
export function ChipGroup<T extends string>({
  legend,
  options,
  value,
  onChange,
  error,
  hint,
}: {
  legend: ReactNode;
  options: { value: T; label: string }[];
  value: T[];
  onChange: (next: T[]) => void;
  error?: string;
  hint?: ReactNode;
}) {
  const id = useId();
  return (
    <fieldset className="flex flex-col gap-2" aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}>
      <legend className="mb-1.5 text-sm font-semibold">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((opt) => {
          const checked = value.includes(opt.value);
          return (
            <label
              key={opt.value}
              className={clsx(
                "cursor-pointer select-none rounded-full border px-3.5 py-2 text-sm font-semibold transition-colors",
                "has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-forest",
                checked ? "border-ink bg-ink text-cream" : "border-line bg-paper text-ink hover:bg-mint/60",
              )}
            >
              <input
                type="checkbox"
                className="sr-only"
                checked={checked}
                onChange={() =>
                  onChange(checked ? value.filter((v) => v !== opt.value) : [...value, opt.value])
                }
              />
              {opt.label}
            </label>
          );
        })}
      </div>
      {hint && !error && (
        <p id={`${id}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="text-sm font-medium text-danger">
          {error}
        </p>
      )}
    </fieldset>
  );
}
