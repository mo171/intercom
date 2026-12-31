import { WIDGET_COLOR_HEX } from "@movindesk/shared";
import { CheckIcon, FileTextIcon, Loader2Icon } from "lucide-react";
import type { ReactNode } from "react";
import { CodeBlock } from "@/components/dashboard/code-block";
import {
  Attachment,
  AttachmentActions,
  AttachmentContent,
  AttachmentDescription,
  AttachmentMedia,
  AttachmentTitle,
} from "@/components/ui/attachment";
import { Badge } from "@/components/ui/badge";
import { EMBED_SCRIPT_URL, embedSnippet } from "@/lib/widget/embed-snippet";
import { AccentPicker } from "./accent-picker";
import { landingAvatar } from "./avatars";
import { sections } from "./content";
import { Section } from "./section";
import { steps } from "./story-content";

const visuals: ReactNode[] = [
  <SourcesVisual key="sources" />,
  <AccentPicker
    key="accent"
    accents={Object.entries(WIDGET_COLOR_HEX).map(([name, hex]) => ({
      name,
      hex,
      avatar: landingAvatar.agent(name),
    }))}
  />,
  <CodeBlock
    key="snippet"
    code={embedSnippet(EMBED_SCRIPT_URL, "your-workspace-id")}
    label="index.html"
    copyable={false}
  />,
];

export function Steps() {
  return (
    <Section id={sections.howItWorks} headline={steps.headline}>
      <ol className="flex flex-col gap-4 md:gap-6">
        {steps.items.map((step, i) => (
          <li key={step.title}>
            <div
              data-reveal
              className="group/step grid items-center gap-8 rounded-3xl bg-muted/60 p-6 transition-[translate,background-color] duration-300 ease-out-expo hover:-translate-y-1 hover:bg-muted sm:p-8 md:grid-cols-2 md:gap-12 lg:p-12 dark:bg-card dark:hover:bg-[color-mix(in_oklch,var(--card),var(--foreground)_4%)]"
            >
              <div className="flex flex-col gap-3">
                <span
                  aria-hidden
                  className="font-display text-4xl leading-none text-muted-foreground transition-colors duration-300 group-hover/step:text-foreground md:text-5xl"
                >
                  {i + 1}
                </span>
                <h3 className="text-xl font-semibold tracking-[-0.02em] md:text-2xl">
                  {step.title}
                </h3>
                <p className="max-w-[44ch] text-[15px]/relaxed text-pretty text-muted-foreground md:text-base/relaxed">
                  {step.body}
                </p>
              </div>
              <div className="min-w-0">{visuals[i]}</div>
            </div>
          </li>
        ))}
      </ol>
    </Section>
  );
}

function SourcesVisual() {
  return (
    <div className="flex flex-col gap-4">
      <ul className="flex flex-col gap-2">
        {steps.sources.map((source) => (
          <li key={source.name}>
            <Attachment state="done" className="w-full">
              <AttachmentMedia>
                <FileTextIcon />
              </AttachmentMedia>
              <AttachmentContent>
                <AttachmentTitle>{source.name}</AttachmentTitle>
                <AttachmentDescription>{source.meta}</AttachmentDescription>
              </AttachmentContent>
              <AttachmentActions className="pr-3 text-muted-foreground">
                {source.ready ? (
                  <CheckIcon aria-hidden className="size-4" />
                ) : (
                  <Loader2Icon
                    aria-hidden
                    className="size-4 animate-spin motion-reduce:animate-none"
                  />
                )}
              </AttachmentActions>
            </Attachment>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs text-muted-foreground">
          Suggested questions
        </span>
        {steps.suggested.map((question) => (
          <Badge key={question} variant="outline">
            {question}
          </Badge>
        ))}
      </div>
    </div>
  );
}
