"use client";

import { usePathname } from "next/navigation";
import { LATE, LoadingArea } from "@/components/loading-screen";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { sectionFor } from "@/lib/dashboard-sections";
import { cn } from "@/lib/utils";

function CardSkeleton({ rows }: { rows: number }) {
  return (
    <div className="flex flex-col gap-3">
      <Skeleton className="h-5 w-36" />
      <div className="flex flex-col gap-6 rounded-xl bg-card p-5 ring-1 ring-foreground/10">
        {Array.from({ length: rows }, (_, row) => (
          <Skeleton key={row} className="h-4 w-full odd:w-2/3" />
        ))}
      </div>
    </div>
  );
}

/** A section while it loads: its real title, and quiet shapes where the content goes. */
export function PageSkeleton() {
  const section = sectionFor(usePathname());
  // The home section is about the widget, and its page says so.
  const title = section?.key === "home" ? "Widget" : section?.title;
  return (
    <div aria-busy className="@container flex-1">
      <div className="mx-auto flex w-full max-w-[100rem] flex-col gap-8 px-4 py-6 lg:px-6 lg:py-8">
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-3">
            {title ? (
              <h1 className="font-display text-3xl tracking-[-0.04em]">
                {title}
              </h1>
            ) : null}
            <Spinner
              className={cn("size-5 text-muted-foreground", !title && "my-2")}
            />
          </div>
          <Skeleton className={cn("h-4 w-72 max-w-full", LATE)} />
        </div>
        <div
          className={cn(
            "grid gap-8 @4xl:grid-cols-[minmax(0,1fr)_21rem] @7xl:grid-cols-[minmax(0,1fr)_26rem]",
            LATE,
          )}
        >
          <CardSkeleton rows={5} />
          <CardSkeleton rows={3} />
        </div>
      </div>
    </div>
  );
}

/** The inbox's three panes, empty. */
export function InboxSkeleton() {
  const pane = "h-full rounded-xl bg-card ring-1 ring-foreground/10";
  return (
    <div
      aria-busy
      className={cn(
        "flex h-[calc(100svh-var(--header-height))] gap-3 p-3 md:h-[calc(100svh-var(--header-height)-1rem)]",
        LATE,
      )}
    >
      <div className={cn(pane, "flex w-full lg:w-[300px]")}>
        <LoadingArea label="Loading the inbox" className="lg:hidden" />
      </div>
      <div className={cn(pane, "hidden flex-1 lg:flex")}>
        <LoadingArea label="Loading the inbox" />
      </div>
      <div className={cn(pane, "hidden w-[264px] lg:block")} />
    </div>
  );
}
