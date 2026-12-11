import * as React from "react";

import { cn } from "@/lib/utils";

export const REPO = "https://github.com/samagragune/trace";
export const SITE = "https://trace-debugger.vercel.app";
export const INSTALL_SH = `curl -fsSL ${SITE}/install.sh | sh`;
export const INSTALL_PS = `irm ${SITE}/install.ps1 | iex`;

/** Centred column with symmetric gutters (16px minimum on phones). */
export function Wrap({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("mx-auto w-full max-w-[1180px] px-4 sm:px-8", className)} {...props} />;
}

/** Numbered section header: "02 / How it works" in mono, then a stencil headline. */
export function SectionHead({
  index,
  label,
  title,
  children,
}: {
  index: string;
  label: string;
  title: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <header className="mb-12 grid gap-5 border-t border-line pt-6 md:mb-16 md:grid-cols-[minmax(0,220px)_1fr] md:gap-10">
      <p className="font-mono text-xs uppercase tracking-[0.18em] text-muted">
        <span className="text-lemon">{index}</span> / {label}
      </p>
      <div className="grid gap-5">
        <h2 className="font-display text-[clamp(28px,3.6vw,46px)] leading-[1.02] tracking-[-0.01em] [text-wrap:balance]">
          {title}
        </h2>
        {children ? <p className="max-w-[62ch] text-[15px] leading-relaxed text-muted md:text-base">{children}</p> : null}
      </div>
    </header>
  );
}

export function Section({ id, className, ...props }: React.ComponentProps<"section">) {
  return <section id={id} className={cn("relative py-[clamp(80px,11vw,136px)]", className)} {...props} />;
}

export function ButtonLink({
  variant = "primary",
  className,
  ...props
}: React.ComponentProps<"a"> & { variant?: "primary" | "ghost" }) {
  return (
    <a
      className={cn(
        "inline-flex h-11 items-center justify-center gap-2 rounded-md px-5 text-sm font-semibold no-underline transition-colors",
        variant === "primary"
          ? "bg-lemon text-charcoal hover:bg-[#fff8a0]"
          : "border border-line text-foreground hover:border-foreground/40 hover:bg-white/5",
        className,
      )}
      {...props}
    />
  );
}

export const INSTALLS = [
  { id: "unix", label: "macOS / Linux", command: INSTALL_SH },
  { id: "windows", label: "Windows (PowerShell)", command: INSTALL_PS },
] as const;

/** A command as a copy button, with a polite status message for screen readers. */
export function CopyCommand({ command = INSTALL_SH, prompt = "$", className }: { command?: string; prompt?: string; className?: string }) {
  const [state, setState] = React.useState<"idle" | "copied" | "failed">("idle");
  React.useEffect(() => {
    if (state === "idle") return;
    const t = window.setTimeout(() => setState("idle"), 1800);
    return () => window.clearTimeout(t);
  }, [state]);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(command);
      setState("copied");
    } catch {
      setState("failed");
    }
  };

  return (
    <button
      type="button"
      onClick={copy}
      className={cn(
        "glass group flex min-h-11 w-full min-w-0 max-w-full items-center gap-3 rounded-md py-1.5 pl-4 pr-1.5 text-left font-mono text-xs transition-colors hover:border-lemon/50",
        className,
      )}
      aria-label={`Copy command: ${command}`}
    >
      <span aria-hidden className="text-lemon">{prompt}</span>
      <code className="min-w-0 flex-1 break-all leading-relaxed">{command}</code>
      <span
        aria-hidden
        className="ml-auto flex-none rounded bg-white/8 px-2.5 py-1.5 font-sans text-xs font-medium text-muted transition-colors group-hover:bg-lemon group-hover:text-charcoal"
      >
        {state === "copied" ? "Copied" : state === "failed" ? "Select it" : "Copy"}
      </span>
      <span role="status" className="sr-only">
        {state === "copied" ? "Command copied to clipboard" : state === "failed" ? "Copy failed" : ""}
      </span>
    </button>
  );
}

/** The one-line installer, with a toggle between the shell script and the PowerShell one. */
export function InstallCommand({ className }: { className?: string }) {
  const [os, setOs] = React.useState<(typeof INSTALLS)[number]["id"]>(() =>
    typeof navigator !== "undefined" && /Win/i.test(navigator.userAgent) ? "windows" : "unix",
  );
  const current = INSTALLS.find((i) => i.id === os) ?? INSTALLS[0];
  return (
    <div className={cn("grid w-full min-w-0 max-w-[600px] gap-2", className)}>
      <div role="group" aria-label="Operating system" data-grid-avoid className="flex flex-wrap gap-1">
        {INSTALLS.map((i) => (
          <button
            key={i.id}
            type="button"
            aria-pressed={os === i.id}
            onClick={() => setOs(i.id)}
            className={cn(
              "rounded px-2.5 py-1 font-mono text-[11px] transition-colors",
              os === i.id ? "bg-lemon/12 text-lemon" : "text-faint hover:text-foreground",
            )}
          >
            {i.label}
          </button>
        ))}
      </div>
      <CopyCommand command={current.command} prompt={os === "windows" ? ">" : "$"} />
    </div>
  );
}

export function Mark({ children }: { children: React.ReactNode }) {
  return <span className="mark">{children}</span>;
}
