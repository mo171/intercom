import Link from "next/link";
import { LogoMark } from "@/components/brand/logo-mark";
import { navLinks } from "@/components/landing/content";
import { ModeToggle } from "@/components/mode-toggle";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { DocsAccount } from "./docs-account";
import { DocsMobileNav } from "./docs-mobile-nav";
import { DocsSearch } from "./docs-search";
import { siteHref } from "./site-href";
import type { DocIndexGroup } from "./types";

export function DocsHeader({ groups }: { groups: readonly DocIndexGroup[] }) {
  return (
    <header className="sticky top-0 z-40 bg-background/85 backdrop-blur-md">
      <div className="mx-auto flex h-16 w-full max-w-[1440px] items-center gap-2 px-4 md:px-6 lg:px-8">
        <DocsMobileNav groups={groups} />
        <Link
          href={routes.home}
          className="mr-3 flex items-center gap-2 rounded-lg font-semibold tracking-[-0.02em] outline-none [--logo-dots:var(--background)] focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <LogoMark className="size-7" />
          MovinDesk
        </Link>
        <nav aria-label="Main" className="hidden items-center lg:flex">
          {navLinks.slice(1).map((link) => (
            <Button
              key={link.href}
              variant="ghost"
              nativeButton={false}
              render={<Link href={siteHref(link.href)} />}
              aria-current={link.href === routes.docs ? "page" : undefined}
              className={cn(
                link.href !== routes.docs && "text-muted-foreground",
              )}
            >
              {link.label}
            </Button>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-1.5">
          <DocsSearch groups={groups} />
          <ModeToggle />
          <DocsAccount />
        </div>
      </div>
    </header>
  );
}
