import { type Citation, sourceFileExtension } from "@movindesk/shared";

/** Line breaks a model wrote as the two characters `\` and `n`. */
const ESCAPED_BREAK = /\\r\\n|\\n/g;
const MARK = /[ \t]*\[(\d{1,2})\](?!\()/g;
/** "30 days [1]." reads better as "30 days.[1]" */
const MARKS_BEFORE_STOP = /((?:[ \t]*\[\d{1,2}\])+)([.!?।,;:])(?=\s|$)/g;

/** A word joiner: the mark never starts a new line. */
const NO_BREAK = "\u2060";

export const CITATION_HREF = "#source-";

/** Markdown ready to render: real line breaks, and each [1] as a link to its source. */
export function chatMarkdown(body: string, withMarks: boolean): string {
  const text = body.replace(ESCAPED_BREAK, "\n");
  if (!withMarks) return text;
  return text
    .replace(MARKS_BEFORE_STOP, "$2$1")
    .replace(MARK, `${NO_BREAK}[$1](${CITATION_HREF}$1)`);
}

/** `returns_policy.v2.pdf` → `Returns policy.v2`. A title someone typed stays as it is. */
export function sourceTitle(name: string): string {
  const extension = sourceFileExtension(name);
  if (!extension) return name;
  const title = name
    .slice(0, -extension.length)
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return title ? title.charAt(0).toUpperCase() + title.slice(1) : name;
}

/** Where in the source: "Returns", "Returns, page 4". `null` when it isn't known. */
export function sourceLocation(
  citation: Pick<Citation, "section" | "page">,
): string | null {
  const section = citation.section?.split(" > ").at(-1)?.trim();
  const page = citation.page === null ? null : `page ${citation.page}`;
  if (section && page) return `${section}, ${page}`;
  if (section) return section;
  return page ? `Page ${citation.page}` : null;
}

/** A quote as plain words: no table pipes, bold marks or bullets. */
export function plainQuote(quote: string): string {
  return quote
    .replace(ESCAPED_BREAK, " ")
    .replace(/\|?\s*:?-{3,}:?\s*(?=\|)/g, "")
    .replace(/^\s*\|\s*|\s*\|\s*$/g, "")
    .replace(/\s*\|\s*/g, " · ")
    .replace(/[*_`]{1,3}(?=\S)|(?<=\S)[*_`]{1,3}/g, (marks, offset, all) =>
      // An underscore inside a word is part of it, like in price_inr
      marks === "_" &&
      /\w/.test(all[offset - 1] ?? " ") &&
      /\w/.test(all[offset + 1] ?? " ")
        ? marks
        : "",
    )
    .replace(/^\s*(?:#{1,6}|[-+•])\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}
