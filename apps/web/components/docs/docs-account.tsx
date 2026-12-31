"use client";

import { useKindeBrowserClient } from "@kinde-oss/kinde-auth-nextjs";
import Link from "next/link";
import { dashboard, signUpLabel } from "@/components/landing/content";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";

export function DocsAccount() {
  const { isAuthenticated, isLoading } = useKindeBrowserClient();
  const link = isAuthenticated
    ? { href: dashboard.href, label: dashboard.label }
    : { href: routes.signUp, label: signUpLabel };
  return (
    <Button
      size="lg"
      nativeButton={false}
      render={<Link href={link.href} />}
      // Keeps its place while the session loads, so the header doesn't jump.
      className={isLoading ? "invisible px-3.5" : "px-3.5"}
    >
      {link.label}
    </Button>
  );
}
