"use client";

import { type CSSProperties, useState } from "react";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { WidgetAvatar } from "@/components/widget/widget-avatar";
import { demoStore } from "./story-content";

type Accent = { name: string; hex: string; avatar: string };

/** The widget's real accent colors, recoloring a small widget as you pick. */
export function AccentPicker({ accents }: { accents: Accent[] }) {
  const [selected, setSelected] = useState(accents[0]?.name);
  const accent = accents.find((a) => a.name === selected) ?? accents[0];
  if (!accent) return null;

  return (
    <div
      className="flex flex-col gap-5"
      style={
        {
          "--primary": accent.hex,
          "--primary-foreground": "#fff",
        } as CSSProperties
      }
    >
      <div className="overflow-hidden rounded-2xl bg-background shadow-soft ring-1 ring-foreground/10">
        <div className="flex items-center gap-3 bg-primary px-4 py-3 text-primary-foreground transition-colors duration-300">
          <WidgetAvatar
            name={demoStore.agentName}
            src={accent.avatar}
            className="size-9 ring-2 ring-primary-foreground/25"
          />
          <p className="truncate font-display text-lg tracking-[-0.03em]">
            {demoStore.agentName}
          </p>
        </div>
        <div className="flex flex-col gap-2.5 p-4">
          <Bubble variant="muted">
            <BubbleContent className="rounded-bl-sm">
              {demoStore.greeting}
            </BubbleContent>
          </Bubble>
          <Bubble align="end">
            <BubbleContent className="rounded-br-sm transition-colors duration-300">
              How do returns work?
            </BubbleContent>
          </Bubble>
        </div>
      </div>

      <ToggleGroup
        aria-label="Accent color"
        value={[accent.name]}
        onValueChange={([next]) => {
          if (next) setSelected(next);
        }}
        spacing={1}
        className="flex-wrap"
      >
        {accents.map(({ name, hex }) => (
          <ToggleGroupItem
            key={name}
            value={name}
            aria-label={name}
            className="group/swatch size-9 min-w-9 rounded-full p-0 transition-shadow duration-200 hover:bg-transparent aria-pressed:bg-transparent aria-pressed:ring-2 aria-pressed:ring-foreground"
          >
            <span
              className="size-6 rounded-full transition-[scale] duration-200 ease-out-expo group-hover/swatch:scale-115 group-active/swatch:scale-95"
              style={{ backgroundColor: hex }}
            />
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </div>
  );
}
