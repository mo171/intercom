import Image from "next/image";
import { cn } from "@/lib/utils";
import dusk from "./images/dusk.webp";

/** A still from the background video, so the page keeps one world. */
export function Dusk({ className }: { className?: string }) {
  return (
    <Image
      src={dusk}
      alt=""
      placeholder="blur"
      sizes="(min-width: 1152px) 1100px, 100vw"
      className={cn(
        "pointer-events-none absolute inset-0 size-full object-cover select-none",
        className,
      )}
    />
  );
}
