"use client";

import type { Citation } from "@movindesk/shared";
import { type ReactNode, useMemo } from "react";
import { type Components, Streamdown } from "streamdown";
import { CitationMark } from "@/components/chat/citation-card";
import { chatMarkdown, CITATION_HREF } from "@/lib/chat/format";
import { useSmoothText } from "@/lib/chat/use-smooth-text";
import { cn } from "@/lib/utils";

const SAFE_LINK = /^(?:https?:|mailto:|tel:)/i;

/** A heading in a chat bubble is a bold line, not a page title. */
const heading: Components["h1"] = ({ children }) => (
  <p className="font-semibold">{children}</p>
);

/** Text in a chat bubble. Everything is sized for a narrow column. */
const TEXT_COMPONENTS: Components = {
  h1: heading,
  h2: heading,
  h3: heading,
  h4: heading,
  h5: heading,
  h6: heading,
  p: ({ children }) => <p>{children}</p>,
  strong: ({ children }) => (
    <strong className="font-semibold">{children}</strong>
  ),
  ul: ({ children }) => (
    <ul className="flex list-disc flex-col gap-1 pl-4.5 marker:text-current/45">
      {children}
    </ul>
  ),
  ol: ({ children, start }) => (
    <ol
      start={start}
      className="flex list-decimal flex-col gap-1 pl-5 marker:text-current/60 marker:tabular-nums"
    >
      {children}
    </ol>
  ),
  li: ({ children }) => (
    <li className="pl-0.5 [&>ol]:mt-1 [&>p]:inline [&>ul]:mt-1">{children}</li>
  ),
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-current/20 pl-3 opacity-85">
      {children}
    </blockquote>
  ),
  hr: () => <hr className="border-current/15" />,
  code: ({ children }) => (
    <code className="rounded bg-current/10 px-1 py-px font-mono text-[0.9em]">
      {children}
    </code>
  ),
  pre: ({ children }) => (
    <pre className="overflow-x-auto rounded-lg bg-current/8 p-2.5 text-xs/relaxed">
      {children}
    </pre>
  ),
  // A wide table scrolls inside the bubble instead of stretching it
  table: ({ children }) => (
    <div className="-mx-1 [scrollbar-width:thin] [scrollbar-color:color-mix(in_oklch,currentColor_25%,transparent)_transparent] overflow-x-auto overscroll-x-contain px-1 pb-1">
      <table className="w-max min-w-full border-collapse text-left text-[13px]">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => <thead>{children}</thead>,
  tbody: ({ children }) => <tbody>{children}</tbody>,
  tr: ({ children }) => (
    <tr className="border-b border-current/12 last:border-0">{children}</tr>
  ),
  th: ({ children }) => (
    <th className="py-1.5 pr-4 align-bottom font-medium whitespace-nowrap last:pr-0">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="max-w-44 py-1.5 pr-4 align-top last:pr-0">{children}</td>
  ),
  // Pictures from elsewhere could track the reader
  img: () => null,
};

/**
 * A message's Markdown, for the widget and the inbox. With `citations`, each [1] is a
 * mark that opens its source; `sourceAction` adds a button to that card.
 */
export function ChatMarkdown<T extends Citation = Citation>({
  body,
  streaming = false,
  citations,
  sourceAction,
  className,
}: {
  body: string;
  streaming?: boolean;
  /** Only for agent replies. Leave it out for text people wrote. */
  citations?: readonly T[];
  sourceAction?: (citation: T) => ReactNode;
  className?: string;
}) {
  const marks = citations !== undefined;
  const shown = useSmoothText(body, streaming);
  const flowing = streaming || shown.length < body.length;
  const components = useMemo<Components>(
    () => ({
      ...TEXT_COMPONENTS,
      a: ({ href, children }) => {
        if (href?.startsWith(CITATION_HREF)) {
          const number = Number(href.slice(CITATION_HREF.length));
          const citation = citations?.find((c) => c.number === number);
          if (!citation && !flowing) return null;
          return (
            <CitationMark
              number={number}
              citation={citation}
              action={citation ? sourceAction?.(citation) : undefined}
            />
          );
        }
        if (!href || !SAFE_LINK.test(href)) return <span>{children}</span>;
        return (
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer nofollow"
            className="font-medium underline decoration-current/40 underline-offset-3 transition-colors hover:decoration-current"
          >
            {children}
          </a>
        );
      },
    }),
    [citations, sourceAction, flowing],
  );
  return (
    <Streamdown
      mode={flowing ? "streaming" : "static"}
      isAnimating={flowing}
      controls={false}
      components={components}
      className={cn("space-y-2 wrap-anywhere", className)}
    >
      {chatMarkdown(shown, marks)}
    </Streamdown>
  );
}
