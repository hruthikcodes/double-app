/** Which account this tab shows.
 *
 * Tabs share their cookies. So when one of them logs in, logs out or (for admins) opens someone's
 * account, the others would carry on in the wrong account without anyone noticing. They start again
 * instead. Going back in the browser can bring back such a page too. */

const KEY = "account";
let mine: string | null = null;

/** This tab shows the account with this id now; null is nobody's. */
export function showing(id: string | null) {
  mine = id;
}

export function isSomeoneElse(id: string | null): boolean {
  return mine !== null && id !== mine;
}

/** This browser now uses another account: tells the other tabs. */
export function switchedTo(id: string | null) {
  mine = id;
  try {
    localStorage.setItem(KEY, id ?? "");
  } catch {
    /* storage is off: other tabs find out with their next request */
  }
}

const PAGE_KEY = "opened-from";

/** An admin opens someone's account from this page… */
export function rememberPage() {
  try {
    // Without a "#…": going to the page we're already on wouldn't load it again.
    sessionStorage.setItem(PAGE_KEY, window.location.href.split("#")[0]);
  } catch {
    /* storage is off: they come back to that person's page instead */
  }
}

/** …and comes back to it afterwards. */
export function rememberedPage(): string | null {
  try {
    return sessionStorage.getItem(PAGE_KEY);
  } catch {
    return null;
  }
}

function check(id: string | null) {
  if (id !== null && isSomeoneElse(id || null)) window.location.reload();
}

window.addEventListener("storage", (e) => {
  if (e.key === KEY) check(e.newValue);
});
window.addEventListener("pageshow", (e) => {
  if (e.persisted) check(localStorage.getItem(KEY));
});
