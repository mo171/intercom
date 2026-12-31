import type { CSSProperties } from "react";
import { readableTextColor, WIDGET_COLOR_HEX } from "@movindesk/shared";
import { resolveAvatarUrl } from "@/lib/avatar";
import { visitorAvatarUrl } from "@/lib/inbox/visitor-avatar";
import { generatedAgentAvatarUrl } from "@/lib/widget/agent-avatar";
import { sections } from "./content";
import { Dusk } from "./dusk";
import { Reveal } from "./reveal";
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
      <Reveal delay={80}>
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
            agent: generatedAgentAvatarUrl(demoStore.agentName, accent),
            visitor: visitorAvatarUrl(demoStore.visitorSeed),
            member: resolveAvatarUrl({
              name: demoStore.member,
              avatarUrl: null,
            }),
            inbox: demoInbox.map((row) => visitorAvatarUrl(row.seed)),
          }}
        />
      </Reveal>
    </Section>
  );
}
