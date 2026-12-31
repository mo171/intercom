"use client";

import { useLinkStatus } from "next/link";
import type { ReactNode } from "react";
import { Spinner } from "@/components/ui/spinner";
import { cn } from "@/lib/utils";

/**
 * Inside a `Link`: turns its icon into a spinner while the page it opens is on its way,
 * so a click always answers at once.
 */
export function LinkPendingIcon({ children }: { children: ReactNode }) {
  const { pending } = useLinkStatus();
  return pending ? <Spinner /> : children;
}

/** The same for a link without an icon. The label keeps its space, so nothing moves. */
export function LinkPendingLabel({ children }: { children: ReactNode }) {
  const { pending } = useLinkStatus();
  return (
    <span className="relative inline-grid place-items-center">
      <span className={cn("transition-opacity", pending && "opacity-0")}>
        {children}
      </span>
      {pending ? <Spinner className="absolute" /> : null}
    </span>
  );
}
