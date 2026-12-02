import { GridPulse } from "@/components/ui/grid-pulse";

import { ButtonLink, CopyCommand, Mark, REPO, Wrap } from "./primitives";

export function Hero() {
  return (
    <section id="top" className="relative isolate -mt-16 flex min-h-[min(100svh,880px)] items-center overflow-hidden pt-16">
      {/* Starts below the 64px nav so lit cells never sit behind the menu links. */}
      <GridPulse cell={28} className="-z-10 top-16" />
      <Wrap className="py-16 md:py-24">
        <p data-grid-avoid className="mb-7 font-mono text-xs uppercase tracking-[0.18em] text-muted">
          <span className="text-lemon">v0.1.0</span> &nbsp;/&nbsp; open-source debugging agent
        </p>
        <h1 className="guard max-w-[15ch] font-display text-[clamp(44px,8.4vw,116px)] leading-[0.96] tracking-[-0.015em]">
          Describe what's broken.
          <br />
          <span className="whitespace-nowrap">
            <Mark>Trace fixes it.</Mark>
          </span>
        </h1>
        <p data-grid-avoid className="guard mt-8 max-w-[52ch] text-[clamp(17px,1.5vw,20px)] leading-relaxed text-foreground/85">
          A debugging agent for your terminal. It reads your code, forms a hypothesis, edits the file, and only calls
          it fixed after your tests pass. Runs on your machine, with your own model key.
        </p>
        <div className="mt-10 flex max-w-full flex-col gap-3 sm:flex-row sm:flex-wrap">
          <CopyCommand className="sm:w-auto" />
          <ButtonLink href={REPO}>View on GitHub</ButtonLink>
        </div>
        <p data-grid-avoid className="mt-6 font-mono text-xs text-faint">
          Python 3.11+ &nbsp;·&nbsp; Windows, macOS, Linux &nbsp;·&nbsp; MIT &nbsp;·&nbsp; no account, no server
        </p>
      </Wrap>
    </section>
  );
}
