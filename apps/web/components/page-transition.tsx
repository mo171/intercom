import { type ReactNode, ViewTransition } from "react";

/**
 * Fades a page out and the next one in when moving between public pages. The
 * timing is in globals.css. Browsers without view transitions just switch.
 */
export function PageTransition({ children }: { children: ReactNode }) {
  return (
    <ViewTransition enter="page" exit="page" default="none">
      {children}
    </ViewTransition>
  );
}
