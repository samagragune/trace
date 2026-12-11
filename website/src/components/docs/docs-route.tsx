import * as React from "react";

import { findPage } from "@/docs/pages";
import { useArrival } from "@/lib/router";

import { NotFoundBody } from "../site/not-found";
import { DocsLayout, DocsShell } from "./docs-layout";

/** Everything under /docs. Loaded as its own chunk, so the landing page doesn't carry the docs. */
export default function DocsRoute({ path, hash }: { path: string; hash: string }) {
  const doc = findPage(path);
  const title = doc?.page.title;

  React.useEffect(() => {
    document.title = title ? `${title} — Trace docs` : "Not found — Trace";
  }, [title]);
  useArrival(path, hash, true);

  if (!doc) {
    return (
      <DocsShell current={path}>
        <NotFoundBody path={path} />
      </DocsShell>
    );
  }
  return <DocsLayout key={doc.page.path} page={doc.page} prev={doc.prev} next={doc.next} />;
}
