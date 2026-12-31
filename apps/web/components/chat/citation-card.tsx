"use client";

import type { Citation } from "@movindesk/shared";
import { FileTextIcon } from "lucide-react";
import type { ReactElement, ReactNode } from "react";
import {
  Popover,
  PopoverContent,
  PopoverTitle,
  PopoverTrigger,
} from "@/components/ui/popover";
import { plainQuote, sourceLocation, sourceTitle } from "@/lib/chat/format";

/** Opens a card with the source's name, where in it, and the words quoted from it. */
export function CitationCard({
  citations,
  trigger,
  inlineTrigger = false,
  action,
}: {
  /** One or more quotes from the same source. */
  citations: readonly [Citation, ...Citation[]];
  trigger: ReactElement;
  /** The trigger is a `span` in running text; it still works as a button. */
  inlineTrigger?: boolean;
  /** Members can open the source from here. */
  action?: ReactNode;
}) {
  const [first] = citations;
  return (
    <Popover>
      <PopoverTrigger nativeButton={!inlineTrigger} render={trigger} />
      <PopoverContent
        side="top"
        sideOffset={6}
        className="w-72 max-w-[calc(100vw-1.5rem)] gap-0 p-0"
      >
        <div className="flex items-center gap-2.5 px-3.5 pt-3 pb-2.5">
          <span className="grid size-8 shrink-0 place-items-center rounded-md bg-muted text-muted-foreground">
            <FileTextIcon className="size-4" aria-hidden />
          </span>
          <PopoverTitle className="min-w-0 flex-1 truncate text-sm font-medium">
            {sourceTitle(first.source)}
          </PopoverTitle>
        </div>
        <ul className="flex max-h-56 flex-col gap-3 overflow-y-auto px-3.5 pb-3.5">
          {citations.map((citation) => {
            const location = sourceLocation(citation);
            return (
              <li key={citation.number} className="flex flex-col gap-1">
                <blockquote className="border-l-2 border-foreground/15 pl-3 text-[13px]/relaxed wrap-anywhere text-foreground/85">
                  {citation.quote.split("\n").map((quote) => (
                    <p key={quote} className="not-first:mt-1.5">
                      {plainQuote(quote)}
                    </p>
                  ))}
                </blockquote>
                {location ? (
                  <p className="pl-3.5 text-xs text-muted-foreground">
                    {location}
                  </p>
                ) : null}
              </li>
            );
          })}
        </ul>
        {action ? <div className="border-t px-2 py-1.5">{action}</div> : null}
      </PopoverContent>
    </Popover>
  );
}

/** The small [1] after a sentence. */
export function CitationMark({
  number,
  citation,
  action,
}: {
  number: number;
  /** Unknown while the reply is still streaming. */
  citation: Citation | undefined;
  action?: ReactNode;
}) {
  const className =
    // Inline text, not a box, so a line never breaks between a word and its mark
    "ml-0.5 rounded-[5px] bg-foreground/8 px-1.25 py-0.5 align-[0.12em] text-[10px] leading-none font-medium text-muted-foreground tabular-nums";
  if (!citation) {
    return (
      <span aria-hidden className={className}>
        {number}
      </span>
    );
  }
  return (
    <CitationCard
      citations={[citation]}
      action={action}
      inlineTrigger
      trigger={
        <span
          aria-label={`Source ${number}: ${sourceTitle(citation.source)}`}
          // A bigger touch target than the mark looks
          className={`${className} relative cursor-pointer transition-colors outline-none before:absolute before:-inset-x-1.5 before:-inset-y-2.5 hover:bg-foreground/15 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 data-popup-open:bg-foreground data-popup-open:text-background`}
        >
          {number}
        </span>
      }
    />
  );
}

/** The quotes of a reply, grouped by source, in the order they appear. */
export function groupBySource<T extends Citation>(
  citations: readonly T[],
): [T, ...T[]][] {
  const groups = new Map<string, [T, ...T[]]>();
  for (const citation of citations) {
    const group = groups.get(citation.source);
    if (group) group.push(citation);
    else groups.set(citation.source, [citation]);
  }
  return [...groups.values()];
}

/** Under a reply: the sources it was written from, each opening its card. */
export function CitationSources({
  citations,
}: {
  citations: readonly Citation[];
}) {
  const groups = groupBySource(citations);
  if (groups.length === 0) return null;
  return (
    <ul
      aria-label="Sources"
      className="flex flex-wrap items-center gap-x-3 gap-y-1 px-1"
    >
      {groups.map((group) => (
        <li key={group[0].source} className="max-w-full">
          <CitationCard
            citations={group}
            trigger={
              <button
                type="button"
                className="flex max-w-full cursor-pointer items-center gap-1.5 rounded-sm py-0.5 text-xs text-muted-foreground transition-colors outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 data-popup-open:text-foreground"
              >
                <FileTextIcon className="size-3.5 shrink-0" aria-hidden />
                <span className="truncate">{sourceTitle(group[0].source)}</span>
              </button>
            }
          />
        </li>
      ))}
    </ul>
  );
}
