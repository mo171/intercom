import Image from "next/image";
import horizon from "./images/horizon.webp";

/**
 * Light above a section, in the dark theme only: the lit dune from the bottom
 * of the background video. Its black is already the page's own background
 * (#0a0a0a). A blend mode would do the same, but makes the browser redraw the
 * whole page as one piece, which flashes while scrolling.
 */
export function Horizon() {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute -top-[5vw] left-1/2 -z-10 hidden h-[25vw] min-h-[190px] w-screen -translate-x-1/2 mask-t-from-55% mask-t-to-100% mask-b-from-70% mask-b-to-100% select-none dark:block"
    >
      <Image
        src={horizon}
        alt=""
        unoptimized
        loading="eager"
        fetchPriority="low"
        className="size-full object-cover object-top"
      />
    </div>
  );
}
