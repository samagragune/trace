import * as React from "react";

import { GROUPS, type DocPage } from "@/docs/pages";
import { renderMarkdown, type Heading } from "@/lib/markdown";
import { cn } from "@/lib/utils";

import { Wrap } from "../site/primitives";

/* ------------------------------------------------------------------ sidebar */

function Sidebar({ current, onPick }: { current: string; onPick?: () => void }) {
  return (
    <nav aria-label="Documentation" className="grid gap-7">
      {GROUPS.map((g) => (
        <div key={g.label}>
          <p className="mb-2.5 font-mono text-[11px] uppercase tracking-[0.16em] text-faint">{g.label}</p>
          <ul className="grid gap-0.5 border-l border-line">
            {g.pages.map((p) => {
              const active = p.path === current;
              return (
                <li key={p.path}>
                  <a
                    href={p.path}
                    onClick={onPick}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "-ml-px block border-l py-1.5 pl-4 pr-2 text-[13.5px] leading-snug no-underline transition-colors",
                      active
                        ? "border-lemon font-medium text-lemon"
                        : "border-transparent text-muted hover:border-foreground/30 hover:text-foreground",
                    )}
                  >
                    {p.nav ?? p.title}
                  </a>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/* ------------------------------------------------------------------ on this page */

function useActiveHeading(headings: Heading[]) {
  const [active, setActive] = React.useState<string | null>(null);
  React.useEffect(() => {
    setActive(headings[0]?.id ?? null);
    const els = headings.map((h) => document.getElementById(h.id)).filter((el): el is HTMLElement => !!el);
    if (!els.length) return;
    const onScroll = () => {
      // The last heading whose top has passed a line just under the sticky nav.
      let id = els[0].id;
      for (const el of els) {
        if (el.getBoundingClientRect().top <= 120) id = el.id;
        else break;
      }
      setActive(id);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [headings]);
  return active;
}

function Toc({ headings }: { headings: Heading[] }) {
  const active = useActiveHeading(headings);
  if (headings.length < 2) return null;
  return (
    <nav aria-label="On this page" className="sticky top-24 hidden max-h-[calc(100svh-120px)] overflow-y-auto xl:block">
      <p className="mb-3 font-mono text-[11px] uppercase tracking-[0.16em] text-faint">On this page</p>
      <ul className="grid gap-1.5">
        {headings.map((h) => (
          <li key={h.id}>
            <a
              href={`#${h.id}`}
              className={cn(
                "block text-[13px] leading-snug no-underline transition-colors",
                active === h.id ? "text-lemon" : "text-muted hover:text-foreground",
              )}
            >
              {h.text}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/* ------------------------------------------------------------------ article */

function useCopyButtons(ref: React.RefObject<HTMLElement | null>) {
  React.useEffect(() => {
    const root = ref.current;
    if (!root) return;
    const timers = new Set<number>();
    const onClick = async (e: MouseEvent) => {
      const btn = (e.target as Element).closest<HTMLButtonElement>("[data-copy]");
      if (!btn) return;
      const code = btn.parentElement?.querySelector("pre")?.textContent ?? "";
      try {
        await navigator.clipboard.writeText(code);
        btn.textContent = "Copied";
      } catch {
        btn.textContent = "Select it";
      }
      const t = window.setTimeout(() => {
        btn.textContent = "Copy";
        timers.delete(t);
      }, 1600);
      timers.add(t);
    };
    root.addEventListener("click", onClick);
    return () => {
      root.removeEventListener("click", onClick);
      timers.forEach((t) => window.clearTimeout(t));
    };
  }, [ref]);
}

function groupOf(path: string) {
  return GROUPS.find((g) => g.pages.some((p) => p.path === path))?.label ?? "Docs";
}

export function DocsLayout({ page, prev, next }: { page: DocPage; prev?: DocPage; next?: DocPage }) {
  const { html, headings } = React.useMemo(() => renderMarkdown(page.body), [page.body]);
  const prose = React.useRef<HTMLDivElement>(null);
  useCopyButtons(prose);

  return (
    <DocsShell current={page.path} toc={<Toc headings={headings} />}>
      <article>
        <header className="mb-10 border-b border-line pb-8">
          <p className="mb-4 font-mono text-xs uppercase tracking-[0.18em] text-muted">
            <span className="text-lemon">Docs</span> / {groupOf(page.path)}
          </p>
          <h1 tabIndex={-1} data-page-title className="font-display text-[clamp(30px,4.2vw,48px)] leading-[1.04] tracking-[-0.01em] outline-none [text-wrap:balance]">
            {page.title}
          </h1>
          <p className="mt-4 max-w-[60ch] text-[16px] leading-relaxed text-foreground/75">{page.summary}</p>
        </header>
        <div ref={prose} className="prose" dangerouslySetInnerHTML={{ __html: html }} />
        <PrevNext prev={prev} next={next} />
      </article>
    </DocsShell>
  );
}

function PrevNext({ prev, next }: { prev?: DocPage; next?: DocPage }) {
  if (!prev && !next) return null;
  const card = "glass group flex min-w-0 flex-col gap-1 rounded-lg px-5 py-4 no-underline transition-colors hover:border-lemon/40";
  return (
    <nav aria-label="Previous and next page" className="mt-16 grid gap-3 border-t border-line pt-8 sm:grid-cols-2">
      {prev ? (
        <a href={prev.path} className={card}>
          <span className="font-mono text-xs text-faint">&larr; Previous</span>
          <span className="truncate font-medium text-foreground group-hover:text-lemon">{prev.title}</span>
        </a>
      ) : (
        <span aria-hidden className="hidden sm:block" />
      )}
      {next ? (
        <a href={next.path} className={cn(card, "sm:items-end sm:text-right")}>
          <span className="font-mono text-xs text-faint">Next &rarr;</span>
          <span className="max-w-full truncate font-medium text-foreground group-hover:text-lemon">{next.title}</span>
        </a>
      ) : null}
    </nav>
  );
}

/* ------------------------------------------------------------------ shell (sidebar, mobile menu, toc) */

export function DocsShell({ current, toc, children }: { current: string; toc?: React.ReactNode; children: React.ReactNode }) {
  const [open, setOpen] = React.useState(false);
  const currentTitle = GROUPS.flatMap((g) => g.pages).find((p) => p.path === current);

  React.useEffect(() => setOpen(false), [current]);

  return (
    <>
      {/* Mobile and tablet: a bar under the nav that opens the docs menu. */}
      <div className="glass sticky top-16 z-40 border-x-0 border-t-0 lg:hidden">
        <Wrap>
          <button
            type="button"
            aria-expanded={open}
            aria-controls="docs-menu"
            onClick={() => setOpen((v) => !v)}
            className="flex h-12 w-full min-w-0 items-center gap-3 text-left text-sm"
          >
            <span className="font-mono text-xs uppercase tracking-[0.14em] text-lemon">Docs</span>
            <span className="min-w-0 flex-1 truncate text-muted">{currentTitle ? currentTitle.nav ?? currentTitle.title : "Menu"}</span>
            <span aria-hidden className={cn("text-muted transition-transform", open && "rotate-180")}>
              &#9662;
            </span>
            <span className="sr-only">{open ? "Close docs menu" : "Open docs menu"}</span>
          </button>
        </Wrap>
        {open ? (
          <div id="docs-menu" className="max-h-[calc(100svh-112px)] overflow-y-auto border-t border-line">
            <Wrap className="py-6">
              <Sidebar current={current} onPick={() => setOpen(false)} />
            </Wrap>
          </div>
        ) : null}
      </div>

      <Wrap className="grid gap-10 py-10 md:py-14 lg:grid-cols-[220px_minmax(0,1fr)] xl:grid-cols-[220px_minmax(0,1fr)_200px] xl:gap-12">
        <aside className="hidden lg:block">
          <div className="sticky top-24 max-h-[calc(100svh-120px)] overflow-y-auto pb-8 pr-2">
            <Sidebar current={current} />
          </div>
        </aside>
        <div className="min-w-0 max-w-[760px]">{children}</div>
        {toc ? <aside className="hidden xl:block">{toc}</aside> : null}
      </Wrap>
    </>
  );
}
