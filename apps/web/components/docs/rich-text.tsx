import Link from "next/link";
import { Fragment, type ReactNode } from "react";

const TOKENS = /(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))/g;
const LINK = /^\[([^\]]+)\]\(([^)]+)\)$/;

export const linkClass =
  "rounded-sm font-medium text-foreground underline decoration-foreground/30 underline-offset-4 transition-colors outline-none hover:decoration-foreground focus-visible:ring-3 focus-visible:ring-ring/50";

function token(text: string): ReactNode {
  if (text.startsWith("`")) {
    return (
      <code className="rounded-md bg-muted px-1.5 py-0.5 font-mono text-[0.875em] wrap-break-word">
        {text.slice(1, -1)}
      </code>
    );
  }
  if (text.startsWith("**")) {
    return (
      <strong className="font-semibold text-foreground">
        {text.slice(2, -2)}
      </strong>
    );
  }
  const link = text.match(LINK);
  if (link?.[1] && link[2]) {
    return (
      <Link href={link[2]} className={linkClass}>
        {link[1]}
      </Link>
    );
  }
  return text;
}

/** The few inline styles docs copy needs, so the pages stay plain text. */
export function RichText({ children }: { children: string }) {
  return children
    .split(TOKENS)
    .map((part, i) => <Fragment key={i}>{token(part)}</Fragment>);
}
