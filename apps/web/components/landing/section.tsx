import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Horizon } from "./horizon";
import { Reveal } from "./reveal";

/** One full-width section of the page below the first screen. */
export function Section({
  id,
  headline,
  subhead,
  className,
  horizon = false,
  children,
}: {
  id: string;
  headline: string;
  subhead?: string;
  className?: string;
  /** Opens the section with a band of light in the dark theme. */
  horizon?: boolean;
  children: ReactNode;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className={cn(
        "relative mx-auto flex w-full max-w-6xl scroll-mt-10 flex-col gap-10 px-[clamp(16px,4vw,32px)] py-12 md:scroll-mt-6 md:gap-12 md:py-18 lg:py-20",
        // Room for the light, so no text sits on it.
        horizon &&
          "dark:pt-[clamp(150px,20vw,380px)] md:dark:pt-[clamp(150px,20vw,380px)] lg:dark:pt-[clamp(150px,20vw,380px)]",
        className,
      )}
    >
      {horizon ? <Horizon /> : null}
      <Reveal className="flex max-w-2xl flex-col gap-4">
        <SectionHeadline id={`${id}-title`}>{headline}</SectionHeadline>
        {subhead ? (
          <p className="max-w-[56ch] text-base/relaxed text-pretty text-muted-foreground md:text-lg/relaxed">
            {subhead}
          </p>
        ) : null}
      </Reveal>
      {children}
    </section>
  );
}

export function SectionHeadline({
  id,
  children,
}: {
  id: string;
  children: ReactNode;
}) {
  return (
    <h2
      id={id}
      className="font-display text-[clamp(30px,5.4vw,56px)] leading-[1.06] tracking-[-0.04em] text-balance"
    >
      {children}
    </h2>
  );
}
