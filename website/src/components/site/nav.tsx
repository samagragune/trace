import * as React from "react";

import { cn } from "@/lib/utils";

import { REPO, Wrap } from "./primitives";

const LINKS = [
  ["#demo", "Demo"],
  ["#how", "How it works"],
  ["#use-cases", "Use cases"],
  ["#safety", "Safety"],
  ["#usage", "Usage"],
] as const;

export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden>
      <rect width="64" height="64" rx="12" fill="#FFF44F" />
      <path d="M12 38 L22 38 L27 22 L35 46 L40 30 L44 38 L48 38" fill="none" stroke="#2E2E2E" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="52" cy="38" r="4" fill="#2E2E2E" />
    </svg>
  );
}

export function Nav() {
  const [scrolled, setScrolled] = React.useState(false);
  const [open, setOpen] = React.useState(false);

  React.useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header
      className={cn(
        "sticky top-0 z-50 border-b transition-colors",
        scrolled || open ? "glass border-x-0 border-t-0 border-b-line" : "border-transparent",
      )}
    >
      <Wrap className="flex h-16 items-center gap-6">
        <a href="#top" className="flex items-center gap-2.5 no-underline" aria-label="Trace home">
          <Logo />
          <span className="font-display text-[22px] leading-none">Trace</span>
        </a>
        <nav aria-label="Primary" className="ml-auto hidden gap-7 md:flex">
          {LINKS.map(([href, label]) => (
            <a key={href} href={href} className="text-sm text-muted no-underline transition-colors hover:text-foreground">
              {label}
            </a>
          ))}
        </nav>
        <a
          href={REPO}
          className="hidden h-9 items-center rounded-md border border-line px-3.5 text-sm font-medium no-underline transition-colors hover:border-foreground/40 md:inline-flex"
        >
          GitHub
        </a>
        <button
          type="button"
          className="ml-auto grid size-10 place-content-center gap-1.5 rounded-md border border-line md:hidden"
          aria-expanded={open}
          aria-controls="mobile-menu"
          aria-label={open ? "Close menu" : "Open menu"}
          onClick={() => setOpen((v) => !v)}
        >
          <span className={cn("block h-0.5 w-[18px] bg-foreground transition-transform", open && "translate-y-1 rotate-45")} />
          <span className={cn("block h-0.5 w-[18px] bg-foreground transition-transform", open && "-translate-y-1 -rotate-45")} />
        </button>
      </Wrap>
      {open ? (
        <nav id="mobile-menu" aria-label="Mobile" className="border-t border-line md:hidden">
          <Wrap className="grid py-2">
            {[...LINKS, [REPO, "GitHub"] as const].map(([href, label]) => (
              <a
                key={href}
                href={href}
                onClick={() => setOpen(false)}
                className="border-b border-line py-3 font-medium no-underline last:border-b-0"
              >
                {label}
              </a>
            ))}
          </Wrap>
        </nav>
      ) : null}
    </header>
  );
}
