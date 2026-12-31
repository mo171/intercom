"use client";

import { useEffect, useRef } from "react";
import { MediaQueryGate } from "./media-query-gate";

// Shrunk from the 13.9 MB original. The names carry a version because browsers keep
// them for a year (next.config.ts): a new video needs a new name.
const FILES = "/media/dunes";
const TALL = "(max-aspect-ratio: 3/4)";
const AV1 = 'video/mp4; codecs="av01.0.08M.08"';
const H264 = 'video/mp4; codecs="avc1.640028"';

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

  // Started from here instead of `autoPlay`, so it never moves for visitors
  // who prefer reduced motion, not even for a frame. It also rests while it's
  // off screen, so scrolling has the graphics card to itself.
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let onScreen = true;
    const sync = () => {
      if (reducedMotion.matches || !onScreen) {
        video.pause();
      } else {
        video.play().catch(() => {});
      }
    };
    const observer = new IntersectionObserver(([entry]) => {
      onScreen = entry?.isIntersecting ?? true;
      sync();
    });
    observer.observe(video);
    sync();
    reducedMotion.addEventListener("change", sync);
    return () => {
      observer.disconnect();
      reducedMotion.removeEventListener("change", sync);
    };
  }, []);

  const fill = "pointer-events-none absolute inset-0 size-full object-cover";
  return (
    <>
      {/* The video's own first frame, so the video taking over can't be seen. */}
      <picture>
        <source media={TALL} srcSet={`${FILES}-tall-v1.webp`} />
        <img
          src={`${FILES}-wide-v1.webp`}
          alt=""
          fetchPriority="high"
          decoding="sync"
          className={fill}
        />
      </picture>
      {/*
        The filter changes nothing you can see, but it has to stay. A plain video gets a
        screen layer of its own from Windows, and when it scrolls out of view that layer is
        dropped and the whole browser window blinks for a frame. With a filter the browser
        draws the video into the page instead. Checked by recording the screen.
      */}
      <video
        ref={videoRef}
        data-background
        className={`${fill} [filter:brightness(1)]`}
        muted
        loop
        playsInline
        preload="auto"
      >
        <source media={TALL} src={`${FILES}-tall-v1.av1.mp4`} type={AV1} />
        <source media={TALL} src={`${FILES}-tall-v1.h264.mp4`} type={H264} />
        <source src={`${FILES}-wide-v1.av1.mp4`} type={AV1} />
        <source src={`${FILES}-wide-v1.h264.mp4`} type={H264} />
      </video>
    </>
  );
}
