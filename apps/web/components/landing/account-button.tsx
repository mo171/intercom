"use client";

import { useKindeBrowserClient } from "@kinde-oss/kinde-auth-nextjs";
import Link from "next/link";
import type { CSSProperties } from "react";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { dashboard, signInLabel, signUpLabel } from "./content";

export function AccountButton({
  className,
  style,
  onNavigate,
  onLight = false,
}: {
  className?: string;
  style?: CSSProperties;
  onNavigate?: () => void;
  /** On a white surface, where the white glow button would disappear. */
  onLight?: boolean;
}) {
  const { isAuthenticated, isLoading } = useKindeBrowserClient();
  if (isLoading) return null;

  if (isAuthenticated) {
    return (
      <Button
        variant="ink"
        size="pill"
        className={className}
        style={style}
        nativeButton={false}
        render={<Link href={dashboard.href} onClick={onNavigate} />}
      >
        {dashboard.label}
      </Button>
    );
  }

  return (
    <>
      <Button
        variant="ink"
        size="pill"
        className={className}
        style={style}
        nativeButton={false}
        render={<Link href={routes.signIn} onClick={onNavigate} />}
      >
        {signInLabel}
      </Button>
      <Button
        variant="glow"
        size="pill"
        // The white glow only works on the first screen's dark video.
        className={cn(
          className,
          "group-data-past/header:bg-primary group-data-past/header:text-primary-foreground group-data-past/header:shadow-soft",
          onLight &&
            "bg-black text-white shadow-soft hover:bg-black/85 hover:shadow-soft",
        )}
        style={style}
        nativeButton={false}
        render={<Link href={routes.signUp} onClick={onNavigate} />}
      >
        {signUpLabel}
      </Button>
    </>
  );
}
