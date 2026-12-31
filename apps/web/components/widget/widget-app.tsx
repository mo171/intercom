"use client";

import {
  DomainNotAllowedError,
  type Message,
  type PublicWidgetConfig,
  VisitorUnauthorizedError,
  WidgetNotFoundError,
  type WidgetSession,
  type WidgetStartInput,
  type WidgetThread,
} from "@movindesk/shared";
import {
  QueryClientProvider,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  type RealtimeStatus,
  realtimeEnabled,
} from "@/lib/realtime/use-realtime-room";
import { visiblePartial } from "@/lib/realtime/agent-stream";
import { cn } from "@/lib/utils";
import {
  type EmbedLayoutMessage,
  type EmbedLayoutState,
  isEmbedViewportMessage,
} from "@/lib/widget/embed-protocol";
import {
  canRequestHuman,
  headerStatus,
  lastMember,
  mergeThread,
  startsNewConversation,
  toWidgetMessages,
} from "@/lib/widget/thread";
import {
  createVisitorQueryClient,
  readVisitorToken,
  saveVisitorToken,
  visitorClient,
  visitorOrpc,
} from "@/lib/widget/visitor-client";
import type { WidgetAppearance, WidgetMessage } from "./types";
import { useAgentWorking } from "./use-agent-working";
import { threadKey, useVisitorRoom } from "./use-visitor-room";
import { WidgetLauncher } from "./widget-launcher";
import { widgetThemeStyle } from "./widget-theme";
import type { WidgetWindow } from "./widget-window";

/** Longer than closing takes in widget.css, so the frame never cuts it off. */
const CLOSE_MS = 220;

// The one place that imports on demand: this page loads on every page of a customer's
// site, and most visitors never open the chat.
const loadWindow = () => import("./widget-window");

/** Only when real time is off: without it, owner replies arrive by polling. */
const OPEN_POLL_INTERVAL_MS = 15_000;

type WidgetAppProps = {
  config: PublicWidgetConfig;
  agentAvatarUrl: string;
  /** The embedding page's hostname, from the embed script. */
  host: string | null;
};

export function WidgetApp(props: WidgetAppProps) {
  const [queryClient] = useState(createVisitorQueryClient);
  return (
    <QueryClientProvider client={queryClient}>
      <Widget {...props} />
    </QueryClientProvider>
  );
}

const SESSION_RETRY_BASE_MS = 1_000;
const SESSION_RETRY_MAX_MS = 30_000;

/** The server refused this page for good; anything else is worth retrying. */
function isSessionRefused(error: unknown): boolean {
  return (
    error instanceof DomainNotAllowedError ||
    error instanceof WidgetNotFoundError
  );
}

function visitorDetails(): WidgetStartInput["details"] {
  return {
    timezone:
      Intl.DateTimeFormat().resolvedOptions().timeZone?.slice(0, 100) || null,
    language: navigator.language?.slice(0, 35) || null,
    // Cross-origin, the iframe's referrer is the page it's embedded in.
    page: document.referrer.slice(0, 2048) || null,
    referrer: null,
  };
}

function postLayout(message: EmbedLayoutMessage) {
  if (window.parent === window) return;
  // The page's origin isn't known here, and layout state isn't sensitive.
  window.parent.postMessage(message, "*");
}

function connectionCopy(status: RealtimeStatus): string | null {
  switch (status) {
    case "reconnecting":
      return "Reconnecting…";
    case "offline":
      return "You're offline";
    case "disabled":
    case "connecting":
    case "open":
      return null;
    default: {
      const unhandled: never = status;
      throw new Error(`Unhandled status: ${String(unhandled)}`);
    }
  }
}

function countReplies(messages: readonly Message[]): number {
  return messages.filter(
    (message) => message.author === "member" || message.author === "agent",
  ).length;
}

function Widget({
  config: initialConfig,
  agentAvatarUrl,
  host,
}: WidgetAppProps) {
  const queryClient = useQueryClient();
  const { workspaceId } = initialConfig;
  const [phase, setPhase] = useState<"closed" | "open" | "closing">("closed");
  const open = phase === "open";
  const [Window, setWindow] = useState<typeof WidgetWindow | null>(null);
  const [mobile, setMobile] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [pending, setPending] = useState<readonly WidgetMessage[]>([]);
  const [seenReplies, setSeenReplies] = useState<number | null>(null);
  const pendingId = useRef(0);
  const lastSend = useRef<Promise<unknown>>(Promise.resolve());
  const launcherRef = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);

  const sessionKey = ["widget-session", workspaceId, host] as const;
  const configOptions = visitorOrpc.widget.getConfig.queryOptions({
    input: { workspaceId },
  });

  async function startSession() {
    if (!host) throw new Error("The embed script didn't pass a host.");
    const session = await visitorClient.widget.start({
      workspaceId,
      host,
      token: readVisitorToken(workspaceId),
      details: visitorDetails(),
    });
    saveVisitorToken(workspaceId, session.token);
    return session;
  }

  /** Runs a visitor call, starting a fresh session once if the token expired. */
  async function asVisitor<T>(call: () => Promise<T>): Promise<T> {
    try {
      return await call();
    } catch (error) {
      if (!(error instanceof VisitorUnauthorizedError)) throw error;
      const previous =
        queryClient.getQueryData<WidgetSession>(sessionKey)?.visitorId;
      // The saved token goes along: if it's still good, the server resumes the same
      // visitor and their conversation. Only an invalid one makes a new visitor.
      const next = await queryClient.fetchQuery({
        queryKey: sessionKey,
        queryFn: startSession,
        staleTime: 0,
      });
      // Threads merge into the cache, so another visitor's would linger.
      if (previous && next.visitorId !== previous) {
        queryClient.setQueryData(threadKey, {
          conversation: null,
          messages: [],
        });
      }
      return call();
    }
  }

  const session = useQuery({
    queryKey: sessionKey,
    queryFn: startSession,
    enabled: host !== null,
    staleTime: Infinity,
    gcTime: Infinity,
    retry: (_failureCount, error) => !isSessionRefused(error),
    retryDelay: (attempt) =>
      Math.min(SESSION_RETRY_BASE_MS * 2 ** attempt, SESSION_RETRY_MAX_MS),
    refetchOnWindowFocus: (query) =>
      query.state.status === "error" && !isSessionRefused(query.state.error),
  });

  // The page renders with the settings of its request; the owner can change
  // them while the widget stays open.
  const config = useQuery({
    ...configOptions,
    initialData: initialConfig,
    refetchOnWindowFocus: true,
  }).data;

  const thread = useQuery({
    queryKey: threadKey,
    queryFn: async () => {
      const incoming = await asVisitor(() => visitorClient.widget.getThread());
      // Read the cache after the request so events that landed meanwhile survive.
      return mergeThread(queryClient.getQueryData(threadKey), incoming);
    },
    enabled: session.isSuccess,
    refetchOnWindowFocus: true,
    refetchInterval: open && !realtimeEnabled ? OPEN_POLL_INTERVAL_MS : false,
  });

  function catchUp() {
    void queryClient.invalidateQueries({ queryKey: threadKey });
    void queryClient.invalidateQueries({ queryKey: configOptions.queryKey });
  }

  const conversationId = thread.data?.conversation?.id;
  const room = useVisitorRoom({
    conversationId,
    getToken: async () =>
      (
        await asVisitor(() =>
          visitorClient.widget.getRealtimeToken({ conversationId }),
        )
      ).token,
    onVisitorMessage: (message) =>
      setPending((current) => {
        const index = current.findIndex(
          (optimistic) => optimistic.body === message.body,
        );
        return index === -1
          ? current
          : current.filter((_, position) => position !== index);
      }),
    onOpen: catchUp,
  });
  const partial = visiblePartial(
    room.agentPartial,
    thread.data?.conversation?.state,
    thread.data?.messages ?? [],
  );
  const agentWorking = useAgentWorking(
    thread.data?.conversation ?? null,
    thread.data?.messages ?? [],
    partial !== null,
  );

  const blocked =
    host === null ||
    isSessionRefused(session.error) ||
    thread.error instanceof DomainNotAllowedError ||
    thread.error instanceof VisitorUnauthorizedError;
  const layoutState: EmbedLayoutState | null = blocked
    ? "hidden"
    : !session.isSuccess
      ? null
      : phase === "closed"
        ? "collapsed"
        : "open";

  useEffect(() => {
    if (layoutState === null) return;
    postLayout({
      type: "movindesk:layout",
      state: layoutState,
      position: config.position,
    });
  }, [layoutState, config.position]);

  useEffect(() => {
    function onMessage(event: MessageEvent) {
      if (event.source !== window.parent) return;
      if (!host || new URL(event.origin).hostname !== host) return;
      if (isEmbedViewportMessage(event.data)) setMobile(event.data.mobile);
    }
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [host]);

  // TanStack Query refetches on visibility changes; clicking into the iframe
  // only fires `focus`.
  const catchUpRef = useRef(catchUp);
  useLayoutEffect(() => {
    catchUpRef.current = catchUp;
  });
  useEffect(() => {
    if (!session.isSuccess) return;
    const onFocus = () => catchUpRef.current();
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [session.isSuccess]);

  useEffect(() => {
    if (wasOpen.current && !open) launcherRef.current?.focus();
    wasOpen.current = open;
  }, [open]);

  useEffect(() => {
    if (phase !== "closing") return;
    const timer = setTimeout(() => setPhase("closed"), CLOSE_MS);
    return () => clearTimeout(timer);
  }, [phase]);

  function prepareWindow() {
    void loadWindow().then(
      (loaded) => setWindow(() => loaded.WidgetWindow),
      () => undefined,
    );
  }
  function show() {
    prepareWindow();
    setPhase("open");
  }
  function hide() {
    setPhase((current) => (current === "open" ? "closing" : current));
  }

  // Once the customer's page has nothing better to do.
  const ready = session.isSuccess;
  useEffect(() => {
    if (!ready) return;
    const load = () =>
      void loadWindow().then(
        (loaded) => setWindow(() => loaded.WidgetWindow),
        () => undefined,
      );
    if (typeof window.requestIdleCallback !== "function") {
      const timer = setTimeout(load, 1_000);
      return () => clearTimeout(timer);
    }
    const idle = window.requestIdleCallback(load, { timeout: 4_000 });
    return () => window.cancelIdleCallback(idle);
  }, [ready]);

  // Not on phones: the keyboard would cover the conversation.
  const windowReady = Window !== null;
  useEffect(() => {
    if (!open || !windowReady || mobile) return;
    document.getElementById("widget-message")?.focus({ preventScroll: true });
  }, [open, windowReady, mobile]);

  // Replies already there when the widget loads, or seen while it's open,
  // don't count as new.
  const replies = thread.data ? countReplies(thread.data.messages) : null;
  if (
    replies !== null &&
    replies !== seenReplies &&
    (open || seenReplies === null)
  ) {
    setSeenReplies(replies);
  }
  const unread =
    !open && replies !== null && seenReplies !== null
      ? Math.max(0, replies - seenReplies)
      : 0;

  function handleCallError(error: unknown, message: string) {
    if (
      error instanceof DomainNotAllowedError ||
      error instanceof VisitorUnauthorizedError
    ) {
      void queryClient.invalidateQueries({ queryKey: threadKey });
    }
    setNotice(message);
  }

  async function send(body: string): Promise<boolean> {
    setNotice(null);
    pendingId.current += 1;
    const optimistic: WidgetMessage = {
      id: `pending-${pendingId.current}`,
      author: "visitor",
      body,
    };
    setPending((current) => [...current, optimistic]);
    try {
      // One at a time: two quick messages must be saved in the order they were typed.
      const sent = lastSend.current.then(() =>
        asVisitor(() => visitorClient.widget.sendMessage({ body })),
      );
      lastSend.current = sent.catch(() => undefined);
      const next = await sent;
      queryClient.setQueryData<WidgetThread>(threadKey, (current) =>
        mergeThread(current, next),
      );
      return true;
    } catch (error) {
      handleCallError(error, "Your message couldn't be sent. Try again.");
      return false;
    } finally {
      setPending((current) =>
        current.filter((message) => message.id !== optimistic.id),
      );
    }
  }

  async function requestHuman() {
    setNotice(null);
    try {
      const next = await asVisitor(() => visitorClient.widget.requestHuman());
      queryClient.setQueryData<WidgetThread>(threadKey, (current) =>
        mergeThread(current, next),
      );
    } catch (error) {
      handleCallError(error, "We couldn't reach a person. Try again.");
    }
  }

  if (layoutState === null || layoutState === "hidden") return null;

  // Until the thread loads, a returning visitor's history is unknown.
  const threadLoaded = thread.data !== undefined;
  const conversation = thread.data?.conversation ?? null;
  const serverMessages = thread.data?.messages ?? [];
  const newConversation = threadLoaded && startsNewConversation(conversation);
  const messages: WidgetMessage[] = [
    ...toWidgetMessages(serverMessages),
    ...(partial
      ? [
          {
            id: partial.messageId,
            author: "agent" as const,
            body: partial.text,
            streaming: true,
          },
        ]
      : []),
    // Shown before the conversation exists; the server saves it on first send.
    ...(newConversation
      ? [{ id: "greeting", author: "agent" as const, body: config.greeting }]
      : []),
    ...pending,
  ];
  const loadFailed = thread.isError && !thread.data;

  const appearance: WidgetAppearance = {
    agentEnabled: config.agentEnabled,
    agentName: config.agentName,
    agentAvatarUrl,
    color: config.color,
    position: config.position,
    greeting: config.greeting,
    suggestedQuestions: config.suggestedQuestions,
  };
  // The dots start with the visitor's message, not once the server has saved it.
  const awaitingAgent =
    agentWorking ||
    (pending.length > 0 &&
      config.agentEnabled &&
      (newConversation || conversation?.state === "ai"));

  return (
    <div
      style={widgetThemeStyle(config.color)}
      onKeyDown={(event) => {
        if (event.key === "Escape") hide();
      }}
      className={cn(
        "flex h-full w-full flex-col justify-end",
        config.position === "bottom-right" ? "items-end" : "items-start",
        mobile ? null : "gap-3 p-4 pt-8",
      )}
    >
      {Window ? (
        <div
          data-open={open}
          data-full={mobile}
          data-side={config.position === "bottom-left" ? "left" : "right"}
          inert={!open}
          className={cn(
            "widget-panel flex min-h-0 w-full flex-1 flex-col",
            !mobile && "max-w-[400px]",
          )}
        >
          <Window
            appearance={appearance}
            messages={messages}
            showGreeting={false}
            showSuggestedQuestions={
              config.agentEnabled && newConversation && pending.length === 0
            }
            showTalkToHuman={
              threadLoaded && canRequestHuman(config.agentEnabled, conversation)
            }
            status={headerStatus(
              config.agentEnabled,
              conversation,
              lastMember(serverMessages),
            )}
            notice={notice}
            connection={connectionCopy(room.status)}
            loadError={
              loadFailed ? { onRetry: () => void thread.refetch() } : null
            }
            loading={!threadLoaded}
            typing={
              room.ownerTyping
                ? { sender: lastMember(serverMessages) }
                : awaitingAgent
                  ? {
                      sender: {
                        name: config.agentName,
                        avatarUrl: agentAvatarUrl,
                      },
                    }
                  : null
            }
            threadKey={threadLoaded ? "loaded" : "loading"}
            onClose={hide}
            onSelectQuestion={(question) => void send(question)}
            onTalkToHuman={() => void requestHuman()}
            onSend={send}
            onTyping={newConversation ? undefined : room.setTyping}
            className={
              mobile
                ? "min-h-0 flex-1 rounded-none shadow-none ring-0"
                : "min-h-0 flex-1"
            }
          />
        </div>
      ) : null}
      <WidgetLauncher
        ref={launcherRef}
        open={open}
        loading={open && !windowReady}
        unread={unread}
        onToggle={open ? hide : show}
        onPointerEnter={prepareWindow}
        className={cn(
          "widget-launcher",
          mobile && "absolute bottom-4",
          mobile && (config.position === "bottom-left" ? "left-4" : "right-4"),
          mobile && phase !== "closed" && "invisible opacity-0",
        )}
      />
    </div>
  );
}
