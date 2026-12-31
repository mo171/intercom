"use client";

import { useState } from "react";
import { AvatarFallback } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";

/**
 * A picture inside `Avatar`, in the page from the first frame. `AvatarImage` only adds
 * it after loading it in the browser, so the initials blinked every time one appeared.
 */
export function AvatarPicture({
  src,
  alt = "",
  initials,
  className,
}: {
  src: string;
  alt?: string;
  initials: string;
  className?: string;
}) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  if (!src || failedSrc === src) {
    return <AvatarFallback className={className}>{initials}</AvatarFallback>;
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- generated SVGs and small remote avatars
    <img
      // It may have failed before React was listening.
      ref={(image) => {
        if (image?.complete && image.naturalWidth === 0) setFailedSrc(src);
      }}
      src={src}
      alt={alt}
      data-slot="avatar-image"
      decoding="sync"
      onError={() => setFailedSrc(src)}
      className={cn(
        "aspect-square size-full rounded-full bg-muted object-cover",
        className,
      )}
    />
  );
}
