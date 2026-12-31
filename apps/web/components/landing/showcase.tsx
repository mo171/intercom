import type { CSSProperties } from "react";
import { readableTextColor, WIDGET_COLOR_HEX } from "@movindesk/shared";
import { landingAvatar } from "./avatars";
import { sections } from "./content";
import { Dusk } from "./dusk";
import { Section } from "./section";
import { ShowcaseDemo } from "./showcase-demo";
import { demoInbox, demoStore, showcase } from "./story-content";

const accent = WIDGET_COLOR_HEX.indigo;

export function Showcase() {
  return (
    <Section
      id={sections.product}
      headline={showcase.headline}
      subhead={showcase.subhead}
    >
      <div data-reveal className="[--late:80ms]">
        <ShowcaseDemo
          backdrop={<Dusk className="object-top" />}
          // The product takes the owner's widget color, so the demo has one too.
          accentStyle={
            {
              "--primary": accent,
              "--primary-foreground": readableTextColor(accent),
            } as CSSProperties
          }
          avatars={{
            agent: landingAvatar.agent("indigo"),
            visitor: landingAvatar.visitor(demoStore.visitorSeed),
            member: landingAvatar.member(demoStore.member),
            inbox: demoInbox.map((row) => landingAvatar.visitor(row.seed)),
          }}
        />
      </div>
    </Section>
  );
}
