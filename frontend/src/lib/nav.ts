/** Only follow same-site relative redirects (prevents open redirects via ?next=). */
export function safeNext(next: string | null): string | null {
  if (!next) return null;
  return next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\") ? next : null;
}
