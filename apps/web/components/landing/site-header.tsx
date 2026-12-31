"use client";

import Link from "next/link";
import { LogoMark } from "@/components/brand/logo-mark";
import { routes } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { AccountButton } from "./account-button";
import { navLinks } from "./content";
import { MobileMenu } from "./mobile-menu";
import { NavPill } from "./nav-pill";
import { FIRST_SCREEN_ID, useCurrentSection } from "./use-current-section";

/** Links to other pages, like the docs, have no section to follow. */
function sectionId(href: string): string | null {
  if (href === routes.home) return FIRST_SCREEN_ID;
  return href.startsWith("#") ? href.slice(1) : null;
}

const watchedIds = navLinks
  .map((link) => sectionId(link.href))
  .filter((id) => id !== null);

/** On white sections the white pills need an edge of their own. */
const pillEdge =
  "ring-black/10 group-data-past/header:ring-1 dark:group-data-past/header:ring-0";

export function SiteHeader({ signedIn }: { signedIn: boolean }) {
  const { current, past } = useCurrentSection(watchedIds);
  const currentHref = current
    ? navLinks.find((link) => sectionId(link.href) === current)?.href
    : undefined;

  return (
    <header
      data-past={past || undefined}
      className="group/header pointer-events-none fixed inset-x-[clamp(14px,3vw,32px)] top-[clamp(16px,2.4vh,28px)] z-60 mx-auto flex max-w-[760px] items-center justify-between gap-[clamp(18px,2.8vw,28px)] *:pointer-events-auto nav:grid nav:grid-cols-[auto_1fr_auto] lg:max-w-[1000px] lg:grid-cols-[1fr_auto_1fr]"
    >
      <Link
        href="/"
        aria-label="MovinDesk home"
        className={cn(
          "logo-ripple grid size-12 shrink-0 place-items-center rounded-full bg-white text-black shadow-soft transition-[scale] duration-300 ease-out-expo outline-none hover:scale-104 focus-visible:ring-3 focus-visible:ring-white/50 active:scale-97 nav:size-[clamp(40px,4.4vw,46px)] lg:justify-self-end",
          pillEdge,
        )}
      >
        <LogoMark className="size-[72%]" />
      </Link>

      <NavPill currentHref={currentHref} className={pillEdge} />

      <div className="hidden items-center gap-[clamp(18px,2.8vw,28px)] nav:flex lg:justify-self-start">
        <AccountButton signedIn={signedIn} />
      </div>

      <MobileMenu signedIn={signedIn} currentHref={currentHref} />
    </header>
  );
}
