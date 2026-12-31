import type { Citation } from "@movindesk/shared";
import type { ReactNode } from "react";
import { ChatMarkdown } from "@/components/chat/chat-markdown";
import { CitationSources } from "@/components/chat/citation-card";
import type { WidgetMessage } from "./types";
import { WidgetAvatar } from "./widget-avatar";

type Sender = { name: string; avatarUrl: string };

const NO_CITATIONS: readonly Citation[] = [];

function SenderMessage({
  sender,
  showSender,
  footer,
  children,
}: {
  sender: Sender;
  showSender: boolean;
  /** Under the bubble, such as the sources of an answer. */
  footer?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1 pr-8">
      <div className="flex items-end gap-2">
        {showSender ? (
          <WidgetAvatar name={sender.name} src={sender.avatarUrl} />
        ) : (
          <span className="w-7 shrink-0" aria-hidden />
        )}
        <div className="flex min-w-0 flex-col gap-1">
          {showSender ? (
            <p className="px-1 text-xs text-muted-foreground">{sender.name}</p>
          ) : null}
          <div className="rounded-xl rounded-bl-sm bg-muted px-3.5 py-2 text-sm/relaxed break-words text-foreground">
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
      <div className="rounded-xl rounded-br-sm bg-(--widget-accent) px-3.5 py-2 text-sm/relaxed break-words whitespace-pre-wrap text-(--widget-accent-foreground)">
        {children}
      </div>
    </div>
  );
}

function SystemMessage({ children }: { children: ReactNode }) {
  return (
    <p className="mx-4 rounded-lg bg-muted/60 px-3 py-2 text-center text-xs/relaxed text-muted-foreground">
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
          footer={<CitationSources citations={message.citations ?? []} />}
        >
          <ChatMarkdown
            body={message.body}
            streaming={message.streaming ?? false}
            citations={message.citations ?? NO_CITATIONS}
          />
        </SenderMessage>
      );
    case "member":
      return (
        <SenderMessage sender={message.member} showSender={showSender}>
          <ChatMarkdown body={message.body} />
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

/** The brand's three dots in a reply bubble while a member types. */
export function WidgetTyping({ sender }: { sender: Sender | null }) {
  return (
    <div className="flex items-end gap-2 pr-8">
      {sender ? (
        <WidgetAvatar name={sender.name} src={sender.avatarUrl} />
      ) : (
        <span className="w-7 shrink-0" aria-hidden />
      )}
      <div className="flex h-9 items-center gap-1 rounded-xl rounded-bl-sm bg-muted px-3.5 text-muted-foreground">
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
      </div>
    </div>
  );
}

/**
 * Renders the conversation, after the greeting when one is given. The greeting
 * is shown with the agent's name and avatar even while the agent is off.
 */
export function WidgetMessages({
  agentName,
  agentAvatarUrl,
  greeting,
  messages,
}: {
  agentName: string;
  agentAvatarUrl: string;
  greeting: string | null;
  messages: readonly WidgetMessage[];
}) {
  const agent: Sender = { name: agentName, avatarUrl: agentAvatarUrl };
  const all: readonly WidgetMessage[] =
    greeting === null
      ? messages
      : [{ id: "greeting", author: "agent", body: greeting }, ...messages];

  return (
    <ol className="flex flex-col gap-3">
      {all.map((message, index) => {
        const previous = all[index - 1];
        const key = senderKey(message);
        const showSender =
          key !== null && (!previous || senderKey(previous) !== key);

        return (
          <li key={message.id}>
            <MessageItem
              message={message}
              agent={agent}
              showSender={showSender}
            />
          </li>
        );
      })}
    </ol>
  );
}
