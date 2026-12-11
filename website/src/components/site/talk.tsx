import * as React from "react";

import { cn } from "@/lib/utils";

import { Mark, Section, SectionHead, Wrap } from "./primitives";

const MENU: [cmd: string, args: string, text: string][] = [
  ["/fix", "<problem>", "Investigate and fix a problem"],
  ["/explain", "<question or path>", "Explain code; changes nothing"],
  ["/review", "", "Review uncommitted changes for bugs"],
  ["/test", "[filter]", "Run the tests and fix what fails"],
  ["/why", "<error>", "Find the root cause; changes nothing"],
  ["/scan", "[report]", "Find bugs on your own"],
  ["/mode", "[plan|confirm|auto]", "Show or change the mode"],
  ["/model", "[profile]", "List or switch provider profiles"],
  ["/undo", "[task]", "Restore files a task changed"],
  ["/skills", "", "List skills and where they come from"],
];

const CHAT: { you: string; reply: React.ReactNode; kind: string }[] = [
  { you: "thanks, that makes sense", reply: "A short reply. No investigation, no tools.", kind: "direct reply" },
  {
    you: "what discount does a gold customer get?",
    reply: (
      <>
        Answer: 20, stored as a whole number in <code>TIER_DISCOUNTS</code>...
      </>
    ),
    kind: "reads the code, answers",
  },
  {
    you: "the checkout test fails",
    reply: (
      <>
        Step 1 -&gt; run_tests() <span className="text-bad">1 failed</span> ... <span className="text-ok">verified_fix</span>
      </>
    ),
    kind: "investigates, fixes, verifies",
  },
];

/** A static mock of the chat's slash menu, filtered as if the user typed "/". */
function SlashMenu() {
  const [query, setQuery] = React.useState("");
  const [active, setActive] = React.useState(0);
  const shown = MENU.filter(([cmd]) => cmd.slice(1).startsWith(query.toLowerCase()));
  const idx = Math.min(active, Math.max(shown.length - 1, 0));

  return (
    <figure className="glass flex min-w-0 flex-col overflow-hidden rounded-lg">
      <div className="flex items-center gap-2 border-b border-line bg-white/[0.03] px-4 py-3">
        <span className="size-2.5 rounded-full bg-lemon" />
        <span className="size-2.5 rounded-full bg-white/15" />
        <span className="size-2.5 rounded-full bg-white/15" />
        <span className="ml-3 font-mono text-xs text-faint">the slash menu</span>
      </div>
      <div className="px-4 pt-4 font-mono text-[12.5px] sm:px-5">
        <label className="flex items-center gap-2">
          <span className="text-lemon">trace</span>
          <span className="text-faint">&gt;</span>
          <span className="flex min-w-0 flex-1 items-center">
            /
            <input
              value={query}
              onChange={(e) => {
                setQuery(e.target.value.replace(/^\//, "").replace(/\s.*/, ""));
                setActive(0);
              }}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown") {
                  e.preventDefault();
                  setActive((i) => Math.min(i + 1, shown.length - 1));
                } else if (e.key === "ArrowUp") {
                  e.preventDefault();
                  setActive((i) => Math.max(i - 1, 0));
                }
              }}
              aria-label="Filter the slash menu (try typing f or s)"
              spellCheck={false}
              autoComplete="off"
              className="min-w-0 flex-1 bg-transparent text-foreground caret-lemon outline-none placeholder:text-faint"
              placeholder="type to filter"
            />
          </span>
        </label>
      </div>
      <ul className="m-3 mt-3 grid rounded-md border border-line bg-ink/80 py-1.5 font-mono text-[12px] sm:m-4">
        {shown.length ? (
          shown.map(([cmd, args, text], i) => (
            <li
              key={cmd}
              className={cn(
                "grid grid-cols-[minmax(0,auto)_1fr] items-baseline gap-x-4 px-3 py-1.5 sm:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]",
                i === idx && "bg-lemon/12",
              )}
            >
              <span className="truncate">
                <span className={i === idx ? "text-lemon" : "text-foreground"}>{cmd}</span>
                {args ? <span className="text-faint"> {args}</span> : null}
              </span>
              <span className="hidden truncate font-sans text-[12.5px] text-muted sm:block">{text}</span>
            </li>
          ))
        ) : (
          <li className="px-3 py-1.5 text-faint">no match</li>
        )}
      </ul>
      <p className="mt-auto border-t border-line px-4 py-2.5 font-mono text-[11px] text-faint sm:px-5">
        mode: <span className="text-muted">confirm</span> &nbsp;·&nbsp; ↑↓ choose &nbsp;·&nbsp; Tab complete &nbsp;·&nbsp; Enter pick &nbsp;·&nbsp; Esc close
      </p>
      <figcaption className="sr-only">
        The chat's slash menu lists every command and skill with a one-line description. Typing filters the list.
      </figcaption>
    </figure>
  );
}

export function Talk() {
  return (
    <Section id="talk">
      <Wrap>
        <SectionHead index="03" label="Talk to it" title={<>Plain language in. <Mark>Slash</Mark> when you want it.</>}>
          Say what you want the way you&rsquo;d say it to a teammate. Small talk gets a reply, questions get answers,
          problems get investigated and fixed, and follow-ups remember the conversation. Type{" "}
          <code className="font-mono text-lemon">/</code> for every command and skill, including your own.
        </SectionHead>

        <div className="grid gap-3 md:ml-[260px] lg:grid-cols-2">
          <div className="glass flex min-w-0 flex-col rounded-lg">
            <div className="flex items-center gap-2 border-b border-line bg-white/[0.03] px-4 py-3">
              <span className="font-mono text-xs text-faint">plain language</span>
            </div>
            <ol className="grid gap-5 p-4 font-mono text-[12.5px] leading-relaxed sm:p-5">
              {CHAT.map((c) => (
                <li key={c.you} className="grid gap-1.5">
                  <p className="[overflow-wrap:anywhere]">
                    <span className="mr-2 text-lemon" aria-hidden>
                      trace &gt;
                    </span>
                    {c.you}
                  </p>
                  <p className="pl-4 text-faint [overflow-wrap:anywhere] [&_code]:text-lemon">{c.reply}</p>
                  <p className="pl-4 font-sans text-[11px] uppercase tracking-[0.14em] text-muted/70">{c.kind}</p>
                </li>
              ))}
            </ol>
          </div>
          <SlashMenu />
        </div>

        <p className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-sm md:ml-[260px]">
          <a href="/docs/commands" className="text-lemon underline decoration-lemon/40 underline-offset-4 hover:decoration-lemon">
            All commands and skills &rarr;
          </a>
          <a href="/docs/commands#custom-skills" className="text-muted underline decoration-line underline-offset-4 hover:text-foreground">
            Write your own skill
          </a>
        </p>
      </Wrap>
    </Section>
  );
}
