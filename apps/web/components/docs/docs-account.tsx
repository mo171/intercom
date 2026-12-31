"use client";

import { useKindeBrowserClient } from "@kinde-oss/kinde-auth-nextjs";
import Link from "next/link";
import { useEffect, useSyncExternalStore } from "react";
import { dashboard, signUpLabel } from "@/components/landing/content";
import { LinkPendingLabel } from "@/components/link-pending";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";

const REMEMBERED_KEY = "movindesk:signed-in";
const subscribe = () => () => {};

/** The docs are static pages, so the button starts from what it was last time. */
export function DocsAccount() {
  const { isAuthenticated, isLoading } = useKindeBrowserClient();
  const remembered = useSyncExternalStore(
    subscribe,
    () => localStorage.getItem(REMEMBERED_KEY),
    () => null,
  );
  useEffect(() => {
    if (!isLoading) {
      localStorage.setItem(REMEMBERED_KEY, isAuthenticated ? "yes" : "no");
    }
  }, [isLoading, isAuthenticated]);

  const signedIn = isLoading ? remembered === "yes" : isAuthenticated;
  const link = signedIn
    ? { href: dashboard.href, label: dashboard.label }
    : { href: routes.signUp, label: signUpLabel };
  return (
    <Button
      size="lg"
      nativeButton={false}
      render={<Link href={link.href} />}
      // Keeps its place on a first visit, so the header doesn't jump.
      className={isLoading && !remembered ? "invisible px-3.5" : "px-3.5"}
    >
      <LinkPendingLabel>{link.label}</LinkPendingLabel>
    </Button>
  );
}
