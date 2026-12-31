"use client";

import { type RefObject, useCallback, useEffect, useRef } from "react";

/** How close to the end counts as reading the latest messages. */
const NEAR_END_PX = 72;
/** While a thread first fills in, it jumps to the end instead of gliding there. */
const SETTLE_MS = 600;

/**
 * Keeps a thread at its end while the reader is there, gliding as messages arrive
 * and grow. Scrolling up stops it, and coming back to the end resumes it.
 */
export function useFollowEnd({
  viewport,
  content,
  scope,
}: {
  viewport: () => HTMLElement | null;
  content: RefObject<HTMLElement | null>;
  /** Another thread: starts at its end. */
  scope: string;
}): { toEnd: () => void } {
  const following = useRef(true);
  const frame = useRef(0);
  const viewportRef = useRef(viewport);
  useEffect(() => {
    viewportRef.current = viewport;
  });

  const jump = useCallback(() => {
    const element = viewportRef.current();
    cancelAnimationFrame(frame.current);
    frame.current = 0;
    if (element) element.scrollTop = element.scrollHeight;
  }, []);

  const glide = useCallback(() => {
    if (frame.current) return;
    frame.current = requestAnimationFrame(function step() {
      frame.current = 0;
      const element = viewportRef.current();
      if (!element || !following.current) return;
      const left =
        element.scrollHeight - element.clientHeight - element.scrollTop;
      if (left < 1) return;
      element.scrollTop += Math.max(1, left * 0.22);
      frame.current = requestAnimationFrame(step);
    });
  }, []);

  useEffect(() => {
    const element = viewportRef.current();
    const inner = content.current;
    if (!element || !inner) return;
    const startedAt = performance.now();
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    let lastTop = element.scrollTop;
    let lastHeight = element.clientHeight;
    following.current = true;
    jump();

    function onScroll() {
      if (!element) return;
      const left =
        element.scrollHeight - element.clientHeight - element.scrollTop;
      // Gliding only ever goes down, so going up is the reader.
      if (left < NEAR_END_PX) following.current = true;
      else if (element.scrollTop < lastTop) following.current = false;
      lastTop = element.scrollTop;
    }
    const observer = new ResizeObserver(() => {
      if (!following.current) return;
      const resized = element.clientHeight !== lastHeight;
      lastHeight = element.clientHeight;
      const left =
        element.scrollHeight - element.clientHeight - element.scrollTop;
      if (
        resized ||
        reduced.matches ||
        left > element.clientHeight ||
        performance.now() - startedAt < SETTLE_MS
      ) {
        jump();
      } else {
        glide();
      }
    });
    observer.observe(inner);
    observer.observe(element);
    element.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      observer.disconnect();
      element.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame.current);
      frame.current = 0;
    };
  }, [scope, content, jump, glide]);

  const toEnd = useCallback(() => {
    following.current = true;
    glide();
  }, [glide]);

  return { toEnd };
}
