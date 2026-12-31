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
import { generatedAgentAvatarUrl } from "@/lib/widget/agent-avatar";
import { EMBED_SCRIPT_URL, embedSnippet } from "@/lib/widget/embed-snippet";
import { AccentPicker } from "./accent-picker";
import { sections } from "./content";
import { Reveal } from "./reveal";
import { Section } from "./section";
import { demoStore, steps } from "./story-content";

const visuals: ReactNode[] = [
  <SourcesVisual key="sources" />,
  <AccentPicker
    key="accent"
    accents={Object.entries(WIDGET_COLOR_HEX).map(([name, hex]) => ({
      name,
      hex,
      avatar: generatedAgentAvatarUrl(demoStore.agentName, hex),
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
            <Reveal className="grid items-center gap-8 rounded-3xl bg-muted/60 p-6 sm:p-8 md:grid-cols-2 md:gap-12 lg:p-12 dark:bg-card">
              <div className="flex flex-col gap-3">
                <span
                  aria-hidden
                  className="font-display text-4xl leading-none text-muted-foreground md:text-5xl"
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
            </Reveal>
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
            <Attachment
              state={source.ready ? "done" : "processing"}
              className="w-full"
            >
              <AttachmentMedia>
                <FileTextIcon />
              </AttachmentMedia>
              <AttachmentContent>
                <AttachmentTitle className="motion-reduce:shimmer-none">
                  {source.name}
                </AttachmentTitle>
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
