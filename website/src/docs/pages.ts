import agentLoop from "./agent-loop.md?raw";
import architecture from "./architecture.md?raw";
import buildLog from "./build-log.md?raw";
import chat from "./chat.md?raw";
import cli from "./cli.md?raw";
import commands from "./commands.md?raw";
import configuration from "./configuration.md?raw";
import decisions from "./decisions.md?raw";
import evaluation from "./evaluation.md?raw";
import install from "./install.md?raw";
import introduction from "./introduction.md?raw";
import limitations from "./limitations.md?raw";
import models from "./models.md?raw";
import modes from "./modes.md?raw";
import quickstart from "./quickstart.md?raw";
import scan from "./scan.md?raw";
import security from "./security.md?raw";
import tools from "./tools.md?raw";
import troubleshooting from "./troubleshooting.md?raw";
import verification from "./verification.md?raw";

export type DocPage = {
  path: string;
  title: string;
  /** Shorter label for the sidebar, when the title is long. */
  nav?: string;
  summary: string;
  body: string;
};

export type DocGroup = { label: string; pages: DocPage[] };

export const GROUPS: DocGroup[] = [
  {
    label: "Start here",
    pages: [
      { path: "/docs", title: "Introduction", summary: "What Trace is, what it does, and the rules it works by.", body: introduction },
      { path: "/docs/quickstart", title: "Quickstart", summary: "Install, add a model key, and fix your first bug in a few minutes.", body: quickstart },
      { path: "/docs/install", title: "Install", summary: "The one-line installer, manual installs, updates, and installing from a clone.", body: install },
    ],
  },
  {
    label: "Use it",
    pages: [
      { path: "/docs/chat", title: "Talking to Trace", summary: "The chat: plain-language requests, questions, follow-ups and outcomes.", body: chat },
      { path: "/docs/commands", title: "Slash commands and skills", nav: "Commands and skills", summary: "The slash menu, built-in commands and skills, and how to write your own.", body: commands },
      { path: "/docs/modes", title: "Modes, approvals and undo", summary: "What Trace may do without asking, what always asks, and how to take a change back.", body: modes },
      { path: "/docs/scan", title: "Finding bugs with scan", summary: "Let Trace find bugs on its own, grade the evidence, and fix what it can prove.", body: scan },
      { path: "/docs/models", title: "Choosing a model", summary: "Providers, profiles, keys, and which models to start with.", body: models },
      { path: "/docs/configuration", title: "Configuration", summary: "Every setting in config.toml, and what is refused.", body: configuration },
    ],
  },
  {
    label: "How it was built",
    pages: [
      { path: "/docs/architecture", title: "Architecture", summary: "The packages, how they depend on each other, and what one run does.", body: architecture },
      { path: "/docs/agent-loop", title: "The agent loop", summary: "Observe, reason, act, verify: how a task runs and how it ends.", body: agentLoop },
      { path: "/docs/tools", title: "Tools", summary: "The tool contract and the 17 tools the model can ask for.", body: tools },
      { path: "/docs/verification", title: "How “fixed” is proven", nav: "How “fixed” is proven", summary: "The verified-fix invariant, independent verification, and patched, diagnosed and answered outcomes.", body: verification },
      { path: "/docs/security", title: "Security model", summary: "Authorization, the project boundary, protected work, secrets, and what Trace does not do.", body: security },
      { path: "/docs/evaluation", title: "Evaluation: SWE-bench Lite", nav: "Evaluation", summary: "How Trace will be measured, and why there is no score yet.", body: evaluation },
      { path: "/docs/build-log", title: "Build log", summary: "Builds 001 to 010: what was built, why, and what broke when it ran for real.", body: buildLog },
      { path: "/docs/decisions", title: "Design decisions", summary: "The architecture decisions that shape Trace most, and the alternatives rejected.", body: decisions },
    ],
  },
  {
    label: "Reference",
    pages: [
      { path: "/docs/cli", title: "CLI reference", summary: "Every command and option.", body: cli },
      { path: "/docs/troubleshooting", title: "Troubleshooting", summary: "Fixes for install, key, model and task problems.", body: troubleshooting },
      { path: "/docs/limitations", title: "Limitations", summary: "What Trace doesn't do yet, and what's known to be rough.", body: limitations },
    ],
  },
];

export const PAGES: DocPage[] = GROUPS.flatMap((g) => g.pages);

export function findPage(path: string) {
  const index = PAGES.findIndex((p) => p.path === path);
  return index === -1 ? null : { page: PAGES[index], prev: PAGES[index - 1], next: PAGES[index + 1] };
}
