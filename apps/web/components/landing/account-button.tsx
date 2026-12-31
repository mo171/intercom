import Link from "next/link";
import type { CSSProperties } from "react";
import { LinkPendingLabel } from "@/components/link-pending";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { dashboard, signInLabel, signUpLabel } from "./content";

export function AccountButton({
  signedIn,
  className,
  style,
  onNavigate,
  onLight = false,
}: {
  /** Read on the server, so the right button is there from the first frame. */
  signedIn: boolean;
  className?: string;
  style?: CSSProperties;
  onNavigate?: () => void;
  /** On a white surface, where the white glow button would disappear. */
  onLight?: boolean;
}) {
  if (signedIn) {
    return (
      <Button
        variant="ink"
        size="pill"
        className={className}
        style={style}
        nativeButton={false}
        render={<Link href={dashboard.href} onClick={onNavigate} />}
      >
        <LinkPendingLabel>{dashboard.label}</LinkPendingLabel>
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
        <LinkPendingLabel>{signInLabel}</LinkPendingLabel>
      </Button>
      <Button
        variant="glow"
        size="pill"
        // The white glow only works on the first screen's dark video.
        className={cn(
          className,
          "group-data-past/header:bg-primary group-data-past/header:text-primary-foreground group-data-past/header:shadow-soft group-data-past/header:hover:bg-primary/85",
          onLight &&
            "bg-black text-white shadow-soft hover:bg-black/85 hover:shadow-soft",
        )}
        style={style}
        nativeButton={false}
        render={<Link href={routes.signUp} onClick={onNavigate} />}
      >
        <LinkPendingLabel>{signUpLabel}</LinkPendingLabel>
      </Button>
    </>
  );
}
