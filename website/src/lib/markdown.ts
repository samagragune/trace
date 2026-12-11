import { Marked, type Tokens } from "marked";

/** Docs content is our own Markdown, rendered at runtime with marked. */

const escapeHtml = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

export function slugify(text: string) {
  return (
    text
      .toLowerCase()
      .replace(/<[^>]+>/g, "")
      .replace(/&[a-z]+;|&#\d+;/g, "")
      .replace(/[`*_~"'()[\]{}:.,!?/\\]/g, "")
      .trim()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "") || "section"
  );
}

export type Heading = { id: string; text: string };

export function renderMarkdown(src: string): { html: string; headings: Heading[] } {
  const seen = new Map<string, number>();
  const headings: Heading[] = [];
  const md = new Marked({ gfm: true });

  md.use({
    renderer: {
      heading({ tokens, depth, text }: Tokens.Heading) {
        const inner = this.parser.parseInline(tokens);
        if (depth !== 2 && depth !== 3) return `<h${depth}>${inner}</h${depth}>\n`;
        const base = slugify(text);
        const n = seen.get(base) ?? 0;
        seen.set(base, n + 1);
        const id = n ? `${base}-${n + 1}` : base;
        if (depth === 2) headings.push({ id, text: text.replace(/`/g, "") });
        return `<h${depth} id="${id}"><a class="anchor" href="#${id}" aria-hidden="true" tabindex="-1">#</a>${inner}</h${depth}>\n`;
      },
      code({ text, lang }: Tokens.Code) {
        const language = (lang ?? "").trim().split(/\s+/)[0];
        const label = language ? `<span class="code-lang">${escapeHtml(language)}</span>` : "";
        return (
          `<div class="code-block">${label}` +
          `<button type="button" class="copy-btn" data-copy>Copy</button>` +
          `<pre><code>${escapeHtml(text.replace(/\n$/, ""))}</code></pre></div>\n`
        );
      },
      link({ href, title, tokens }: Tokens.Link) {
        // marked's default link renderer, plus rel/target for links that leave the site.
        const inner = this.parser.parseInline(tokens);
        const external = /^https?:\/\//.test(href) && !href.startsWith("https://trace-debugger.vercel.app/docs");
        const t = title ? ` title="${escapeHtml(title)}"` : "";
        const rel = external ? ` rel="noopener noreferrer"` : "";
        return `<a href="${escapeHtml(href)}"${t}${rel}>${inner}</a>`;
      },
    },
  });

  const raw = md.parse(src, { async: false });
  // Wide tables scroll inside their own box instead of widening the page.
  const html = raw.replace(/<table>/g, '<div class="table-wrap"><table>').replace(/<\/table>/g, "</table></div>");
  return { html, headings };
}
