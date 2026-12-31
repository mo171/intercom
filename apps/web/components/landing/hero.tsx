import Link from "next/link";
import { LinkPendingLabel } from "@/components/link-pending";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";
import { hero } from "./content";
import { TrustRow } from "./trust-row";

export function Hero() {
  return (
    <section className="relative flex w-full max-w-[900px] flex-1 flex-col items-center justify-center text-center">
      <div className="first-in">
        <TrustRow />
      </div>

      <h1 className="first-in mb-[clamp(14px,2.2vh,22px)] w-full overflow-hidden font-display text-[clamp(30px,10.2vw,80px)] leading-[1.12] font-normal tracking-[-0.04em] whitespace-nowrap text-white max-nav:leading-[1.05] max-nav:tracking-[-0.03em] max-xs:leading-[1.04] max-xs:tracking-[-0.04em] [@media(max-height:700px)]:mb-3">
        {hero.headline.map((line) => (
          <span key={line} className="block">
            {line}
          </span>
        ))}
      </h1>

      <p className="first-in mb-[clamp(22px,3.4vh,34px)] max-w-[min(500px,92%)] text-[clamp(calc(13.5px+2pt),calc(1.55vw+2pt),calc(16.5px+2pt))] leading-[1.55] text-balance text-hero-subhead/80 [--beat:1] [@media(max-height:700px)]:mb-5">
        {hero.subhead}
      </p>

      <div className="first-in [--beat:1]">
        <Button
          variant="glow"
          size="cta"
          nativeButton={false}
          render={<Link href={routes.signUp} />}
        >
          <LinkPendingLabel>{hero.ctaLabel}</LinkPendingLabel>
        </Button>
      </div>
    </section>
  );
}
