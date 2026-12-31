"use client";

import {
  ArrowLeftRightIcon,
  ArrowUpIcon,
  FileTextIcon,
  MessageCircleQuestionIcon,
  SearchIcon,
  SplitIcon,
} from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { Bubble, BubbleContent } from "@/components/ui/bubble";
import {
  Item,
  ItemContent,
  ItemDescription,
  ItemMedia,
  ItemTitle,
} from "@/components/ui/item";
import { Marker, MarkerContent, MarkerIcon } from "@/components/ui/marker";
import {
  Message,
  MessageAvatar,
  MessageContent,
  MessageHeader,
} from "@/components/ui/message";
import {
  Tabs,
  TabsContent,
  TabsIndicator,
  TabsList,
  TabsTrigger,
} from "@/components/ui/tabs";
import { Trace, TraceIcon, TraceLine, TraceTitle } from "@/components/ui/trace";
import { WidgetAvatar } from "@/components/widget/widget-avatar";
import { cn } from "@/lib/utils";
import {
  type DemoMessage,
  demoInbox,
  demoStore,
  type Scenario,
  showcase,
} from "./story-content";

type Avatars = {
  agent: string;
  visitor: string;
  member: string;
  inbox: string[];
};

export function ShowcaseDemo({
  backdrop,
  accentStyle,
  avatars,
}: {
  backdrop: ReactNode;
  accentStyle: CSSProperties;
  avatars: Avatars;
}) {
  return (
    <Tabs defaultValue={showcase.scenarios[0]?.id} className="gap-6 md:gap-8">
      <TabsList
        variant="line"
        aria-label="What the agent does"
        className="relative grid w-full grid-cols-3 gap-2 p-0 group-data-horizontal/tabs:h-auto md:gap-6"
      >
        {showcase.scenarios.map((scenario) => (
          <TabsTrigger
            key={scenario.id}
            value={scenario.id}
            className="h-full flex-col items-start justify-start gap-1 rounded-lg px-0 pt-3 pb-1 text-left whitespace-normal before:absolute before:inset-x-0 before:top-0 before:h-0.5 before:bg-border before:transition-colors after:hidden hover:before:bg-foreground/35"
          >
            <span className="text-[15px] md:text-lg">{scenario.title}</span>
            <span className="hidden text-sm font-normal text-pretty text-muted-foreground md:block">
              {scenario.description}
            </span>
          </TabsTrigger>
        ))}
        <TabsIndicator className="top-0 bottom-auto" />
      </TabsList>

      <div className="relative isolate overflow-hidden rounded-3xl bg-black ring-1 ring-foreground/10">
        <div className="absolute inset-0 -z-10">{backdrop}</div>
        {showcase.scenarios.map((scenario) => (
          <TabsContent
            key={scenario.id}
            value={scenario.id}
            style={accentStyle}
            className="grid gap-4 p-4 sm:p-6 md:grid-cols-[minmax(0,1fr)_300px] md:items-end lg:grid-cols-[minmax(0,1fr)_340px] lg:gap-6 lg:p-10"
          >
            <InboxWindow scenario={scenario} avatars={avatars} />
            <WidgetWindow scenario={scenario} avatars={avatars} />
          </TabsContent>
        ))}
      </div>
    </Tabs>
  );
}

/** The windows stay put when you switch scenario, only what's in them changes. */
const swapClass = "animate-swap motion-reduce:animate-none";

const windowClass =
  "overflow-hidden rounded-2xl bg-background text-foreground shadow-window ring-1 ring-foreground/10";

function InboxWindow({
  scenario,
  avatars,
}: {
  scenario: Scenario;
  avatars: Avatars;
}) {
  const firstQuestion = scenario.messages.find((m) => m.author === "visitor");
  return (
    <div
      role="group"
      aria-label="Your inbox"
      className={cn(
        windowClass,
        "order-last grid md:order-first md:h-[700px] lg:h-[650px] lg:grid-cols-[210px_minmax(0,1fr)]",
      )}
    >
      <div
        aria-hidden
        className="hidden flex-col gap-1 border-r bg-muted/40 p-2 lg:flex"
      >
        <p className="px-2 pt-2 pb-2 text-sm font-semibold">Inbox</p>
        <InboxRow
          avatar={avatars.visitor}
          name={demoStore.visitorName}
          preview={firstQuestion?.body ?? ""}
          age="now"
          state={scenario.state}
          selected
        />
        {demoInbox.map((row, i) => (
          <InboxRow key={row.seed} {...row} avatar={avatars.inbox[i] ?? ""} />
        ))}
      </div>

      <div className="flex min-w-0 flex-col">
        <div className="flex items-center justify-between gap-3 border-b px-4 py-3">
          <p className="truncate text-sm font-semibold">
            {demoStore.visitorName}
          </p>
          <StateBadge state={scenario.state} />
        </div>

        <div
          className={cn(
            "hidden min-h-0 flex-1 flex-col gap-4 overflow-hidden p-4 md:flex",
            swapClass,
          )}
        >
          {scenario.messages.map((message, i) => (
            <InboxMessage key={i} message={message} avatars={avatars} />
          ))}
        </div>

        <div className="flex flex-col gap-2.5 bg-muted/40 p-4 md:border-t">
          <p className="text-xs font-medium">How the agent handled this</p>
          <Trace className={cn("gap-1.5", swapClass)}>
            <HandlingLine icon={<MessageCircleQuestionIcon />}>
              {scenario.handling.classification}
            </HandlingLine>
            <HandlingLine icon={<SearchIcon />}>
              {scenario.handling.search}
            </HandlingLine>
            <HandlingLine icon={<SplitIcon />}>
              {scenario.handling.outcome}
            </HandlingLine>
          </Trace>
        </div>
      </div>
    </div>
  );
}

function HandlingLine({
  icon,
  children,
}: {
  icon: ReactNode;
  children: ReactNode;
}) {
  return (
    <TraceLine className="text-[13px]">
      <TraceIcon>{icon}</TraceIcon>
      <TraceTitle>{children}</TraceTitle>
    </TraceLine>
  );
}

function StateBadge({ state }: { state: string }) {
  const variant =
    state === "Waiting"
      ? "default"
      : state === "Agent"
        ? "secondary"
        : "outline";
  return <Badge variant={variant}>{state}</Badge>;
}

function InboxRow({
  avatar,
  name,
  preview,
  age,
  state,
  selected = false,
}: {
  avatar: string;
  name: string;
  preview: string;
  age: string;
  state: string;
  selected?: boolean;
}) {
  return (
    <Item
      size="xs"
      className={cn(
        "flex-nowrap items-start",
        selected && "bg-background shadow-xs ring-1 ring-foreground/10",
      )}
    >
      <ItemMedia>
        <WidgetAvatar name={name} src={avatar} className="size-6" />
      </ItemMedia>
      <ItemContent className="min-w-0">
        <div className="flex items-baseline justify-between gap-2">
          <ItemTitle className="block truncate text-xs">
            {name.replace("Visitor from ", "")}
          </ItemTitle>
          <span className="text-[11px] text-muted-foreground tabular-nums">
            {age}
          </span>
        </div>
        <ItemDescription className="line-clamp-1">{preview}</ItemDescription>
        <div className="pt-1.5">
          <StateBadge state={state} />
        </div>
      </ItemContent>
    </Item>
  );
}

type MessageProps = {
  message: DemoMessage;
  avatars: Avatars;
  className?: string;
  style?: CSSProperties;
};

function InboxMessage({ message, avatars, className, style }: MessageProps) {
  switch (message.author) {
    case "system":
      return (
        <Marker
          variant="separator"
          className={cn("text-xs text-foreground", className)}
          style={style}
        >
          <MarkerIcon className="size-3.5">
            <ArrowLeftRightIcon className="size-3.5" />
          </MarkerIcon>
          <MarkerContent>{message.team}</MarkerContent>
        </Marker>
      );
    case "visitor":
      return (
        <Message className={className} style={style}>
          <MessageAvatar className="min-w-7 self-start">
            <WidgetAvatar name="Visitor" src={avatars.visitor} />
          </MessageAvatar>
          <Bubble variant="muted">
            <BubbleContent className="rounded-tl-sm text-[13px]">
              {message.body}
            </BubbleContent>
          </Bubble>
        </Message>
      );
    case "agent":
    case "member": {
      const fromAgent = message.author === "agent";
      return (
        <Message align="end" className={className} style={style}>
          <MessageAvatar className="min-w-7 self-start">
            <WidgetAvatar
              name={fromAgent ? demoStore.agentName : demoStore.member}
              src={fromAgent ? avatars.agent : avatars.member}
            />
          </MessageAvatar>
          <MessageContent className="gap-1.5">
            <Bubble variant={fromAgent ? "tinted" : "default"} align="end">
              <BubbleContent className="rounded-tr-sm text-[13px]">
                {message.body}
              </BubbleContent>
            </Bubble>
            {message.author === "agent" && message.source ? (
              <span
                data-slot="reply-source"
                className="flex items-center gap-1.5 text-xs text-muted-foreground"
              >
                Answered from
                <Badge variant="secondary" className="font-normal">
                  <FileTextIcon data-icon="inline-start" />
                  {message.source}
                </Badge>
              </span>
            ) : null}
          </MessageContent>
        </Message>
      );
    }
    default: {
      const unreachable: never = message;
      return unreachable;
    }
  }
}

function WidgetWindow({
  scenario,
  avatars,
}: {
  scenario: Scenario;
  avatars: Avatars;
}) {
  return (
    <div
      role="group"
      aria-label="The widget on your website"
      className={cn(
        windowClass,
        "flex min-h-[500px] flex-col md:h-[660px] lg:h-[610px]",
      )}
    >
      <div className="flex items-center gap-3 bg-primary px-4 py-3.5 text-primary-foreground">
        <WidgetAvatar
          name={demoStore.agentName}
          src={avatars.agent}
          className="size-10 ring-2 ring-primary-foreground/25"
        />
        <div className="flex min-w-0 flex-col gap-0.5">
          <p className="truncate font-display text-lg leading-tight tracking-[-0.03em]">
            {demoStore.agentName}
          </p>
          <p className="truncate text-xs opacity-85">{demoStore.status}</p>
        </div>
      </div>

      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden p-4">
        <WidgetReply name={demoStore.agentName} avatar={avatars.agent}>
          {demoStore.greeting}
        </WidgetReply>
        <div className={cn("flex flex-col gap-3", swapClass)}>
          {scenario.messages.map((message, i) => (
            <WidgetMessage key={i} message={message} avatars={avatars} />
          ))}
        </div>
      </div>

      <div className="px-3 pb-3" aria-hidden>
        <div className="flex h-11 items-center justify-between rounded-xl pr-1.5 pl-3.5 text-sm text-muted-foreground ring-1 ring-foreground/10">
          Write a message
          <span className="grid size-8 place-items-center rounded-lg bg-primary text-primary-foreground">
            <ArrowUpIcon className="size-4" />
          </span>
        </div>
      </div>
    </div>
  );
}

function WidgetReply({
  name,
  avatar,
  children,
  className,
  style,
}: {
  name: string;
  avatar: string;
  children: ReactNode;
  className?: string;
  style?: CSSProperties;
}) {
  return (
    <Message className={className} style={style}>
      <MessageAvatar className="min-w-7">
        <WidgetAvatar name={name} src={avatar} />
      </MessageAvatar>
      <MessageContent className="gap-1">
        <MessageHeader className="px-1 font-normal">{name}</MessageHeader>
        <Bubble variant="muted" className="max-w-[92%]">
          <BubbleContent className="rounded-bl-sm text-[13px]">
            {children}
          </BubbleContent>
        </Bubble>
      </MessageContent>
    </Message>
  );
}

function WidgetMessage({ message, avatars, className, style }: MessageProps) {
  switch (message.author) {
    case "visitor":
      return (
        <Message align="end" className={className} style={style}>
          <Bubble align="end">
            <BubbleContent className="rounded-br-sm text-[13px]">
              {message.body}
            </BubbleContent>
          </Bubble>
        </Message>
      );
    case "agent":
      return (
        <WidgetReply
          name={demoStore.agentName}
          avatar={avatars.agent}
          className={className}
          style={style}
        >
          {message.body}
        </WidgetReply>
      );
    case "member":
      return (
        <WidgetReply
          name={demoStore.member}
          avatar={avatars.member}
          className={className}
          style={style}
        >
          {message.body}
        </WidgetReply>
      );
    case "system":
      return (
        <Marker
          className={cn(
            "justify-center rounded-lg bg-muted/60 px-3 py-2 text-center text-xs/relaxed",
            className,
          )}
          style={style}
        >
          <MarkerContent>{message.visitor}</MarkerContent>
        </Marker>
      );
    default: {
      const unreachable: never = message;
      return unreachable;
    }
  }
}
