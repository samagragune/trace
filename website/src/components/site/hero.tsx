import { GridPulse } from "@/components/ui/grid-pulse";

import { ButtonLink, InstallCommand, Mark, REPO, Wrap } from "./primitives";

export function Hero() {
  return (
    <section id="top" className="relative isolate -mt-16 flex min-h-[min(100svh,800px)] items-center overflow-hidden pt-16">
      {/* Starts below the 64px nav so lit cells never sit behind the menu links. */}
      <GridPulse cell={28} className="-z-10 top-16" />
      <Wrap className="py-16 md:py-24">
        <p data-grid-avoid className="mb-7 font-mono text-xs uppercase tracking-[0.18em] text-muted">
          <span className="text-lemon">v0.1.0</span> &nbsp;/&nbsp; open-source debugging agent
        </p>
        <h1 className="guard max-w-[16ch] font-display text-[clamp(36px,6vw,84px)] leading-[1] tracking-[-0.01em]">
          From stack trace
          <br />
          to{" "}
          <span className="whitespace-nowrap">
            <Mark>passing tests.</Mark>
          </span>
        </h1>
        <p data-grid-avoid className="guard mt-7 max-w-[56ch] text-[clamp(15px,1.2vw,17px)] leading-relaxed text-foreground/80">
          A standalone debugging agent for your terminal. It investigates the failure, diagnoses the root cause, makes
          the smallest fix, and reruns your test suite before calling anything done. Runs locally, with your own
          model key.
        </p>
        <div className="mt-9 flex max-w-full flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-end">
          <InstallCommand className="sm:w-[540px]" />
          <div className="flex flex-wrap gap-3">
            <ButtonLink href="/docs/quickstart">Get started</ButtonLink>
            <ButtonLink href={REPO} variant="ghost">
              Source
            </ButtonLink>
          </div>
        </div>
        <p data-grid-avoid className="mt-6 font-mono text-xs text-faint">
          Python 3.11+ &nbsp;·&nbsp; Windows, macOS, Linux &nbsp;·&nbsp; MIT &nbsp;·&nbsp; no account, no server &nbsp;·&nbsp; then run <span className="text-muted">trace</span>
        </p>
      </Wrap>
    </section>
  );
}
