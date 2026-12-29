import clsx from "clsx";

/** A row of pills that shows one part of a page or list at a time. */
export function Tabs<T extends string>({
  label,
  tabs,
  value,
  onChange,
}: {
  label: string;
  tabs: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex w-fit flex-wrap gap-1 rounded-[1.25rem] bg-paper p-1 ring-1 ring-line">
      {tabs.map((t) => (
        <button
          key={t.value}
          type="button"
          aria-pressed={value === t.value}
          className={clsx(
            "rounded-full px-3.5 py-1.5 text-sm font-semibold",
            value === t.value ? "bg-ink text-cream" : "text-ink hover:bg-mint/60",
          )}
          onClick={() => onChange(t.value)}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}
