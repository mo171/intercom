import type { ConversationDetail } from "@movindesk/shared";
import {
  defaultShouldDehydrateQuery,
  dehydrate,
  HydrationBoundary,
  matchQuery,
} from "@tanstack/react-query";
import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { Inbox } from "@/components/inbox/inbox";
import { requireSection } from "@/lib/auth/require-section";
import { visitorLabel } from "@/lib/inbox/format";
import {
  INBOX_LAYOUT_COOKIE,
  parseInboxPanes,
} from "@/lib/inbox/layout-cookie";
import { orpcServer } from "@/lib/orpc/server";
import { getQueryClient } from "@/lib/query/client";

type InboxPageProps = PageProps<"/dashboard/inbox/[[...conversationId]]">;

/** Shares the request's query client, so metadata and the page fetch once. */
async function fetchConversation(
  id: string,
): Promise<ConversationDetail | null> {
  try {
    return await getQueryClient().fetchQuery(
      orpcServer.inbox.get.queryOptions({ input: { id } }),
    );
  } catch {
    return null;
  }
}

function requestTime(): number {
  return Date.now();
}

export async function generateMetadata({
  params,
}: InboxPageProps): Promise<Metadata> {
  const { conversationId } = await params;
  const id = conversationId?.[0];
  const conversation = id ? await fetchConversation(id) : null;
  return {
    title: conversation
      ? `${visitorLabel(conversation.visitor)} · Inbox · MovinDesk`
      : "Inbox · MovinDesk",
  };
}

/**
 * One page for the inbox and every conversation in it. Moving between them happens in
 * the browser (lib/inbox/navigation.ts); this renders the one the address opens with.
 */
export default async function InboxPage({ params }: InboxPageProps) {
  const { conversationId = [] } = await params;
  if (conversationId.length > 1) notFound();
  const [id] = conversationId;
  await requireSection("inbox");
  const queryClient = getQueryClient();
  const [cookieStore] = await Promise.all([
    cookies(),
    queryClient.prefetchQuery(orpcServer.inbox.list.queryOptions()),
    id ? fetchConversation(id) : null,
  ]);
  const inboxKey = orpcServer.inbox.key();

  return (
    // The layout already dehydrates the shared queries.
    <HydrationBoundary
      state={dehydrate(queryClient, {
        shouldDehydrateQuery: (query) =>
          defaultShouldDehydrateQuery(query) &&
          matchQuery({ queryKey: inboxKey }, query),
      })}
    >
      <div className="h-[calc(100svh-var(--header-height))] min-h-0 overflow-hidden md:h-[calc(100svh-var(--header-height)-1rem)]">
        <Inbox
          initialNow={requestTime()}
          panes={parseInboxPanes(cookieStore.get(INBOX_LAYOUT_COOKIE)?.value)}
        />
      </div>
    </HydrationBoundary>
  );
}
