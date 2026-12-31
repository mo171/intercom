import type { Metadata } from "next";
import { cookies } from "next/headers";
import { BackgroundVideo } from "@/components/landing/background-video";
import { Closing, SiteFooter } from "@/components/landing/closing";
import { Hero } from "@/components/landing/hero";
import { PageCurtain } from "@/components/landing/page-curtain";
import { Pricing } from "@/components/landing/pricing";
import { Questions } from "@/components/landing/questions";
import { ScrollReveal } from "@/components/landing/scroll-reveal";
import { Showcase } from "@/components/landing/showcase";
import { SiteHeader } from "@/components/landing/site-header";
import { Stats } from "@/components/landing/stats";
import { Steps } from "@/components/landing/steps";
import { Team } from "@/components/landing/team";
import { PageTransition } from "@/components/page-transition";
import { KINDE_REFRESH_COOKIE } from "@/lib/kinde/cookies";

export const metadata: Metadata = {
  title: "MovinDesk: stop answering the same questions",
};

export default async function HomePage() {
  // Only picks a button. The dashboard checks the session itself.
  const signedIn = (await cookies()).has(KINDE_REFRESH_COOKIE);
  return (
    <PageTransition>
      <div data-smooth-scroll className="overflow-x-clip bg-black">
        <PageCurtain />
        <ScrollReveal />
        <SiteHeader signedIn={signedIn} />
        <main>
          {/* 20px short of the screen, so the edge of the next section shows. */}
          <div
            id="top"
            className="relative flex h-[calc(100dvh-20px)] flex-col items-center overflow-hidden bg-black px-[clamp(14px,3vw,32px)] py-[clamp(16px,2.4vh,28px)] text-white"
          >
            <BackgroundVideo />
            {/* Room for the fixed header. */}
            <div
              aria-hidden
              className="h-12 shrink-0 nav:h-[clamp(44px,5.2vw,48px)]"
            />
            <Hero />
            <Stats />
          </div>
          <div className="isolate rounded-t-[28px] bg-background pt-4 text-foreground md:pt-8">
            <Showcase />
            <Steps />
            <Team />
            <Pricing />
            <Questions />
            <Closing />
          </div>
        </main>
        <div className="bg-background text-foreground">
          <SiteFooter />
        </div>
      </div>
    </PageTransition>
  );
}
