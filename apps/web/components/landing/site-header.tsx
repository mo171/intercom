"use client";

import Link from "next/link";
import { LogoMark } from "@/components/brand/logo-mark";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { AccountButton } from "./account-button";
import { navLinks } from "./content";
import { MobileMenu } from "./mobile-menu";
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

export function SiteHeader() {
  const { current, past } = useCurrentSection(watchedIds);
  const currentHref = current
    ? navLinks.find((link) => sectionId(link.href) === current)?.href
    : undefined;

  return (
    <header
      data-past={past || undefined}
      className="group/header pointer-events-none fixed inset-x-[clamp(14px,3vw,32px)] top-[clamp(16px,2.4vh,28px)] z-60 mx-auto flex max-w-[760px] shrink-0 animate-slide-down items-center justify-between gap-[clamp(18px,2.8vw,28px)] *:pointer-events-auto motion-reduce:animate-none nav:justify-center"
    >
      <Link
        href="/"
        aria-label="MovinDesk home"
        className={cn(
          "grid size-12 shrink-0 place-items-center rounded-full bg-white text-black shadow-soft transition-transform duration-300 ease-out-expo outline-none hover:scale-104 focus-visible:ring-3 focus-visible:ring-white/50 nav:size-[clamp(40px,4.4vw,46px)]",
          pillEdge,
        )}
      >
        <LogoMark className="size-[72%]" />
      </Link>

      <nav
        aria-label="Main"
        className={cn(
          "hidden h-[clamp(44px,5.2vw,48px)] max-w-[470px] flex-1 items-center justify-between rounded-full bg-white px-2 py-1 shadow-soft nav:flex",
          pillEdge,
        )}
      >
        {navLinks.map((link) => (
          <Button
            key={link.label}
            variant="nav"
            size="pill"
            className="h-full px-2.5 lg:px-3"
            nativeButton={false}
            render={<Link href={link.href} />}
            aria-current={link.href === currentHref ? "page" : undefined}
          >
            {link.label}
          </Button>
        ))}
      </nav>

      <AccountButton className="hidden nav:inline-flex" />

      <MobileMenu currentHref={currentHref} />
    </header>
  );
}
