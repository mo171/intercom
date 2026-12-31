"use client";

import { useEffect, useState } from "react";

const FRAME_MS = 32;
/** How long it takes to catch up with most of the text that's waiting. */
const CATCH_UP_MS = 320;

/** Ends on a word, so half words and half citation marks never show. */
function upToWord(text: string, length: number): string {
  if (length >= text.length) return text;
  const space = text.slice(length).search(/\s/);
  return space === -1 ? text.slice(0, length) : text.slice(0, length + space);
}

/**
 * Evens out text that arrives in bursts. Only a message that was streaming when
 * it appeared flows in; saved ones show whole.
 */
export function useSmoothText(text: string, streaming: boolean): string {
  const [flows] = useState(
    () =>
      streaming &&
      !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [length, setLength] = useState(0);
  const behind = flows && length < text.length;

  useEffect(() => {
    if (!behind) return;
    let last = performance.now();
    let frame = requestAnimationFrame(function tick(now) {
      const elapsed = now - last;
      if (elapsed >= FRAME_MS) {
        last = now;
        setLength((shown) => {
          const step = ((text.length - shown) * elapsed) / CATCH_UP_MS;
          return Math.min(text.length, shown + Math.max(2, Math.round(step)));
        });
      }
      frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [behind, text]);

  return flows ? upToWord(text, length) : text;
}
