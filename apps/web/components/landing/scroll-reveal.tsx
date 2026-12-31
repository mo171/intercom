"use client";

import { useEffect } from "react";

/**
 * Eases every `data-reveal` block up once, the first time it scrolls into view. The motion
 * is in globals.css. The server's HTML is visible, and only what starts below the screen is
 * hidden first, so nothing on screen flickers and the page works without JavaScript.
 *
 * Don't skip it for fast scrolling: an ordinary mouse wheel moves in bursts far quicker than
 * a steady scroll, so any speed limit turns the animation off for most people.
 */
export function ScrollReveal() {
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const { target, isIntersecting } of entries) {
          if (isIntersecting) show(target as HTMLElement);
        }
      },
      { rootMargin: "0px 0px -4% 0px" },
    );

    function show(block: HTMLElement) {
      observer.unobserve(block);
      block.dataset.motion = "shown";
    }

    const blocks = [
      ...document.querySelectorAll<HTMLElement>("[data-reveal]"),
    ].filter((block) => block.getBoundingClientRect().top >= innerHeight);
    for (const block of blocks) {
      block.dataset.motion = "waiting";
      observer.observe(block);
    }

    // The keyboard can reach a block before the scroll does.
    function onFocus({ target }: FocusEvent) {
      const block = (target as Element).closest<HTMLElement>(
        '[data-motion="waiting"]',
      );
      if (block) show(block);
    }
    function showAll() {
      for (const block of blocks) delete block.dataset.motion;
    }

    document.addEventListener("focusin", onFocus);
    window.addEventListener("beforeprint", showAll);
    return () => {
      document.removeEventListener("focusin", onFocus);
      window.removeEventListener("beforeprint", showAll);
      observer.disconnect();
      showAll();
    };
  }, []);

  return null;
}
