import * as React from "react";

import { Section, SectionHead, Wrap } from "./primitives";

/** Condensed from a recorded run (docs/BUILD_LOG.md, Build 004). Segments: [style, text]. */
type Seg = [style: "" | "y" | "dim" | "ok" | "bad" | "b", text: string];
type Step = { delay: number; segs: Seg[] } | { delay: number; type: string };

const PROMPT = "Checkout fails for gold customers with 'ValueError: order total cannot be negative'. Fix it.";

const SCRIPT: Step[] = [
  {
    delay: 0,
    segs: [
      ["y", " _\n| |_ _ __ __ _  ___ ___"], ["dim", "     v0.1.0\n"],
      ["y", "| __| '__/ _` |/ __/ _ \\"], ["dim", "    project  ~/buggy-shop\n"],
      ["y", "| |_| | | (_| | (_|  __/"], ["dim", "    model    gemini-3.5-flash-lite\n"],
      ["y", " \\__|_|  \\__,_|\\___\\___|"], ["dim", "    mode     auto\n\n"],
    ],
  },
  { delay: 500, type: PROMPT },
  { delay: 700, segs: [["dim", "Context: Python | tests: python -m pytest | error text found at shop/checkout.py:7\n\n"]] },
  { delay: 700, segs: [["b", "Step 1"], ["y", "  -> "], ["", "run_tests()                    "], ["bad", "tests failed: 1 failed\n"]] },
  { delay: 400, segs: [["y", "        -> "], ["", "read_file(shop/checkout.py)    "], ["ok", "ok\n"]] },
  { delay: 400, segs: [["y", "        -> "], ["", 'search_code("gold")            '], ["ok", "ok"], ["dim", " 3 matches\n"]] },
  { delay: 600, segs: [["b", "Step 3"], ["y", "  -> "], ["", "read_file(shop/pricing.py)     "], ["ok", "ok\n"]] },
  { delay: 350, segs: [["y", "        -> "], ["", "read_file(shop/discounts.py)   "], ["ok", "ok\n"]] },
  {
    delay: 700,
    segs: [["b", "Step 5"], ["y", "  hypothesis #1 supported: "], ["", "TIER_DISCOUNTS stores 20, not 0.20,\n          so subtotal * (1 - 20) goes negative\n"]],
  },
  {
    delay: 800,
    segs: [
      ["b", "Step 6"], ["y", "  -> "], ["", "edit_file(shop/discounts.py)   "], ["ok", "modified +3/-3\n"],
      ["dim", '            -    "gold": 20,\n'], ["ok", '            +    "gold": 0.20,\n'],
    ],
  },
  { delay: 800, segs: [["b", "Step 7"], ["y", "  -> "], ["", "run_tests()                    "], ["ok", "tests passed: 1 passed\n"]] },
  { delay: 800, segs: [["b", "Step 8"], ["y", "  Trace is verifying independently: "], ["", "python -m pytest  "], ["ok", "passed\n\n"]] },
  {
    delay: 600,
    segs: [
      ["ok", "Status: completed (verified_fix)\n"], ["dim", "Files changed: shop/discounts.py\n"],
      ["dim", "Originals are backed up. Undo all changes: trace undo df16d42a\n\n"], ["y", "trace"], ["dim", " > "],
    ],
  },
];

const STYLE: Record<Seg[0], string> = {
  "": "",
  y: "text-lemon",
  dim: "text-faint",
  ok: "text-ok",
  bad: "text-bad",
  b: "font-medium text-foreground",
};

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function useReplay(target: React.RefObject<HTMLElement | null>) {
  const [segs, setSegs] = React.useState<Seg[]>([]);
  const [done, setDone] = React.useState(false);
  const run = React.useRef(0);

  const play = React.useCallback(async () => {
    const id = ++run.current;
    setDone(false);
    setSegs([]);
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const all: Seg[] = [];
    for (const step of SCRIPT) {
      if ("type" in step) {
        const prompt: Seg[] = [["y", "trace"], ["dim", " > "]];
        if (reduce) {
          all.push(...prompt, ["", `${step.type}\n\n`]);
          continue;
        }
        await sleep(step.delay);
        if (id !== run.current) return;
        all.push(...prompt);
        for (let i = 1; i <= step.type.length; i++) {
          if (id !== run.current) return;
          setSegs([...all, ["", step.type.slice(0, i)]]);
          await sleep(14);
        }
        all.push(["", `${step.type}\n\n`]);
        setSegs([...all]);
        continue;
      }
      all.push(...step.segs);
      if (reduce) continue;
      await sleep(step.delay);
      if (id !== run.current) return;
      setSegs([...all]);
    }
    setSegs([...all]);
    setDone(true);
  }, []);

  React.useEffect(() => {
    const el = target.current;
    if (!el) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          void play();
          io.disconnect();
        }
      },
      { threshold: 0.3 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      run.current++; // stop any replay in flight
    };
  }, [play, target]);

  return { segs, done, play };
}

const STATS = [
  ["8", "steps from bug report to verified fix"],
  ["53s", "wall time on Gemini 3.5 Flash-Lite"],
  ["3 lines", "changed, confirmed with git diff"],
  ["1 command", "to undo it: trace undo"],
] as const;

export function Demo() {
  const term = React.useRef<HTMLPreElement>(null);
  const { segs, done, play } = useReplay(term);

  return (
    <Section id="demo">
      <Wrap>
        <SectionHead index="01" label="See it work" title="A real fix, start to finish.">
          A replay of an actual recorded run: Trace reproduces the failure, follows the crash across three files, makes
          one edit, then re-runs the tests itself before it says &ldquo;fixed&rdquo;.
        </SectionHead>

        <figure className="glass overflow-hidden rounded-lg md:ml-[260px]">
          <div className="flex items-center gap-2 border-b border-line bg-white/[0.03] px-4 py-3">
            <span className="size-2.5 rounded-full bg-lemon" />
            <span className="size-2.5 rounded-full bg-white/15" />
            <span className="size-2.5 rounded-full bg-white/15" />
            <span className="ml-3 font-mono text-xs text-faint">~/buggy-shop — trace</span>
            <button
              type="button"
              onClick={() => void play()}
              className="ml-auto rounded border border-line px-2.5 py-1 font-mono text-xs text-muted transition-colors hover:border-lemon/50 hover:text-foreground"
            >
              Replay
            </button>
          </div>
          <pre
            ref={term}
            aria-label="Terminal replay of a Trace session fixing a checkout bug"
            className="m-0 min-h-[430px] overflow-x-auto whitespace-pre px-5 py-5 font-mono text-[11.5px] leading-[1.7] sm:text-[12.5px]"
          >
            {segs.map(([style, text], i) => (
              <span key={i} className={STYLE[style]}>
                {text}
              </span>
            ))}
            {done ? <span aria-hidden className="inline-block h-[1.05em] w-2 translate-y-0.5 animate-[blink_1s_steps(1)_infinite] bg-lemon" /> : null}
          </pre>
          <figcaption className="sr-only">
            Trace runs the failing test, reads checkout.py, pricing.py and discounts.py, finds that discounts are stored as
            whole numbers, edits discounts.py, re-runs the tests, verifies independently, and reports a verified fix.
          </figcaption>
        </figure>

        <dl className="mt-8 grid grid-cols-2 border-t border-line md:ml-[260px] md:grid-cols-4">
          {STATS.map(([value, label]) => (
            <div key={value} className="border-b border-line py-5 pr-4 md:border-b-0 md:border-r md:px-5 md:first:pl-0 md:last:border-r-0">
              <dt className="sr-only">{label}</dt>
              <dd className="m-0 whitespace-nowrap font-display text-[clamp(22px,2vw,28px)] leading-none text-lemon">{value}</dd>
              <dd className="m-0 mt-2 text-sm leading-snug text-muted">{label}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-4 text-[13px] text-faint md:ml-[260px]">
          From one recorded run in{" "}
          <a className="text-muted underline decoration-line underline-offset-4 hover:text-foreground" href="https://github.com/samagragune/trace/blob/main/docs/BUILD_LOG.md">
            docs/BUILD_LOG.md
          </a>{" "}
          (Build 004). Results vary by model and project.
        </p>
      </Wrap>
    </Section>
  );
}
