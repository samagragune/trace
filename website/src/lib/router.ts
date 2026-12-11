import * as React from "react";

/**
 * A tiny pathname router: no dependency, just the History API.
 * Internal links stay ordinary <a href="/docs/..."> elements; a single document-level click
 * handler turns same-origin page links into pushState navigations.
 */

export type Location = { path: string; hash: string };

const EVENT = "trace:navigate";

/** "/docs/" -> "/docs", "" -> "/". */
export function normalize(path: string) {
  const trimmed = path.replace(/\/+$/, "");
  return trimmed === "" ? "/" : trimmed;
}

let cached: Location | null = null;
function read(): Location {
  const path = normalize(window.location.pathname);
  const hash = window.location.hash;
  if (!cached || cached.path !== path || cached.hash !== hash) cached = { path, hash };
  return cached;
}

function subscribe(onChange: () => void) {
  window.addEventListener("popstate", onChange);
  window.addEventListener(EVENT, onChange);
  return () => {
    window.removeEventListener("popstate", onChange);
    window.removeEventListener(EVENT, onChange);
  };
}

export function useLocation(): Location {
  return React.useSyncExternalStore(subscribe, read, read);
}

/** Set by navigate(); the app consumes it after rendering the new location. */
let pendingScroll = true; // true on first load, so a deep link with a #hash lands on its heading

let arrivedOnce = false;

/**
 * Call from each route once its content is rendered. After an in-app navigation it scrolls to
 * the #hash (or the top) and, for a new page, moves focus to its title so screen readers announce it.
 */
export function useArrival(path: string, hash: string, focusTitle: boolean) {
  React.useLayoutEffect(() => {
    const initial = !arrivedOnce;
    arrivedOnce = true;
    if (!pendingScroll) return;
    pendingScroll = false;
    const target = hash ? document.getElementById(decodeURIComponent(hash.slice(1))) : null;
    if (target) {
      target.scrollIntoView({ behavior: "instant" as ScrollBehavior, block: "start" });
      return;
    }
    window.scrollTo({ top: 0, left: 0, behavior: "instant" as ScrollBehavior });
    if (focusTitle && !initial) document.querySelector<HTMLElement>("[data-page-title]")?.focus({ preventScroll: true });
  }, [path, hash, focusTitle]);
}

export function navigate(to: string) {
  const url = new URL(to, window.location.href);
  const target = normalize(url.pathname) + url.search + url.hash;
  const current = normalize(window.location.pathname) + window.location.search + window.location.hash;
  if (target !== current) window.history.pushState(null, "", target);
  pendingScroll = true;
  window.dispatchEvent(new Event(EVENT));
}

/** Paths this app renders. Anything with a file extension (install.sh, favicon.svg) is a real file. */
function isAppPath(pathname: string) {
  return !/\.[a-z0-9]+$/i.test(pathname);
}

/** Intercept clicks on internal links. Mount once. */
export function useLinkInterception() {
  React.useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const a = (e.target as Element | null)?.closest?.("a");
      if (!a || !a.href || a.hasAttribute("download")) return;
      if (a.target && a.target !== "_self") return;
      const url = new URL(a.href);
      if (url.origin !== window.location.origin || !isAppPath(url.pathname)) return;
      // A same-page hash link: let the browser scroll (and keep native focus behaviour).
      if (normalize(url.pathname) === normalize(window.location.pathname) && url.hash && url.search === window.location.search) {
        return;
      }
      e.preventDefault();
      navigate(url.pathname + url.search + url.hash);
    };
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, []);
}
