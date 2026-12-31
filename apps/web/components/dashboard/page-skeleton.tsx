import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

/** Waits a moment, so a page that loads quickly never shows it. */
const LATE =
  "animate-fade-in [animation-delay:160ms] motion-reduce:animate-none";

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
export function PageSkeleton({ title }: { title?: string }) {
  return (
    <div aria-busy className="@container flex-1">
      <div className="mx-auto flex w-full max-w-[100rem] flex-col gap-8 px-4 py-6 lg:px-6 lg:py-8">
        <div className="flex flex-col gap-3">
          {title ? (
            <h1 className="font-display text-3xl tracking-[-0.04em]">
              {title}
            </h1>
          ) : null}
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
      aria-label="Loading the inbox"
      className={cn(
        "flex h-[calc(100svh-var(--header-height))] gap-3 p-3 md:h-[calc(100svh-var(--header-height)-1rem)]",
        LATE,
      )}
    >
      <div className={cn(pane, "w-full lg:w-[300px]")} />
      <div className={cn(pane, "hidden flex-1 lg:block")} />
      <div className={cn(pane, "hidden w-[264px] lg:block")} />
    </div>
  );
}
