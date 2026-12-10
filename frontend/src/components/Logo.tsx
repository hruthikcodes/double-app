import clsx from "clsx";

type Tone = "dark" | "light";

/** The Double "D" mark: two overlapping D shapes, dark green (or cream on dark) over lime. */
export function LogoMark({ className, tone = "dark" }: { className?: string; tone?: Tone }) {
  const main = tone === "dark" ? "#0F3D2E" : "#FAF8F3";
  return (
    <svg viewBox="0 0 44 40" className={className} aria-hidden="true" focusable="false">
      <path d="M14 4h10a16 16 0 0 1 0 32H14z" fill="#C5F05A" />
      <path d="M4 4h10a16 16 0 0 1 0 32H4z" fill={main} />
      <path d="M11 12h3a8 8 0 0 1 0 16h-3z" fill="#C5F05A" />
    </svg>
  );
}

export function Logo({
  className,
  tone = "dark",
  withWordmark = true,
}: {
  className?: string;
  tone?: Tone;
  withWordmark?: boolean;
}) {
  return (
    <span className={clsx("inline-flex items-center gap-2", className)}>
      <LogoMark className="h-8 w-auto shrink-0" tone={tone} />
      {withWordmark ? (
        <span
          className={clsx(
            "text-xl font-extrabold tracking-tight",
            tone === "dark" ? "text-ink" : "text-cream",
          )}
        >
          Double
        </span>
      ) : (
        <span className="sr-only">Double</span>
      )}
    </span>
  );
}
