import "server-only";
import type { MessageRecord } from "@movindesk/db";
import type { RagMessage } from "@movindesk/rag";

/** The conversation with its real senders. System events aren't messages. */
export function toRagHistory(history: readonly MessageRecord[]): RagMessage[] {
  return history.flatMap((message): RagMessage[] => {
    switch (message.author) {
      case "visitor":
        return [{ sender: "visitor", text: message.body }];
      case "agent":
        return [{ sender: "agent", text: message.body }];
      case "member":
        return [{ sender: "team", text: message.body }];
      case "system":
        return [];
      default: {
        const unhandled: never = message.author;
        throw new Error(`Unhandled message author: ${String(unhandled)}`);
      }
    }
  });
}

const MAX_JOINED_MESSAGES = 4;

/**
 * People often send a thought in several messages, and only the newest one is answered.
 * So the ones just before it that got no reply are read with it, as one message. A
 * handoff or a take-over in between ends the row: a person has seen those.
 */
export function joinUnanswered(
  history: readonly MessageRecord[],
  message: string,
): { message: string; history: readonly MessageRecord[] } {
  const lastOther = history.findLastIndex((m) => m.author !== "visitor");
  const start = Math.max(
    lastOther + 1,
    history.length - (MAX_JOINED_MESSAGES - 1),
  );
  const unanswered = history.slice(start);
  return {
    message: [...unanswered.map((m) => m.body), message].join("\n"),
    history: history.slice(0, start),
  };
}
