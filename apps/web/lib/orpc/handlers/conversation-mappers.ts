import "server-only";
import type {
  ConversationDetailRecord,
  MessageMemberRecord,
  MessageRecord,
} from "@movindesk/db";
import {
  storedCitationsSchema,
  systemEventSchema,
  toConversationSummary,
  type Citation,
  type ConversationDetail,
  type MemberCitation,
  type Message,
  type MessageMember,
} from "@movindesk/shared";
import { resolveAvatarUrl } from "@/lib/avatar";

export {
  toConversation,
  toConversationSummary,
  toVisitor,
} from "@movindesk/shared";

/** Every quote behind an agent reply. For members only. */
export function memberCitations(stored: unknown): MemberCitation[] {
  const parsed = storedCitationsSchema.safeParse(stored);
  return parsed.success ? parsed.data.items : [];
}

/**
 * What the visitor may see: nothing, unless the workspace showed citations when
 * the reply was written. Picks the fields, so ids never reach the widget.
 */
function visitorCitations(stored: unknown): Citation[] {
  const parsed = storedCitationsSchema.safeParse(stored);
  if (!parsed.success || !parsed.data.shown) return [];
  return parsed.data.items.map(({ number, source, section, page, quote }) => ({
    number,
    source,
    section,
    page,
    quote,
  }));
}

const FORMER_MEMBER_NAME = "Team member";

function toMessageMember(member: MessageMemberRecord | null): MessageMember {
  if (!member) {
    const name = FORMER_MEMBER_NAME;
    return {
      id: "",
      name,
      avatarUrl: resolveAvatarUrl({ name, avatarUrl: null }),
    };
  }
  return {
    id: member.id,
    name: member.name,
    avatarUrl: resolveAvatarUrl(member),
  };
}

/** Maps a thread's messages, generating each member's avatar once. */
export function toMessages(records: readonly MessageRecord[]): Message[] {
  const members = new Map<string, MessageMember>();
  const memberFor = (member: MessageMemberRecord | null): MessageMember => {
    const key = member?.id ?? "";
    const cached = members.get(key);
    if (cached) return cached;
    const mapped = toMessageMember(member);
    members.set(key, mapped);
    return mapped;
  };

  return records.map((record): Message => {
    const base = {
      id: record.id,
      conversationId: record.conversationId,
      createdAt: record.createdAt,
    };
    switch (record.author) {
      case "visitor":
        return {
          ...base,
          author: "visitor",
          body: record.body,
          classification: record.classification,
          declined: record.declined,
        };
      case "agent":
        return {
          ...base,
          author: "agent",
          body: record.body,
          citations: visitorCitations(record.citations),
        };
      case "member":
        return {
          ...base,
          author: "member",
          body: record.body,
          member: memberFor(record.member),
        };
      case "system":
        return {
          ...base,
          author: "system",
          event: systemEventSchema.parse(record.event),
        };
      default: {
        const unhandled: never = record.author;
        throw new Error(`Unhandled message author: ${String(unhandled)}`);
      }
    }
  });
}

export function toConversationDetail(
  record: ConversationDetailRecord,
): ConversationDetail {
  return {
    ...toConversationSummary(record),
    messages: toMessages(record.messages),
  };
}
