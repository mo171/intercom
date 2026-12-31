import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * A dashboard page that fills the width it gets: the main content, and a narrower
 * column beside it once there's room. Below that they stack.
 */
export function PageColumns({
  title,
  description,
  aside,
  asideFirst = false,
  children,
}: {
  title: string;
  description?: ReactNode;
  aside: ReactNode;
  /** When stacked, the first part of the side column comes before the main content. */
  asideFirst?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="@container flex-1">
      {/* Past this width lines get too long to scan, so the page centers. */}
      <div className="mx-auto flex w-full max-w-[100rem] flex-col gap-8 px-4 py-6 lg:px-6 lg:py-8">
        <div className="flex max-w-2xl flex-col gap-1.5">
          <h1 className="font-display text-3xl tracking-[-0.04em]">{title}</h1>
          {description ? (
            <p className="text-sm text-muted-foreground">{description}</p>
          ) : null}
        </div>
        <div className="grid gap-8 @4xl:grid-cols-[minmax(0,1fr)_21rem] @4xl:items-start @7xl:grid-cols-[minmax(0,1fr)_26rem]">
          <div className="flex min-w-0 flex-col gap-8">{children}</div>
          <div
            className={cn(
              "contents min-w-0 flex-col gap-8 @4xl:flex",
              asideFirst && "*:first:order-first",
            )}
          >
            {aside}
          </div>
        </div>
      </div>
    </div>
  );
}
