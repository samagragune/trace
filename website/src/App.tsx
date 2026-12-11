import * as React from "react";

import { Demo } from "@/components/site/demo";
import { Hero } from "@/components/site/hero";
import { Nav } from "@/components/site/nav";
import { NotFoundBody } from "@/components/site/not-found";
import { Wrap } from "@/components/site/primitives";
import { Closing, DocsLinks, Footer, How, Providers, Safety, Usage, UseCases } from "@/components/site/sections";
import { Talk } from "@/components/site/talk";
import { useArrival, useLinkInterception, useLocation } from "@/lib/router";

const DocsRoute = React.lazy(() => import("@/components/docs/docs-route"));

const HOME_TITLE = "Trace · a debugging agent for your terminal";

function Landing({ path, hash }: { path: string; hash: string }) {
  React.useEffect(() => {
    document.title = HOME_TITLE;
  }, []);
  useArrival(path, hash, false);
  return (
    <>
      <Hero />
      <Demo />
      <How />
      <Talk />
      <UseCases />
      <Safety />
      <Usage />
      <Providers />
      <DocsLinks />
      <Closing />
    </>
  );
}

function NotFound({ path, hash }: { path: string; hash: string }) {
  React.useEffect(() => {
    document.title = "Not found — Trace";
  }, []);
  useArrival(path, hash, true);
  return (
    <Wrap>
      <NotFoundBody path={path} />
    </Wrap>
  );
}

function Loading() {
  return (
    <Wrap className="py-24">
      <p className="font-mono text-xs text-faint" role="status">
        Loading the docs…
      </p>
    </Wrap>
  );
}

export default function App() {
  useLinkInterception();
  const { path, hash } = useLocation();

  let page: React.ReactNode;
  if (path === "/") page = <Landing path={path} hash={hash} />;
  else if (path === "/docs" || path.startsWith("/docs/"))
    page = (
      <React.Suspense fallback={<Loading />}>
        <DocsRoute path={path} hash={hash} />
      </React.Suspense>
    );
  else page = <NotFound path={path} hash={hash} />;

  return (
    <>
      <a
        href="#main"
        className="absolute left-[-9999px] top-2 z-[100] rounded bg-lemon px-3.5 py-2 font-semibold text-charcoal focus:left-2"
      >
        Skip to content
      </a>
      <Nav />
      <main id="main" tabIndex={-1} className="outline-none">
        {page}
      </main>
      <Footer />
    </>
  );
}
