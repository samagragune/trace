import * as React from "react";

import { GridPulse } from "@/components/ui/grid-pulse";
import { cn } from "@/lib/utils";

import { Logo } from "./nav";
import { ButtonLink, InstallCommand, Mark, REPO, Section, SectionHead, Wrap } from "./primitives";

/* ------------------------------------------------------------------ how it works */

const LOOP = [
  ["Investigate", "Before the first model call, Trace detects your languages, test command and git state, parses any stack trace you pasted, and pulls up the failing lines. Then it reads, searches and checks logs and history.", "get_project_info · search_code · inspect_logs"],
  ["Diagnose", "Hypotheses are written down and marked supported or rejected with file:line evidence, so the root cause is stated, not guessed.", "record_hypothesis · read_file"],
  ["Modify", "Edits are exact, small and backed up first. Every action is checked against your mode; anything risky shows you the diff and waits for a yes.", "edit_file · apply_patch"],
  ["Test", "Trace runs your tests itself: no shell, time-limited, and with your model keys removed from the environment.", "run_tests · run_command"],
  ["Verify", "The model's word isn't enough. “Fixed” is accepted only after a code change followed by a passing test run that Trace observed. One command undoes it all.", "independent verification · trace undo"],
] as const;

export function How() {
  return (
    <Section id="how">
      <Wrap>
        <SectionHead index="02" label="How it works" title={<>Investigate. Diagnose. Fix. <Mark>Verify.</Mark></>}>
          Everything runs on your machine, in your terminal. The model decides what to do next; Trace decides what
          it&rsquo;s allowed to do, runs it, and reports exactly what happened. There&rsquo;s no scripted sequence: every
          step depends on the last result.
        </SectionHead>
        <ol className="grid border-t border-line md:ml-[260px] md:grid-cols-2 xl:grid-cols-5">
          {LOOP.map(([title, text, tools], i) => (
            <li
              key={title}
              className={cn(
                "flex flex-col gap-3 border-b border-line py-7 md:pr-6 xl:border-b-0 xl:border-r xl:px-6 xl:first:pl-0 xl:last:border-r-0",
                i % 2 === 1 && "md:pl-6 xl:pl-6",
              )}
            >
              <span className="font-display text-4xl leading-none text-lemon">0{i + 1}</span>
              <h3 className="font-display text-[22px] leading-tight">{title}</h3>
              <p className="flex-1 text-sm leading-relaxed text-muted">{text}</p>
              <code className="font-mono text-xs text-faint">{tools}</code>
            </li>
          ))}
        </ol>
        <p className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-sm md:ml-[260px]">
          <a href="/docs/agent-loop" className="text-lemon underline decoration-lemon/40 underline-offset-4 hover:decoration-lemon">
            How the agent loop works &rarr;
          </a>
          <a href="/docs/verification" className="text-muted underline decoration-line underline-offset-4 hover:text-foreground">
            How &ldquo;fixed&rdquo; is proven
          </a>
        </p>
      </Wrap>
    </Section>
  );
}

/* ------------------------------------------------------------------ use cases */

const CASES: { title: string; text: string; prompt: React.ReactNode; shell?: boolean; wide?: boolean }[] = [
  {
    title: "Fix a failing test",
    text: "Point Trace at the symptom. It reproduces the failure, finds the root cause (often in a different file from where it crashes) and proves the fix with your own test suite.",
    prompt: <>Checkout fails for gold customers with &lsquo;ValueError: order total cannot be negative&rsquo;. Fix it.</>,
    wide: true,
  },
  {
    title: "Read a stack trace from CI",
    text: "Paste it. Python, JavaScript, Java, Go, Rust and Ruby traces are mapped onto your files, even from a CI machine's paths.",
    prompt: <>This started failing in CI, why? <span className="text-faint">(paste trace)</span></>,
  },
  {
    title: "Understand unfamiliar code",
    text: "Ask questions, get answers rather than bug reports. Follow-ups remember the conversation.",
    prompt: "/explain where is the retry logic for payments?",
  },
  {
    title: "Dig through logs",
    text: "Trace finds log files, pulls the error lines with context, and connects them to the code that wrote them.",
    prompt: "The worker crashed overnight. Check the logs.",
  },
  {
    title: "Review before you commit",
    text: "Trace reads your uncommitted changes and points out bugs, without touching a file.",
    prompt: "/review",
  },
  {
    title: "Fully local, if you want",
    text: "Use Ollama or any OpenAI-compatible server (LM Studio, vLLM, llama.cpp) and nothing leaves your machine.",
    prompt: "trace config set-profile local -p ollama -m qwen2.5-coder:7b",
    shell: true,
    wide: true,
  },
];

export function UseCases() {
  return (
    <Section id="use-cases">
      <Wrap>
        <SectionHead index="04" label="Use cases" title="Ask it like you'd ask a teammate." />
        <div className="grid gap-3 md:ml-[260px] md:grid-cols-2">
          {CASES.map((c) => (
            <article
              key={c.title}
              className={cn(
                "glass flex flex-col gap-3 rounded-lg p-6 transition-colors hover:border-lemon/30",
                c.wide && "md:col-span-2",
              )}
            >
              <h3 className="font-display text-[20px] leading-tight">{c.title}</h3>
              <p className="text-sm leading-relaxed text-muted">{c.text}</p>
              <p className="mt-auto rounded-md border border-line bg-ink/70 px-3.5 py-3 font-mono text-xs leading-relaxed [overflow-wrap:anywhere]">
                <span className="mr-2 text-lemon" aria-hidden>
                  {c.shell ? "$" : "trace >"}
                </span>
                {c.prompt}
              </p>
            </article>
          ))}
        </div>
      </Wrap>
    </Section>
  );
}

/* ------------------------------------------------------------------ safety */

const SAFETY = [
  ["Every change can be undone", <>Originals are backed up before the first edit. <code>trace undo</code> restores them, and skips any file you&rsquo;ve changed since.</>],
  ["Your work in progress is protected", <>Files with uncommitted git changes need your explicit approval, even in <code>auto</code> mode.</>],
  ["“No” means no", "Denied a change? No command can make it either. Trace checks the project after every command and reverts writes to protected files."],
  ["No shell, screened commands", <>Tests and linters run freely. <code>rm</code> and <code>git reset</code> always ask. <code>sudo</code>, <code>git push</code> and <code>npm publish</code> never run.</>],
  ["Fixed means verified", "A claim of success is rejected unless Trace saw a change and then a passing test run that it executed itself."],
  ["Your keys stay yours", "Never written to config or history, redacted from all output, and hidden from every command the agent runs."],
] as const;

export function Safety() {
  return (
    <Section id="safety">
      <Wrap>
        <SectionHead index="05" label="Safety by design" title="An agent you can let into your repo.">
          A model&rsquo;s tool call is a request, never permission. These guarantees are enforced in code, not in the
          prompt, so a bad model answer can&rsquo;t switch them off.
        </SectionHead>
        <ul className="grid border-t border-line md:ml-[260px] md:grid-cols-2 md:gap-x-10">
          {SAFETY.map(([title, text]) => (
            <li key={title} className="grid grid-cols-[18px_1fr] gap-x-4 gap-y-1.5 border-b border-line py-6">
              <span aria-hidden className="mt-1.5 size-[14px] rounded-[3px] bg-lemon" />
              <h3 className="text-[15px] font-semibold">{title}</h3>
              <p className="col-start-2 text-sm leading-relaxed text-muted [&_code]:font-mono [&_code]:text-[0.9em] [&_code]:text-lemon">
                {text}
              </p>
            </li>
          ))}
        </ul>
      </Wrap>
    </Section>
  );
}

/* ------------------------------------------------------------------ usage */

const TABS = [
  {
    id: "start",
    label: "Quick start",
    body: (
      <>
        <C># 1. install (Windows PowerShell: irm https://trace-debugger.vercel.app/install.ps1 | iex)</C>
        {"\ncurl -fsSL https://trace-debugger.vercel.app/install.sh | sh\n\n"}
        <C># 2. bring your own key (or use Ollama: no key at all)</C>
        {"\nexport GEMINI_API_KEY=...\n\n"}
        <C># 3. open the chat in your project; first run walks you through setup</C>
        {"\ncd my-project\ntrace"}
      </>
    ),
  },
  {
    id: "chat",
    label: "Chat",
    body: (
      <>
        <Y>trace &gt;</Y> What discount does a gold customer get?{"\n"}
        <C>  Answer: 20, stored as a whole number in TIER_DISCOUNTS…</C>
        {"\n\n"}
        <Y>trace &gt;</Y> Given that, what would a 100.00 cart total?{"\n"}
        <C>  Answer: 100 × (1 − 20) = −1900, which raises ValueError…</C>
        {"\n\n"}
        <Y>trace &gt;</Y> /mode auto{"\n"}
        <Y>trace &gt;</Y> Fix it.{"\n"}
        <C>  Status: completed (verified_fix) | Undo: trace undo &lt;task&gt;</C>
      </>
    ),
  },
  {
    id: "commands",
    label: "Commands",
    body: (
      <>
        {"trace                           "}<C># open the chat</C>
        {'\ntrace "the checkout test fails" '}<C># one task (= trace run "...")</C>
        {"\ntrace scan                      "}<C># find bugs, fix the proven ones</C>
        {"\ntrace undo [task]               "}<C># restore files a task changed</C>
        {"\ntrace history                   "}<C># past tasks and full traces</C>
        {"\ntrace config test               "}<C># check key, model and quota</C>
        {"\n\n"}<C># in the chat: type / for the menu</C>
        {"\n/fix /explain /review /test /why          "}<C># skills</C>
        {"\n/mode /model /status /undo /scan /skills  "}<C># commands</C>
      </>
    ),
  },
] as const;

function C({ children }: { children: React.ReactNode }) {
  return <span className="text-faint">{children}</span>;
}
function Y({ children }: { children: React.ReactNode }) {
  return <span className="text-lemon">{children}</span>;
}

export function Usage() {
  const [active, setActive] = React.useState<string>(TABS[0].id);
  const refs = React.useRef<(HTMLButtonElement | null)[]>([]);

  const onKey = (e: React.KeyboardEvent, i: number) => {
    const delta = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!delta) return;
    const next = (i + delta + TABS.length) % TABS.length;
    setActive(TABS[next].id);
    refs.current[next]?.focus();
  };

  return (
    <Section id="usage">
      <Wrap>
        <SectionHead index="06" label="Usage" title="Up and running in a minute." />
        <div className="grid gap-10 md:ml-[260px] lg:grid-cols-[1.4fr_1fr]">
          <div className="glass overflow-hidden rounded-lg">
            <div role="tablist" aria-label="Usage examples" className="flex gap-1 overflow-x-auto border-b border-line p-2">
              {TABS.map((t, i) => (
                <button
                  key={t.id}
                  ref={(el) => {
                    refs.current[i] = el;
                  }}
                  role="tab"
                  id={`tab-${t.id}`}
                  aria-controls={`panel-${t.id}`}
                  aria-selected={active === t.id}
                  tabIndex={active === t.id ? 0 : -1}
                  onClick={() => setActive(t.id)}
                  onKeyDown={(e) => onKey(e, i)}
                  className={cn(
                    "whitespace-nowrap rounded px-3.5 py-2 text-sm font-medium transition-colors",
                    active === t.id ? "bg-lemon/12 text-lemon" : "text-muted hover:text-foreground",
                  )}
                >
                  {t.label}
                </button>
              ))}
            </div>
            {TABS.map((t) => (
              <pre
                key={t.id}
                role="tabpanel"
                id={`panel-${t.id}`}
                aria-labelledby={`tab-${t.id}`}
                hidden={active !== t.id}
                className="m-0 min-h-[240px] overflow-x-auto px-5 py-5 font-mono text-[12.5px] leading-[1.8]"
              >
                {t.body}
              </pre>
            ))}
          </div>

          <div>
            <h3 className="font-display text-[22px]">Three modes, your call.</h3>
            <table className="mt-5 w-full border-collapse text-sm">
              <thead>
                <tr className="font-mono text-[11px] uppercase tracking-[0.12em] text-faint">
                  {["Mode", "Edits files", "Commands", "Destructive"].map((h) => (
                    <th key={h} scope="col" className="border-b border-line py-3 pr-3 text-left font-medium">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[
                  ["plan", "never", "asks", "never"],
                  ["confirm", "asks, with diff", "asks", "asks"],
                  ["auto", "yes", "yes", "asks"],
                ].map(([mode, ...cells]) => (
                  <tr key={mode} className="transition-colors hover:bg-white/[0.03]">
                    <th scope="row" className="border-b border-line py-3 pr-3 text-left font-mono font-medium text-lemon">
                      {mode}
                    </th>
                    {cells.map((cell, i) => (
                      <td key={i} className="border-b border-line py-3 pr-3 text-muted">
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-4 text-[13px] leading-relaxed text-faint">
              Tests, linters and read-only git commands run in every mode. <code className="font-mono text-lemon">confirm</code> is the
              default.
            </p>
          </div>
        </div>
      </Wrap>
    </Section>
  );
}

/* ------------------------------------------------------------------ providers, closing, footer */

export function Providers() {
  return (
    <section aria-label="Supported model providers" className="border-y border-line py-8">
      <Wrap className="flex flex-wrap items-baseline gap-x-8 gap-y-3">
        <p className="font-mono text-xs uppercase tracking-[0.18em] text-muted">Bring your own model</p>
        <ul className="flex flex-wrap gap-x-7 gap-y-2 font-display text-[clamp(17px,1.8vw,22px)] text-foreground/65">
          {["Google Gemini", "Groq", "OpenRouter", "Ollama", "OpenAI-compatible"].map((p) => (
            <li key={p} className="transition-colors hover:text-lemon">
              {p}
            </li>
          ))}
        </ul>
      </Wrap>
    </section>
  );
}

export function Closing() {
  return (
    <section className="relative isolate overflow-hidden py-[clamp(96px,14vw,180px)]">
      <GridPulse cell={28} className="-z-10" />
      <Wrap>
        <h2 className="guard max-w-[16ch] font-display text-[clamp(32px,5vw,68px)] leading-[1]">
          Stop reading stack traces <Mark>alone.</Mark>
        </h2>
        <p data-grid-avoid className="guard mt-6 max-w-[54ch] text-[15px] leading-relaxed text-foreground/75 md:text-base">
          Open source and MIT licensed. Every decision Trace makes is logged, and every design choice is documented.
        </p>
        <div className="mt-9 flex max-w-full flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-end">
          <InstallCommand className="sm:w-[540px]" />
          <ButtonLink href="/docs/quickstart">Get started</ButtonLink>
        </div>
      </Wrap>
    </section>
  );
}

export function Footer() {
  const links = [
    ["/", "Home"],
    ["/docs", "Docs"],
    ["/docs/quickstart", "Quickstart"],
    ["/docs/build-log", "Build log"],
    ["/docs/security", "Security"],
    [REPO, "Source"],
  ] as const;
  return (
    <footer className="border-t border-line py-8">
      <Wrap className="flex flex-wrap items-center justify-between gap-6">
        <a href="/" className="flex items-center gap-2 no-underline" aria-label="Trace home">
          <Logo size={22} />
          <span className="font-display text-lg">Trace</span>
        </a>
        <nav aria-label="Footer" className="flex flex-wrap gap-x-5 gap-y-2">
          {links.map(([href, label]) => (
            <a key={label} href={href} className="text-sm text-muted no-underline hover:text-foreground">
              {label}
            </a>
          ))}
        </nav>
        <p className="text-[13px] text-faint">&copy; Trace &middot; open source, MIT</p>
      </Wrap>
    </footer>
  );
}

/* ------------------------------------------------------------------ docs links */

const DOC_LINKS = [
  ["/docs/quickstart", "Quickstart", "Install, add a key, fix your first bug."],
  ["/docs/commands", "Commands and skills", "The slash menu, built-in skills, and your own."],
  ["/docs/verification", "How \u201cfixed\u201d is proven", "The verified-fix invariant and independent test runs."],
  ["/docs/security", "Security model", "What runs, what asks, what never runs."],
  ["/docs/architecture", "Architecture", "Packages, the loop, and the dependency rules."],
  ["/docs/build-log", "Build log", "Ten builds, and what broke when each ran for real."],
] as const;

export function DocsLinks() {
  return (
    <Section id="docs" className="pb-0">
      <Wrap>
        <SectionHead index="07" label="Docs" title="Read the docs. See how it was built.">
          Everything from installing to the agent loop, the safety model and every design decision, written down as it
          was built.
        </SectionHead>
        <ul className="grid gap-3 sm:grid-cols-2 md:ml-[260px] lg:grid-cols-3">
          {DOC_LINKS.map(([href, title, text]) => (
            <li key={href}>
              <a
                href={href}
                className="glass group flex h-full flex-col gap-2 rounded-lg p-5 no-underline transition-colors hover:border-lemon/40"
              >
                <span className="font-display text-[18px] leading-tight group-hover:text-lemon">{title}</span>
                <span className="text-sm leading-relaxed text-muted">{text}</span>
              </a>
            </li>
          ))}
        </ul>
      </Wrap>
    </Section>
  );
}
