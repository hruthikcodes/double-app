import { useLocation } from "react-router";

/** Links in our emails carry their token after a #, which browsers never send to a server. */
export function useLinkToken(): string {
  return new URLSearchParams(useLocation().hash.slice(1)).get("token") ?? "";
}
