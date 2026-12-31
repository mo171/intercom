"use client";

import { usePathname } from "next/navigation";
import { routes } from "@/lib/routes";

const PREFIX = `${routes.inbox}/`;

/** The conversation in the address bar. It changes without a server trip. */
export function useOpenConversationId(): string | undefined {
  const pathname = usePathname();
  if (!pathname.startsWith(PREFIX)) return undefined;
  return decodeURIComponent(pathname.slice(PREFIX.length)) || undefined;
}

export function isInboxPath(pathname: string): boolean {
  return pathname === routes.inbox || pathname.startsWith(PREFIX);
}

/**
 * Moves within the inbox while it's on screen. Everything it shows is already in
 * the browser or fetched by its own queries, so asking the server for the page
 * again would only add a wait.
 */
export function moveInInbox(href: string, mode: "push" | "replace" = "push") {
  if (mode === "push") {
    window.history.pushState(null, "", href);
  } else {
    window.history.replaceState(null, "", href);
  }
}
