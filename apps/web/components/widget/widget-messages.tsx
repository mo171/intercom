import type { Citation } from "@movindesk/shared";
import { memo, type ReactNode } from "react";
import { ChatMarkdown } from "@/components/chat/chat-markdown";
import { CitationSources } from "@/components/chat/citation-card";
import { useArrivals } from "@/lib/use-arrivals";
import { cn } from "@/lib/utils";
import type { WidgetMessage } from "./types";
import { WidgetAvatar } from "./widget-avatar";

type Sender = { name: string; avatarUrl: string };

/** Someone writing a reply. A member's `sender` is null until one has replied. */
export type WidgetTypingState = { sender: Sender | null };

const NO_CITATIONS: readonly Citation[] = [];

function SenderMessage({
  sender,
  showSender,
  footer,
  children,
}: {
  sender: Sender | null;
  showSender: boolean;
  /** Under the bubble, such as the sources of an answer. */
  footer?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1 pr-8">
      <div className="flex items-end gap-2">
        {showSender && sender ? (
          <WidgetAvatar name={sender.name} src={sender.avatarUrl} />
        ) : (
          <span className="w-7 shrink-0" aria-hidden />
        )}
        <div className="flex min-w-0 flex-col items-start gap-1">
          {showSender && sender ? (
            <p className="px-1 text-xs text-muted-foreground">{sender.name}</p>
          ) : null}
          <div className="max-w-full rounded-2xl rounded-bl-sm bg-muted px-3.5 py-2 text-sm/relaxed break-words text-foreground">
            {children}
          </div>
        </div>
      </div>
      {footer ? <div className="pl-9">{footer}</div> : null}
    </div>
  );
}

function VisitorMessage({ children }: { children: ReactNode }) {
  return (
    <div className="flex justify-end pl-12">
      <div className="rounded-2xl rounded-br-sm bg-(--widget-accent) px-3.5 py-2 text-sm/relaxed wrap-anywhere whitespace-pre-wrap text-(--widget-accent-foreground)">
        {children}
      </div>
    </div>
  );
}

function SystemMessage({ children }: { children: ReactNode }) {
  return (
    <p className="mx-4 px-3 py-1 text-center text-xs/relaxed text-balance text-muted-foreground">
      {children}
    </p>
  );
}

function senderKey(message: WidgetMessage): string | null {
  switch (message.author) {
    case "agent":
      return "agent";
    case "member":
      return `member:${message.member.name}`;
    case "visitor":
    case "system":
      return null;
    default: {
      const unreachable: never = message;
      return unreachable;
    }
  }
}

/** Finished text doesn't change, so a streaming reply below doesn't draw it again. */
const Reply = memo(ChatMarkdown);

function MessageItem({
  message,
  agent,
  showSender,
}: {
  message: WidgetMessage;
  agent: Sender;
  showSender: boolean;
}) {
  switch (message.author) {
    case "agent":
      return (
        <SenderMessage
          sender={agent}
          showSender={showSender}
          footer={
            message.citations && message.citations.length > 0 ? (
              <CitationSources citations={message.citations} />
            ) : null
          }
        >
          <Reply
            body={message.body}
            streaming={message.streaming ?? false}
            citations={message.citations ?? NO_CITATIONS}
          />
        </SenderMessage>
      );
    case "member":
      return (
        <SenderMessage sender={message.member} showSender={showSender}>
          <Reply body={message.body} />
        </SenderMessage>
      );
    case "visitor":
      return <VisitorMessage>{message.body}</VisitorMessage>;
    case "system":
      return <SystemMessage>{message.body}</SystemMessage>;
    default: {
      const unreachable: never = message;
      return unreachable;
    }
  }
}

const TYPING_DELAYS = ["0ms", "160ms", "320ms"];

/** The brand's three dots, exactly one line of text high. */
function TypingDots({ sender }: { sender: Sender | null }) {
  return (
    <span className="flex h-[1lh] items-center gap-1 text-muted-foreground">
      {TYPING_DELAYS.map((delay) => (
        <span
          key={delay}
          aria-hidden
          style={{ animationDelay: delay }}
          className="size-1.5 animate-pulse rounded-full bg-current motion-reduce:animate-none"
        />
      ))}
      <span className="sr-only">
        {sender ? `${sender.name} is typing` : "Someone is typing"}
      </span>
    </span>
  );
}

/**
 * Renders the conversation, after the greeting when one is given. The greeting
 * is shown with the agent's name and avatar even while the agent is off.
 *
 * Rows are keyed by their place: messages are only ever added at the end, and a
 * message on its way, its saved copy, the dots and the reply that replaces them
 * take the same place, so none of them is drawn from scratch.
 */
export function WidgetMessages({
  agentName,
  agentAvatarUrl,
  greeting,
  messages,
  typing = null,
  scope = "",
}: {
  agentName: string;
  agentAvatarUrl: string;
  greeting: string | null;
  messages: readonly WidgetMessage[];
  typing?: WidgetTypingState | null;
  /** Rows that come with a new scope show at once; later ones rise in. */
  scope?: string;
}) {
  const agent: Sender = { name: agentName, avatarUrl: agentAvatarUrl };
  const all: readonly WidgetMessage[] =
    greeting === null
      ? messages
      : [{ id: "greeting", author: "agent", body: greeting }, ...messages];
  const places = Array.from(
    { length: all.length + (typing ? 1 : 0) },
    (_, index) => `place-${index}`,
  );
  const isNew = useArrivals(places, scope);

  return (
    <ol className="flex flex-col gap-3">
      {places.map((place, index) => {
        const message = all[index];
        const previous = all[index - 1];
        const key = message ? senderKey(message) : null;
        return (
          <li key={place} className={cn(isNew(place) && "widget-message-in")}>
            {message ? (
              <MessageItem
                message={message}
                agent={agent}
                showSender={
                  key !== null && (!previous || senderKey(previous) !== key)
                }
              />
            ) : typing ? (
              <SenderMessage
                sender={typing.sender}
                showSender={
                  !previous ||
                  previous.author === "visitor" ||
                  previous.author === "system"
                }
              >
                <TypingDots sender={typing.sender} />
              </SenderMessage>
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}
