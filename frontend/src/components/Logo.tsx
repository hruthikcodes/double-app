import clsx from "clsx";

type Tone = "dark" | "light";

/** The NextBanyan mark: an "N" as the trunk of a banyan, under a lime canopy. */
export function LogoMark({ className, tone = "dark" }: { className?: string; tone?: Tone }) {
  const trunk = tone === "dark" ? "#0F3D2E" : "#FAF8F3";
  return (
    <svg viewBox="0 0 44 40" className={className} aria-hidden="true" focusable="false">
      <path
        d="M9 19.5a7 7 0 0 1-1.3-13.9 8.2 8.2 0 0 1 7.8-3.2 11 11 0 0 1 13 0 8.2 8.2 0 0 1 7.8 3.2A7 7 0 0 1 35 19.5z"
        fill="#C5F05A"
      />
      <path d="M11.5 12H18l8 12V12h6.5v26h-6L18 25.5V38h-6.5z" fill={trunk} />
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
          NextBanyan
        </span>
      ) : (
        <span className="sr-only">NextBanyan</span>
      )}
    </span>
  );
}
