/** Only follow redirects within this site (?next= could come from a phishing link). The browser's own
 * parser decides, because it ignores tabs and treats backslashes as slashes. */
export function safeNext(next: string | null): string | null {
  if (!next?.startsWith("/")) return null;
  const { origin } = window.location;
  try {
    const url = new URL(next, origin);
    const path = url.pathname + url.search + url.hash;
    return url.origin === origin && !path.startsWith("//") ? path : null;
  } catch {
    return null;
  }
}
