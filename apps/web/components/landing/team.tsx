import {
  ArrowLeftRightIcon,
  FileTextIcon,
  SparklesIcon,
  UserRoundCheckIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Item,
  ItemActions,
  ItemContent,
  ItemGroup,
  ItemMedia,
  ItemTitle,
} from "@/components/ui/item";
import { Marker, MarkerContent, MarkerIcon } from "@/components/ui/marker";
import { Progress } from "@/components/ui/progress";
import { WidgetAvatar } from "@/components/widget/widget-avatar";
import { cn } from "@/lib/utils";
import { landingAvatar } from "./avatars";
import { sections } from "./content";
import { Section } from "./section";
import { team } from "./story-content";

export function Team() {
  const { suggestion, members, takeOver, trace } = team;
  return (
    <Section id={sections.team} headline={team.headline} subhead={team.subhead}>
      <div className="grid gap-4 md:grid-cols-5 md:gap-6">
        <Feature
          title={suggestion.title}
          body={suggestion.body}
          className="md:col-span-3"
        >
          <Bubble variant="muted" className="mb-4">
            <BubbleContent className="rounded-tl-sm">
              {suggestion.question}
            </BubbleContent>
          </Bubble>
          <div className="flex flex-col gap-3 rounded-xl bg-background p-3 ring-1 ring-foreground/10 transition-[translate,box-shadow] duration-300 ease-out-expo group-hover/card:-translate-y-0.5 group-hover/card:shadow-soft">
            <p className="px-1 text-[15px]/relaxed">{suggestion.draft}</p>
            <div aria-hidden className="flex items-center justify-between">
              <Badge variant="secondary">
                <SparklesIcon data-icon="inline-start" />
                Suggested reply
              </Badge>
              <Badge className="h-7 rounded-lg px-3">Send</Badge>
            </div>
          </div>
        </Feature>

        <Feature
          title={members.title}
          body={members.body}
          className="[--late:90ms] md:col-span-2"
        >
          <ItemGroup className="gap-1">
            {members.list.map((member) => (
              <Item
                key={member.name}
                role="listitem"
                size="xs"
                className="-mx-2 w-auto px-2 transition-colors hover:bg-muted"
              >
                <ItemMedia>
                  <WidgetAvatar
                    name={member.name}
                    src={landingAvatar.member(member.name)}
                    className="size-8"
                  />
                </ItemMedia>
                <ItemContent>
                  <ItemTitle>{member.name}</ItemTitle>
                </ItemContent>
                <ItemActions>
                  <Badge
                    variant={member.role === "Owner" ? "secondary" : "outline"}
                  >
                    {member.role}
                  </Badge>
                </ItemActions>
              </Item>
            ))}
          </ItemGroup>
        </Feature>

        <Feature
          title={takeOver.title}
          body={takeOver.body}
          className="md:col-span-2"
        >
          <div className="flex flex-col gap-4">
            {takeOver.events.map((event, i) => (
              <Marker key={event} variant="separator">
                <MarkerIcon>
                  {i === 0 ? (
                    <UserRoundCheckIcon />
                  ) : (
                    <ArrowLeftRightIcon className="transition-[rotate] duration-500 ease-out-expo group-hover/card:rotate-180" />
                  )}
                </MarkerIcon>
                <MarkerContent>{event}</MarkerContent>
              </Marker>
            ))}
          </div>
        </Feature>

        <Feature
          title={trace.title}
          body={trace.body}
          className="[--late:90ms] md:col-span-3"
        >
          <ul className="flex flex-col gap-4">
            {trace.matches.map((match) => (
              <li
                key={match.name}
                className={cn(
                  "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2",
                  !match.used && "text-muted-foreground",
                )}
              >
                <span className="flex min-w-0 items-center gap-2 text-sm">
                  <FileTextIcon aria-hidden className="size-4 shrink-0" />
                  <span className="truncate">{match.name}</span>
                </span>
                <span className="text-sm tabular-nums">
                  {Math.round(match.score * 10)}/10,{" "}
                  {match.used ? "quoted" : "read"}
                </span>
                <Progress
                  value={match.score * 100}
                  aria-label={`Match with ${match.name}`}
                  className={cn("col-span-2", !match.used && "opacity-40")}
                />
              </li>
            ))}
          </ul>
        </Feature>
      </div>
    </Section>
  );
}

function Feature({
  title,
  body,
  className,
  children,
}: {
  title: string;
  body: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Card
      data-reveal
      className={cn(
        "h-full justify-between gap-8 rounded-3xl transition-[translate,box-shadow,background-color] duration-300 ease-out-expo [--card-spacing:--spacing(6)] hover:-translate-y-1 hover:shadow-lift hover:ring-foreground/20 lg:[--card-spacing:--spacing(8)] dark:hover:bg-[color-mix(in_oklch,var(--card),var(--foreground)_4%)]",
        className,
      )}
    >
      <CardHeader className="gap-2">
        <CardTitle className="text-lg font-semibold tracking-[-0.02em] md:text-xl">
          <h3>{title}</h3>
        </CardTitle>
        <CardDescription className="max-w-[52ch] text-[15px]/relaxed text-pretty">
          {body}
        </CardDescription>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}
