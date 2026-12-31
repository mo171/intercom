"use client";

import type {
  AgentTurnSummary,
  ConversationDetail,
  MemberCitation,
  Message,
  ReplySource,
  SystemEvent,
  Visitor,
} from "@movindesk/shared";
import {
  ArrowLeftRightIcon,
  BanIcon,
  CircleCheckIcon,
  FileTextIcon,
  UserRoundCheckIcon,
} from "lucide-react";
import {
  Fragment,
  memo,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from "react";
import { ChatMarkdown } from "@/components/chat/chat-markdown";
import { CitationCard, groupBySource } from "@/components/chat/citation-card";
import { Button } from "@/components/ui/button";
import { AgentTurnDetails } from "@/components/inbox/agent-turn-details";
import {
  AgentAvatar,
  MemberAvatar,
  useAgent,
  useCurrentMember,
  VisitorAvatar,
} from "@/components/inbox/participant-avatar";
import { ChunkPreviewDialog } from "@/components/dashboard/chunk-preview-dialog";
import { RelativeTime } from "@/components/inbox/relative-time";
import { TypingDots } from "@/components/inbox/typing-dots";
import { systemEventLabel, visitorLabel } from "@/lib/inbox/format";
import { useFollowEnd } from "@/lib/chat/use-follow-end";
import { messageKey } from "@/lib/inbox/cache";
import { type AgentPartial, visiblePartial } from "@/lib/realtime/agent-stream";
import { useArrivals } from "@/lib/use-arrivals";
import { cn } from "@/lib/utils";

const ENTER = "animate-enter motion-reduce:animate-none";
const FADE = "animate-fade-in motion-reduce:animate-none";

type SystemMessage = Extract<Message, { author: "system" }>;
type SpokenMessage = Exclude<Message, SystemMessage>;

type ThreadItem =
  | { kind: "event"; message: SystemMessage }
  | {
      kind: "group";
      author: SpokenMessage["author"];
      messages: SpokenMessage[];
    };

const NO_CITATIONS: readonly MemberCitation[] = [];
const NO_SOURCES: readonly ReplySource[] = [];

const GROUP_GAP_MS = 5 * 60_000;

function groupMessages(messages: readonly Message[]): ThreadItem[] {
  const items: ThreadItem[] = [];
  for (const message of messages) {
    if (message.author === "system") {
      items.push({ kind: "event", message });
      continue;
    }
    const previous = items.at(-1);
    const previousMessage =
      previous?.kind === "group" ? previous.messages.at(-1) : undefined;
    if (
      previous?.kind === "group" &&
      previous.author === message.author &&
      previousMessage &&
      Date.parse(message.createdAt) - Date.parse(previousMessage.createdAt) <
        GROUP_GAP_MS
    ) {
      previous.messages.push(message);
    } else {
      items.push({
        kind: "group",
        author: message.author,
        messages: [message],
      });
    }
  }
  return items;
}

export function MessageThread({
  conversation,
  visitorTyping = false,
  agentPartial = null,
}: {
  conversation: ConversationDetail;
  visitorTyping?: boolean;
  /** The agent reply streaming in, shown only while the agent has the conversation. */
  agentPartial?: AgentPartial | null;
}) {
  const contentRef = useRef<HTMLDivElement>(null);
  const partial = visiblePartial(
    agentPartial,
    conversation.state,
    conversation.messages,
  );
  const messages: readonly Message[] = partial
    ? [
        ...conversation.messages,
        {
          id: partial.messageId,
          conversationId: conversation.id,
          createdAt: partial.startedAt,
          author: "agent",
          body: partial.text,
          citations: [],
        },
      ]
    : conversation.messages;
  const items = groupMessages(messages);
  const isNew = useArrivals(
    messages.map((message) => messageKey(message.id)),
    conversation.id,
  );
  const lastMessage = messages.at(-1);
  const lastMessageId = lastMessage?.id;
  const ownReplyLast = lastMessage?.author === "member";

  const { toEnd } = useFollowEnd({
    viewport: () =>
      contentRef.current?.closest<HTMLElement>(
        '[data-slot="scroll-area-viewport"]',
      ) ?? null,
    content: contentRef,
    scope: conversation.id,
  });
  useEffect(() => {
    if (ownReplyLast) toEnd();
  }, [ownReplyLast, lastMessageId, toEnd]);

  return (
    <div
      ref={contentRef}
      className="mx-auto flex w-full max-w-3xl flex-col gap-5 px-4 py-6 lg:px-6"
    >
      <div
        role="log"
        aria-live="polite"
        aria-label="Messages"
        className="flex flex-col gap-5"
      >
        {items.map((item) => (
          <Fragment
            key={messageKey(
              item.kind === "event"
                ? item.message.id
                : (item.messages[0]?.id ?? ""),
            )}
          >
            {item.kind === "event" ? (
              <div className={cn(isNew(messageKey(item.message.id)) && ENTER)}>
                <EventItem message={item.message} />
              </div>
            ) : (
              <MessageGroup
                visitor={conversation.visitor}
                item={item}
                streamingId={partial?.messageId ?? null}
                agentSources={conversation.agentSources}
                agentCitations={conversation.agentCitations}
                agentTurns={conversation.agentTurns}
                isNew={isNew}
              />
            )}
          </Fragment>
        ))}
      </div>
      <div aria-live="polite" className="empty:-mt-5">
        {visitorTyping ? (
          <VisitorTyping visitor={conversation.visitor} />
        ) : null}
      </div>
    </div>
  );
}

function VisitorTyping({ visitor }: { visitor: Visitor }) {
  return (
    <div className={cn("flex items-end gap-3", ENTER)}>
      <VisitorAvatar visitorId={visitor.id} />
      <div className="rounded-xl rounded-tl-sm bg-muted px-3.5 py-2 text-muted-foreground">
        <TypingDots />
        <span className="sr-only">{visitorLabel(visitor)} is typing</span>
      </div>
    </div>
  );
}

function eventIcon(event: SystemEvent): ReactNode {
  switch (event.kind) {
    case "greeting":
      return null;
    case "handoff":
      return <ArrowLeftRightIcon className="size-3.5" aria-hidden />;
    case "taken_over":
      return <UserRoundCheckIcon className="size-3.5" aria-hidden />;
    case "handed_back":
      return <ArrowLeftRightIcon className="size-3.5" aria-hidden />;
    case "closed":
      return <CircleCheckIcon className="size-3.5" aria-hidden />;
    default: {
      const unhandled: never = event;
      throw new Error(`Unhandled event: ${JSON.stringify(unhandled)}`);
    }
  }
}

function EventItem({ message }: { message: SystemMessage }) {
  const { event } = message;
  if (event.kind === "greeting") {
    return (
      <div className="flex flex-col items-end gap-1">
        <p className="px-1 text-xs text-muted-foreground">Greeting</p>
        <div className="max-w-[85%] rounded-xl border border-dashed px-3.5 py-2 text-sm text-muted-foreground">
          {event.body}
        </div>
      </div>
    );
  }

  return (
    <div
      role="note"
      className={cn(
        "flex items-center gap-3 text-xs",
        event.kind === "handoff"
          ? "font-medium text-foreground"
          : "text-muted-foreground",
      )}
    >
      <span className="h-px flex-1 bg-border" />
      <span className="flex items-center gap-1.5 text-center text-balance">
        {eventIcon(event)}
        <span>
          {systemEventLabel(event)}
          <span className="font-normal text-muted-foreground">
            {" · "}
            <RelativeTime iso={message.createdAt} />
          </span>
        </span>
      </span>
      <span className="h-px flex-1 bg-border" />
    </div>
  );
}

function MessageGroup({
  visitor,
  item,
  streamingId,
  agentSources,
  agentCitations,
  agentTurns,
  isNew,
}: {
  visitor: Visitor;
  item: Extract<ThreadItem, { kind: "group" }>;
  streamingId: string | null;
  agentSources: ConversationDetail["agentSources"];
  agentCitations: ConversationDetail["agentCitations"];
  agentTurns: ConversationDetail["agentTurns"];
  isNew: (id: string) => boolean;
}) {
  const agent = useAgent();
  const currentMember = useCurrentMember();
  const fromVisitor = item.author === "visitor";
  const first = item.messages[0];
  if (!first) {
    return null;
  }

  let name: string;
  let avatar: ReactNode;
  switch (first.author) {
    case "visitor":
      name = visitorLabel(visitor);
      avatar = <VisitorAvatar visitorId={visitor.id} />;
      break;
    case "agent":
      name = agent.name;
      avatar = <AgentAvatar />;
      break;
    case "member":
      name =
        first.member.id === currentMember.id
          ? `${first.member.name} (you)`
          : first.member.name;
      avatar = <MemberAvatar member={first.member} />;
      break;
    default: {
      const unhandled: never = first;
      throw new Error(`Unhandled author: ${JSON.stringify(unhandled)}`);
    }
  }

  return (
    <div
      className={cn(
        "flex items-start gap-3",
        fromVisitor ? "flex-row" : "flex-row-reverse",
      )}
    >
      <div className="shrink-0 pt-5">{avatar}</div>
      <div
        className={cn(
          "flex max-w-[85%] min-w-0 flex-col gap-1",
          fromVisitor ? "items-start" : "items-end",
        )}
      >
        <p
          className={cn(
            "flex items-baseline gap-1.5 px-1 text-xs",
            !fromVisitor && "flex-row-reverse",
          )}
        >
          <span className="font-medium">{name}</span>
          <span className="text-muted-foreground">
            <RelativeTime iso={first.createdAt} />
          </span>
        </p>
        {item.messages.map((message) => (
          <MessageBubble
            key={messageKey(message.id)}
            message={message}
            streaming={message.id === streamingId}
            sources={agentSources?.[message.id] ?? NO_SOURCES}
            citations={agentCitations?.[message.id] ?? NO_CITATIONS}
            turn={agentTurns?.[message.id] ?? null}
            entering={isNew(messageKey(message.id))}
          />
        ))}
      </div>
    </div>
  );
}

function ReplySources({
  sources,
  citations,
  entering,
}: {
  sources: readonly ReplySource[];
  citations: readonly MemberCitation[];
  /** Sources are logged after the reply arrives, so they fade in on their own. */
  entering: boolean;
}) {
  const [preview, setPreview] = useState<{
    open: boolean;
    source: { id: string; name: string } | null;
  }>({ open: false, source: null });
  if (sources.length === 0 && citations.length === 0) return null;
  const view = (id: string, name: string) =>
    setPreview({ open: true, source: { id, name } });
  return (
    <div
      className={cn(
        "flex flex-wrap items-center justify-end gap-1.5 px-1 text-xs text-muted-foreground",
        entering && FADE,
      )}
    >
      <span>Answered from</span>
      {groupBySource(citations).map((group) => {
        const { sourceId, source: name } = group[0];
        const known = sources.find((source) => source.id === sourceId)?.name;
        return (
          <CitationCard
            key={sourceId ?? name}
            citations={group}
            trigger={
              <button
                type="button"
                className="flex max-w-56 cursor-pointer items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 transition-colors outline-none hover:bg-muted/70 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 data-popup-open:text-foreground"
              >
                <FileTextIcon className="size-3 shrink-0" aria-hidden />
                <span className="truncate">{name}</span>
              </button>
            }
            action={
              sourceId && known ? (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="w-full"
                  onClick={() => view(sourceId, known)}
                >
                  View the whole source
                </Button>
              ) : undefined
            }
          />
        );
      })}
      {citations.length > 0
        ? null
        : sources.map((source) => {
            const { name } = source;
            return name ? (
              <button
                key={source.id}
                type="button"
                title={`View the chunks of ${name}`}
                onClick={() => view(source.id, name)}
                className="flex max-w-56 items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 transition-colors outline-none hover:bg-muted/70 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50"
              >
                <FileTextIcon className="size-3 shrink-0" aria-hidden />
                <span className="truncate">{name}</span>
              </button>
            ) : (
              <span
                key={source.id}
                className="flex items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 italic"
              >
                <FileTextIcon className="size-3 shrink-0" aria-hidden />A
                deleted source
              </span>
            );
          })}
      <ChunkPreviewDialog
        open={preview.open}
        source={preview.source}
        onOpenChange={(open) => setPreview((current) => ({ ...current, open }))}
      />
    </div>
  );
}

/** Memoized: a reply streams in many times a second, and the messages above it stay as they are. */
const MessageBubble = memo(function MessageBubble({
  message,
  streaming,
  sources,
  citations,
  turn,
  entering,
}: {
  message: SpokenMessage;
  streaming: boolean;
  sources: readonly ReplySource[];
  /** The quotes the reply rests on. Members see them even when visitors don't. */
  citations: readonly MemberCitation[];
  /** How the agent handled this visitor message, if it did. */
  turn: AgentTurnSummary | null;
  /** The message arrived while the conversation was open. */
  entering: boolean;
}) {
  const enter = entering && ENTER;
  switch (message.author) {
    case "visitor":
      return (
        <>
          <div
            className={cn(
              "rounded-xl rounded-tl-sm bg-muted px-3.5 py-2 text-sm wrap-anywhere whitespace-pre-wrap",
              enter,
            )}
          >
            {message.body}
          </div>
          {message.declined ? (
            <p className="flex items-center gap-1.5 px-1 text-xs text-muted-foreground">
              <BanIcon className="size-3.5" aria-hidden />
              Declined as off-topic. The agent didn&apos;t search the knowledge
              base.
            </p>
          ) : null}
          {turn ? (
            <div className={cn(entering && FADE)}>
              <AgentTurnDetails turn={turn} />
            </div>
          ) : null}
        </>
      );
    case "agent":
      return (
        <>
          <div
            className={cn(
              "rounded-xl rounded-tr-sm border border-primary/45 bg-primary/8 px-3.5 py-2 text-sm",
              enter,
            )}
          >
            <ChatMarkdown
              body={message.body}
              streaming={streaming}
              citations={citations}
            />
          </div>
          {streaming ? null : (
            <ReplySources
              sources={sources}
              citations={citations}
              entering={entering}
            />
          )}
        </>
      );
    case "member":
      return (
        <div
          className={cn(
            "rounded-xl rounded-tr-sm bg-primary px-3.5 py-2 text-sm text-primary-foreground",
            enter,
          )}
        >
          <ChatMarkdown body={message.body} />
        </div>
      );
    default: {
      const unhandled: never = message;
      throw new Error(`Unhandled message: ${JSON.stringify(unhandled)}`);
    }
  }
});
