"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { backgroundVideoUrl } from "./content";
import { MediaQueryGate } from "./media-query-gate";

export function BackgroundVideo({
  media,
}: {
  /** Only render (and download) the video while this media query matches. */
  media?: string;
} = {}) {
  return (
    <div
      aria-hidden="true"
      className="absolute inset-0 overflow-hidden bg-black"
    >
      {media ? (
        <MediaQueryGate query={media}>
          <LoopingVideo />
        </MediaQueryGate>
      ) : (
        <LoopingVideo />
      )}
    </div>
  );
}

function LoopingVideo() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [ready, setReady] = useState(false);

  // Started from here instead of `autoPlay`, so it never moves for visitors
  // who prefer reduced motion, not even for a frame.
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => {
      if (reducedMotion.matches) {
        video.pause();
      } else {
        video.play().catch(() => {});
      }
    };
    sync();
    // A cached video can have its first frame before React attaches onLoadedData.
    if (reducedMotion.matches || video.readyState >= 2) setReady(true);
    reducedMotion.addEventListener("change", sync);
    return () => reducedMotion.removeEventListener("change", sync);
  }, []);

  return (
    <video
      ref={videoRef}
      onLoadedData={() => setReady(true)}
      className={cn(
        "pointer-events-none absolute inset-0 size-full object-cover transition-opacity duration-1000 ease-out motion-reduce:transition-none",
        !ready && "opacity-0",
      )}
      muted
      loop
      playsInline
      preload="metadata"
    >
      <source src={backgroundVideoUrl} type="video/mp4" />
    </video>
  );
}
