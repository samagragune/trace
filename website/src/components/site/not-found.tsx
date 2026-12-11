import { ButtonLink } from "./primitives";

export function NotFoundBody({ path }: { path: string }) {
  return (
    <div className="py-10">
      <p className="mb-4 font-mono text-xs uppercase tracking-[0.18em] text-muted">
        <span className="text-lemon">404</span> / not found
      </p>
      <h1 tabIndex={-1} data-page-title className="font-display text-[clamp(30px,4.2vw,48px)] leading-[1.04] outline-none">
        Nothing at this address.
      </h1>
      <p className="mt-4 max-w-[60ch] break-words text-muted">
        <code className="font-mono text-foreground">{path}</code> doesn&rsquo;t exist. It may have moved.
      </p>
      <div className="mt-8 flex flex-wrap gap-3">
        <ButtonLink href="/docs">Docs home</ButtonLink>
        <ButtonLink href="/" variant="ghost">
          Home
        </ButtonLink>
      </div>
    </div>
  );
}
