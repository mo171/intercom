import {
  type Conversation,
  type ConversationDetail,
  type ConversationSummary,
  type MemberAction,
  type Message,
  type MessageMember,
  nextState,
} from "@movindesk/shared";
import { type QueryClient, queryOptions } from "@tanstack/react-query";
import { client, orpc } from "@/lib/orpc/client";
import { isOlder, laterIso, mergeMessages } from "@/lib/realtime/messages";

/**
 * The only place that knows the inbox query keys and writes inbox data into
 * the TanStack Query cache. Mutations, refetches and real-time events
 * all go through here, so the list and the open conversation never disagree.
 *
 * Responses and events can arrive out of order: a conversation only replaces
 * the cached one when its `updatedAt` isn't older, and message lists are
 * always merged, so a response read before a message was saved can't hide it.
 */

type ConversationList = { conversations: ConversationSummary[] };

export function inboxKey() {
  return orpc.inbox.key();
}

export function conversationListKey() {
  return orpc.inbox.list.queryKey();
}

export function conversationKey(id: string) {
  return orpc.inbox.get.queryKey({ input: { id } });
}

export function toSummary(detail: ConversationDetail): ConversationSummary {
  return {
    id: detail.id,
    state: detail.state,
    handoffReason: detail.handoffReason,
    createdAt: detail.createdAt,
    lastMessageAt: detail.lastMessageAt,
    closedAt: detail.closedAt,
    updatedAt: detail.updatedAt,
    visitor: detail.visitor,
    unread: detail.unread,
    preview: detail.preview,
  };
}

/** The newer of two copies of one conversation; ties go to `incoming`. */
function newerOf<T extends Conversation>(current: T, incoming: T): T {
  const winner = isOlder(incoming, current) ? current : incoming;
  return {
    ...winner,
    lastMessageAt: laterIso(current.lastMessageAt, incoming.lastMessageAt),
  };
}

/**
 * A visitor message is saved first and classified later, so it can arrive
 * twice. Declining only ever turns on, so a copy read earlier can't undo it.
 */
function laterCopy(current: Message, incoming: Message): Message {
  if (current.author === "visitor" && incoming.author === "visitor") {
    return { ...incoming, declined: current.declined || incoming.declined };
  }
  return incoming;
}

const PENDING = "pending:";
let pendingCount = 0;

/** Saved message → the pending copy it replaced. */
const shownAs = new Map<string, string>();

/** A message's identity on screen, which stays the same when its saved copy arrives. */
export function messageKey(id: string): string {
  return shownAs.get(id) ?? id;
}

function savedCopyOf(pending: Message, saved: Message): boolean {
  if (pending.author === "member" && saved.author === "member") {
    return (
      pending.member.id === saved.member.id &&
      pending.body.trim() === saved.body.trim()
    );
  }
  return (
    pending.author === "system" &&
    saved.author === "system" &&
    pending.event.kind === saved.event.kind
  );
}

/** Drops the pending copies of messages that have now arrived, from whichever way came first. */
function settlePending(
  current: readonly Message[],
  incoming: readonly Message[],
): readonly Message[] {
  if (!current.some((message) => message.id.startsWith(PENDING))) {
    return current;
  }
  const known = new Set(current.map((message) => message.id));
  let left = current;
  for (const saved of incoming) {
    if (known.has(saved.id)) continue;
    const pending = left.find(
      (message) =>
        message.id.startsWith(PENDING) && savedCopyOf(message, saved),
    );
    if (!pending) continue;
    shownAs.set(saved.id, pending.id);
    left = left.filter((message) => message !== pending);
  }
  return left;
}

/** Like `mergeMessages`, but a message already cached takes the incoming copy. */
function upsertMessages(
  cached: readonly Message[],
  incoming: readonly Message[],
): Message[] {
  const current = settlePending(cached, incoming);
  const copies = new Map(incoming.map((message) => [message.id, message]));
  const updated = current.map((message) => {
    const copy = copies.get(message.id);
    return copy ? laterCopy(message, copy) : message;
  });
  return mergeMessages(updated, incoming);
}

function mergeDetail(
  current: ConversationDetail | undefined,
  incoming: ConversationDetail,
): ConversationDetail {
  if (!current) return incoming;
  return {
    ...newerOf(current, incoming),
    messages: upsertMessages(current.messages, incoming.messages),
    // Sources and agent turns are logged just after a reply is published, so
    // a refetch can carry them for a conversation whose `updatedAt` didn't change.
    agentSources: { ...current.agentSources, ...incoming.agentSources },
    agentTurns: { ...current.agentTurns, ...incoming.agentTurns },
    agentCitations: { ...current.agentCitations, ...incoming.agentCitations },
  };
}

function mergeList(
  current: ConversationList | undefined,
  incoming: ConversationList,
): ConversationList {
  if (!current) return incoming;
  const cached = new Map(
    current.conversations.map((summary) => [summary.id, summary]),
  );
  const merged = incoming.conversations.map((summary) => {
    const existing = cached.get(summary.id);
    cached.delete(summary.id);
    return existing ? newerOf(existing, summary) : summary;
  });
  // Conversations aren't deleted, so one missing from a response either got a
  // message after the request was read or fell off the end of the capped,
  // newest-first page. Only the first kind is newer than the oldest row returned.
  const oldest = incoming.conversations.at(-1)?.lastMessageAt;
  const added = [...cached.values()].filter(
    (summary) =>
      oldest === undefined ||
      Date.parse(summary.lastMessageAt) >= Date.parse(oldest),
  );
  return { conversations: [...added, ...merged] };
}

/** The list query, merged into the cache instead of replacing it. */
export function conversationListOptions(
  queryClient: QueryClient,
  options: { refetchInterval: number | false; staleTime?: number },
) {
  return queryOptions({
    queryKey: conversationListKey(),
    queryFn: async ({ signal }) => {
      const incoming = await client.inbox.list(undefined, { signal });
      // Read the cache after the request so events that landed meanwhile survive.
      return mergeList(
        queryClient.getQueryData(conversationListKey()),
        incoming,
      );
    },
    ...options,
  });
}

/** One conversation's query, merged into the cache instead of replacing it. */
export function conversationOptions(queryClient: QueryClient, id: string) {
  return queryOptions({
    queryKey: conversationKey(id),
    queryFn: async ({ signal }) => {
      const incoming = await client.inbox.get({ id }, { signal });
      return mergeDetail(
        queryClient.getQueryData(conversationKey(id)),
        incoming,
      );
    },
  });
}

/** Adds or updates one conversation in the list; a no-op before the list has loaded. */
export function writeSummary(
  queryClient: QueryClient,
  summary: ConversationSummary,
): void {
  queryClient.setQueryData(conversationListKey(), (list) => {
    if (!list) return list;
    const exists = list.conversations.some(
      (conversation) => conversation.id === summary.id,
    );
    return {
      conversations: exists
        ? list.conversations.map((conversation) =>
            conversation.id === summary.id
              ? newerOf(conversation, summary)
              : conversation,
          )
        : [summary, ...list.conversations],
    };
  });
}

/** Stores a conversation returned by the server in both the detail and the list. */
export async function writeConversation(
  queryClient: QueryClient,
  detail: ConversationDetail,
): Promise<void> {
  // An older poll still in flight would overwrite the fresher result.
  await Promise.all([
    queryClient.cancelQueries({ queryKey: conversationKey(detail.id) }),
    queryClient.cancelQueries({ queryKey: conversationListKey() }),
  ]);
  queryClient.setQueryData(conversationKey(detail.id), (current) =>
    mergeDetail(current, detail),
  );
  writeSummary(queryClient, toSummary(detail));
}

/** Adds a message to the cached conversation, if it's cached, or updates the cached copy. */
export function appendMessage(
  queryClient: QueryClient,
  message: Message,
): void {
  queryClient.setQueryData(
    conversationKey(message.conversationId),
    (detail) => {
      if (!detail) return detail;
      return {
        ...detail,
        messages: upsertMessages(detail.messages, [message]),
        lastMessageAt: laterIso(detail.lastMessageAt, message.createdAt),
      };
    },
  );
}

/** What a member did, shown before the server has confirmed it. */
export type PendingAction =
  | { action: Exclude<MemberAction, "reply"> }
  | { action: "reply"; body: string; member: MessageMember };

/**
 * Shows a member's action at once and returns how to undo it. The server still
 * decides: its answer replaces all of this.
 */
export async function showPendingAction(
  queryClient: QueryClient,
  id: string,
  pending: PendingAction,
): Promise<() => void> {
  // A response read before the action would put the old state back.
  await Promise.all([
    queryClient.cancelQueries({ queryKey: conversationKey(id) }),
    queryClient.cancelQueries({ queryKey: conversationListKey() }),
  ]);
  const detail = queryClient.getQueryData(conversationKey(id));
  const state = detail ? nextState(detail.state, pending.action) : null;
  if (!detail || !state) return () => undefined;

  const createdAt = laterIso(detail.lastMessageAt, new Date().toISOString());
  const base = () => {
    pendingCount += 1;
    return { id: `${PENDING}${pendingCount}`, conversationId: id, createdAt };
  };
  const added: Message[] = [];
  switch (pending.action) {
    case "take_over":
      added.push({
        ...base(),
        author: "system",
        event: { kind: "taken_over" },
      });
      break;
    case "hand_back":
      added.push({
        ...base(),
        author: "system",
        event: { kind: "handed_back" },
      });
      break;
    case "close":
      added.push({
        ...base(),
        author: "system",
        event: { kind: "closed", by: "member" },
      });
      break;
    case "reply":
      if (detail.state !== state) {
        added.push({
          ...base(),
          author: "system",
          event: { kind: "taken_over" },
        });
      }
      added.push({
        ...base(),
        author: "member",
        body: pending.body,
        member: pending.member,
      });
      break;
    default: {
      const unhandled: never = pending;
      throw new Error(`Unhandled action: ${JSON.stringify(unhandled)}`);
    }
  }

  const setState = (from: ConversationDetail["state"], to: typeof from) => {
    queryClient.setQueryData(conversationKey(id), (current) =>
      current?.state === from ? { ...current, state: to } : current,
    );
    queryClient.setQueryData(conversationListKey(), (list) =>
      list
        ? {
            conversations: list.conversations.map((summary) =>
              summary.id === id && summary.state === from
                ? { ...summary, state: to }
                : summary,
            ),
          }
        : list,
    );
  };
  queryClient.setQueryData(conversationKey(id), (current) =>
    current
      ? { ...current, messages: [...current.messages, ...added] }
      : current,
  );
  setState(detail.state, state);

  return () => {
    const ids = new Set(added.map((message) => message.id));
    queryClient.setQueryData(conversationKey(id), (current) =>
      current
        ? {
            ...current,
            messages: current.messages.filter(
              (message) => !ids.has(message.id),
            ),
          }
        : current,
    );
    setState(state, detail.state);
  };
}

/** Fetches a conversation the member is about to open. */
export function prefetchConversation(
  queryClient: QueryClient,
  id: string,
): void {
  void queryClient.prefetchQuery({
    ...conversationOptions(queryClient, id),
    staleTime: 30_000,
  });
}

/** Applies a state change to the cached conversation and its list row. */
export function patchConversation(
  queryClient: QueryClient,
  conversation: Conversation,
): void {
  queryClient.setQueryData(conversationKey(conversation.id), (detail) =>
    detail
      ? { ...detail, ...newerOf<Conversation>(detail, conversation) }
      : detail,
  );
  queryClient.setQueryData(conversationListKey(), (list) =>
    list
      ? {
          conversations: list.conversations.map((summary) =>
            summary.id === conversation.id
              ? { ...summary, ...newerOf<Conversation>(summary, conversation) }
              : summary,
          ),
        }
      : list,
  );
}

/**
 * Takes a summary pushed by the server. The cached conversation keeps its
 * messages; when the summary says there are newer ones, it refetches.
 */
export function receiveSummary(
  queryClient: QueryClient,
  summary: ConversationSummary,
): void {
  writeSummary(queryClient, summary);
  const detail = queryClient.getQueryData(conversationKey(summary.id));
  if (!detail || isOlder(summary, detail)) return;
  if (Date.parse(summary.lastMessageAt) > Date.parse(detail.lastMessageAt)) {
    void queryClient.invalidateQueries({
      queryKey: conversationKey(summary.id),
    });
    return;
  }
  queryClient.setQueryData(conversationKey(summary.id), (current) =>
    current ? { ...current, ...newerOf(toSummary(current), summary) } : current,
  );
}

/** Refetches one conversation and the list, for when the cache can't be trusted. */
export async function refreshConversation(
  queryClient: QueryClient,
  id: string,
): Promise<void> {
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: conversationKey(id) }),
    queryClient.invalidateQueries({ queryKey: conversationListKey() }),
  ]);
}
