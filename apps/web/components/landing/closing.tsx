import Link from "next/link";
import { LogoMark } from "@/components/brand/logo-mark";
import { ModeToggle } from "@/components/mode-toggle";
import { LinkPendingLabel } from "@/components/link-pending";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";
import { navLinks, signInLabel } from "./content";
import { Dusk } from "./dusk";
import { closing } from "./story-content";

export function Closing() {
  return (
    <section
      aria-labelledby="closing-title"
      className="px-[clamp(8px,2vw,24px)] pt-8"
    >
      <div
        data-reveal
        className="group/reveal relative isolate mx-auto flex max-w-[1400px] flex-col items-center overflow-hidden rounded-3xl bg-black px-6 pt-[clamp(170px,26vw,360px)] pb-16 text-center text-white md:pb-24"
      >
        {/* The artwork is bright at the top and black below, so the text starts under it. */}
        <Dusk className="-z-10 h-[clamp(240px,40vw,560px)] mask-b-from-60% mask-b-to-100% object-top transition-[scale] duration-[1.6s] ease-out-expo group-data-[motion=waiting]/reveal:scale-108 motion-reduce:transition-none" />
        <h2
          id="closing-title"
          className="font-display text-[clamp(34px,8vw,80px)] leading-[1.06] tracking-[-0.04em]"
        >
          {closing.headline.map((line) => (
            <span key={line} className="block">
              {line}
            </span>
          ))}
        </h2>
        <p className="mt-5 mb-8 max-w-[44ch] text-base/relaxed text-balance text-hero-subhead md:text-lg/relaxed">
          {closing.subhead}
        </p>
        <Button
          variant="glow"
          size="cta"
          nativeButton={false}
          render={<Link href={routes.signUp} />}
        >
          <LinkPendingLabel>{closing.ctaLabel}</LinkPendingLabel>
        </Button>
      </div>
    </section>
  );
}

export function SiteFooter() {
  return (
    <footer className="mx-auto flex w-full max-w-6xl flex-col items-center justify-between gap-6 px-[clamp(16px,4vw,32px)] py-10 md:flex-row">
      <div className="flex items-center gap-2">
        <Link
          href={routes.home}
          className="logo-ripple flex items-center gap-2 rounded-lg font-semibold tracking-[-0.02em] outline-none [--logo-dots:var(--background)] focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <LogoMark className="size-7" />
          MovinDesk
        </Link>
        <ModeToggle />
      </div>
      <nav
        aria-label="Footer"
        className="flex flex-wrap items-center justify-center gap-x-1 gap-y-2"
      >
        {navLinks.slice(1).map((link) => (
          <Button
            key={link.label}
            variant="ghost"
            nativeButton={false}
            render={<Link href={link.href} />}
          >
            {link.label}
          </Button>
        ))}
        <Button
          variant="ghost"
          nativeButton={false}
          render={<Link href={routes.signIn} />}
        >
          {signInLabel}
        </Button>
      </nav>
    </footer>
  );
}
