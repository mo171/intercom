import Image from "next/image";
import { cn } from "@/lib/utils";
import dusk from "./images/dusk.webp";

/**
 * A still from the background video, so the page keeps one world. Loaded with the
 * page rather than on the way down, where it would appear while someone looks at it.
 */
export function Dusk({ className }: { className?: string }) {
  return (
    <Image
      src={dusk}
      alt=""
      unoptimized
      loading="eager"
      fetchPriority="low"
      className={cn(
        "pointer-events-none absolute inset-0 size-full object-cover select-none",
        className,
      )}
    />
  );
}
