"use client";

import Link from "next/link";
import { type PointerEvent, useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { navLinks } from "./content";

type Spot = { left: number; width: number };

/**
 * The header's links. The three dots travel to the section on screen, and a soft
 * highlight follows the pointer from link to link.
 */
export function NavPill({
  currentHref,
  className,
}: {
  currentHref?: string;
  className?: string;
}) {
  const navRef = useRef<HTMLElement>(null);
  // Empty until measured. Until then the current link draws its own dots.
  const [spots, setSpots] = useState<Record<string, Spot>>({});
  // `slides` is off when the pointer arrives, so the highlight appears under it
  // instead of rushing over from where it was last time.
  const [hover, setHover] = useState<
    Spot & { visible: boolean; slides: boolean }
  >({ left: 0, width: 0, visible: false, slides: false });

  useEffect(() => {
    const nav = navRef.current;
    if (!nav) return;
    const links = [...nav.querySelectorAll<HTMLElement>("[data-href]")];
    const observer = new ResizeObserver(() =>
      setSpots(
        Object.fromEntries(
          links.map((link) => [
            link.dataset.href,
            { left: link.offsetLeft, width: link.offsetWidth },
          ]),
        ),
      ),
    );
    for (const link of links) observer.observe(link);
    return () => observer.disconnect();
  }, []);

  function follow({ currentTarget, pointerType }: PointerEvent<HTMLElement>) {
    if (pointerType !== "mouse") return;
    const { offsetLeft: left, offsetWidth: width } = currentTarget;
    setHover((last) => ({ left, width, visible: true, slides: last.visible }));
  }

  // Between two sections the dots fade where they are.
  const [lastHref, setLastHref] = useState(currentHref);
  if (currentHref && currentHref !== lastHref) setLastHref(currentHref);
  const spot = lastHref ? spots[lastHref] : undefined;

  return (
    <nav
      ref={navRef}
      aria-label="Main"
      onPointerLeave={() => setHover((last) => ({ ...last, visible: false }))}
      className={cn(
        "relative hidden h-[clamp(44px,5.2vw,48px)] w-[390px] items-center justify-between rounded-full bg-white px-2 py-1 shadow-soft nav:flex lg:w-[444px]",
        className,
      )}
    >
      <span
        aria-hidden
        style={{
          width: hover.width,
          transform: `translateX(${hover.left}px)`,
        }}
        className={cn(
          "absolute inset-y-1 left-0 rounded-full bg-black/6 opacity-0 duration-300 ease-out-expo motion-reduce:transition-none",
          hover.visible && "opacity-100",
          hover.slides
            ? "transition-[opacity,transform,width]"
            : "transition-opacity",
        )}
      />
      {navLinks.map((link) => (
        <Button
          key={link.label}
          data-href={link.href}
          variant="nav"
          size="pill"
          className={cn(
            "h-full px-2.5 hover:opacity-100 lg:px-3",
            spot && "aria-[current=page]:after:hidden",
          )}
          nativeButton={false}
          onPointerEnter={follow}
          render={<Link href={link.href} />}
          aria-current={link.href === currentHref ? "page" : undefined}
        >
          {link.label}
        </Button>
      ))}
      {spot ? (
        <span
          aria-hidden
          style={{
            transform: `translateX(${spot.left + spot.width / 2 - 1.5}px)`,
          }}
          className={cn(
            "pointer-events-none absolute bottom-[9px] left-0 size-[3px] rounded-full bg-black shadow-[-5px_0_0_#000,5px_0_0_#000] transition-[transform,opacity] duration-500 ease-out-expo motion-reduce:transition-none",
            !currentHref && "opacity-0",
          )}
        />
      ) : null}
    </nav>
  );
}
