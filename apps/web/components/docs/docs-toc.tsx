"use client";

import { ChevronDownIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";
import type { TocItem } from "./types";

/** The last heading that has scrolled past the top of the page. */
function useCurrentHeading(items: readonly TocItem[]): string | undefined {
  const [current, setCurrent] = useState<string | undefined>(items[0]?.id);

  useEffect(() => {
    let frame = 0;
    const update = () => {
      frame = 0;
      const atEnd =
        window.innerHeight + window.scrollY >=
        document.documentElement.scrollHeight - 2;
      const passed = items.filter((item) => {
        const top = document.getElementById(item.id)?.getBoundingClientRect();
        return top !== undefined && top.top < 140;
      });
      setCurrent((atEnd ? items.at(-1) : (passed.at(-1) ?? items[0]))?.id);
    };
    const schedule = () => {
      frame ||= requestAnimationFrame(update);
    };
    schedule();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
    };
  }, [items]);

  return current;
}

function TocLinks({
  items,
  current,
  onNavigate,
}: {
  items: readonly TocItem[];
  current?: string;
  onNavigate?: () => void;
}) {
  return (
    <ul className="flex flex-col gap-2.5 text-[13px]/snug">
      {items.map((item) => (
        <li key={item.id} className={cn(item.nested && "pl-4")}>
          <a
            href={`#${item.id}`}
            onClick={onNavigate}
            aria-current={item.id === current ? "location" : undefined}
            className="rounded-sm text-muted-foreground transition-colors outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current]:font-medium aria-[current]:text-foreground"
          >
            {item.title}
          </a>
        </li>
      ))}
    </ul>
  );
}

export function DocsToc({ items }: { items: readonly TocItem[] }) {
  const current = useCurrentHeading(items);
  return (
    <nav aria-label="On this page" className="flex flex-col gap-3.5">
      <p className="text-[13px] font-medium">On this page</p>
      <TocLinks items={items} current={current} />
    </nav>
  );
}

/** For screens without room for the column on the right. */
export function DocsTocMenu({ items }: { items: readonly TocItem[] }) {
  const [open, setOpen] = useState(false);
  return (
    <Collapsible
      open={open}
      onOpenChange={setOpen}
      className="rounded-xl bg-muted/50"
    >
      <CollapsibleTrigger
        render={
          <Button
            variant="ghost"
            size="lg"
            className="h-11 w-full justify-between rounded-xl px-4"
          />
        }
      >
        On this page
        <ChevronDownIcon
          data-icon="inline-end"
          className={cn("transition-transform", open && "rotate-180")}
        />
      </CollapsibleTrigger>
      <CollapsibleContent className="h-(--collapsible-panel-height) overflow-hidden transition-[height] duration-200 data-ending-style:h-0 data-starting-style:h-0 motion-reduce:transition-none">
        <nav aria-label="On this page" className="px-4 pt-1 pb-4">
          <TocLinks items={items} onNavigate={() => setOpen(false)} />
        </nav>
      </CollapsibleContent>
    </Collapsible>
  );
}
