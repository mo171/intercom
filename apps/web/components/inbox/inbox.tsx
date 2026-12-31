"use client";

import type {
  ConversationDetail,
  ConversationSummary,
} from "@movindesk/shared";
import { InfoIcon, PanelRightCloseIcon } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import { usePanelRef } from "react-resizable-panels";
import { ConversationDetails } from "@/components/inbox/conversation-details";
import { IconButton } from "@/components/dashboard/icon-button";
import { ConversationList } from "@/components/inbox/conversation-list";
import { ConversationPane } from "@/components/inbox/conversation-pane";
import { InboxClockProvider } from "@/components/inbox/inbox-clock";
import {
  useConversationDetail,
  useConversations,
} from "@/components/inbox/use-inbox";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import {
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
} from "@/components/ui/resizable";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Toaster } from "@/components/ui/sonner";
import { useNarrowerThan } from "@/hooks/use-mobile";
import { cn } from "@/lib/utils";
import {
  formatInboxPanes,
  INBOX_LAYOUT_COOKIE,
  type InboxPanes,
} from "@/lib/inbox/layout-cookie";
import { visitorLabel } from "@/lib/inbox/format";
import { useOpenConversationId } from "@/lib/inbox/navigation";
import { inboxRoute } from "@/lib/routes";

const ONE_YEAR_SECONDS = 60 * 60 * 24 * 365;

/** Only for widths a member chose: a small window squeezes the panes for a while. */
function savePanes() {
  if (window.innerWidth < THREE_PANES_PX) return;
  const list = document.getElementById("list")?.offsetWidth;
  const details = document.getElementById("details")?.offsetWidth;
  if (!list || details === undefined) return;
  const value = formatInboxPanes({ list, details });
  document.cookie = `${INBOX_LAYOUT_COOKIE}=${value}; path=/; max-age=${ONE_YEAR_SECONDS}; samesite=lax`;
}

/** The sidebar, three panes at their smallest, and the gaps between them. */
const THREE_PANES_PX = 1280;
/** Below this, only the list or the conversation fits. */
const TWO_PANES_PX = 1024;

type OpenConversation = {
  requestedId: string | undefined;
  /** The freshest copy: the detail once loaded, else the list's summary. */
  conversation: ConversationSummary | null;
  detail: ConversationDetail | undefined;
  loading: boolean;
  /** The messages couldn't be loaded and nothing is cached. */
  failed: boolean;
  retry: () => void;
};

export function Inbox({
  initialNow,
  panes,
}: {
  initialNow: number;
  panes: InboxPanes;
}) {
  return (
    <InboxClockProvider initialNow={initialNow}>
      <InboxPanesView panes={panes} />
      <Toaster position="top-center" />
    </InboxClockProvider>
  );
}

function useOpenConversation(
  requestedId: string | undefined,
): OpenConversation {
  const conversations = useConversations();
  const summary =
    conversations.find((conversation) => conversation.id === requestedId) ??
    null;
  const query = useConversationDetail(requestedId, summary);
  return {
    requestedId,
    conversation: query.data ?? summary,
    detail: query.data,
    loading: query.isPending && query.fetchStatus !== "idle",
    failed: query.isError && query.data === undefined,
    retry: () => void query.refetch(),
  };
}

function InboxPanesView({ panes }: { panes: InboxPanes }) {
  const searchParams = useSearchParams();
  const selectedId = useOpenConversationId();
  const filterValue = searchParams.get("state");
  const open = useOpenConversation(selectedId);
  const [search, setSearch] = useState("");
  const onePane = useNarrowerThan(TWO_PANES_PX);

  // The address changes without the server, so the title has to follow here.
  const title = open.conversation
    ? `${visitorLabel(open.conversation.visitor)} · Inbox · MovinDesk`
    : "Inbox · MovinDesk";
  useEffect(() => {
    document.title = title;
  }, [title]);

  const list = (
    <ConversationList
      selectedId={selectedId}
      filterValue={filterValue}
      search={search}
      onSearchChange={setSearch}
    />
  );

  if (onePane) {
    return selectedId ? (
      <MobileConversation
        open={open}
        backHref={inboxRoute({ state: filterValue ?? undefined })}
      />
    ) : (
      list
    );
  }

  return <DesktopPanes panes={panes} list={list} open={open} />;
}

function DesktopPanes({
  panes,
  list,
  open,
}: {
  panes: InboxPanes;
  list: ReactNode;
  open: OpenConversation;
}) {
  const { conversation } = open;
  const detailsRef = usePanelRef();
  const detailsInSheet = useNarrowerThan(THREE_PANES_PX);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(panes.details !== 0);

  function toggleDetails() {
    if (detailsInSheet) {
      setSheetOpen(true);
      return;
    }
    const panel = detailsRef.current;
    if (!panel) return;
    if (panel.isCollapsed()) {
      panel.expand();
    } else {
      panel.collapse();
    }
    requestAnimationFrame(savePanes);
  }

  return (
    // Narrow screens get one pane as soon as the browser takes over; until then nothing.
    <div className="h-full p-3 max-lg:hidden">
      <ResizablePanelGroup
        id="inbox"
        orientation="horizontal"
        onLayoutChanged={(_layout, meta) => {
          if (meta.isUserInteraction) savePanes();
        }}
      >
        <ResizablePanel
          id="list"
          defaultSize={panes.list}
          minSize="260px"
          maxSize="420px"
          groupResizeBehavior="preserve-pixel-size"
        >
          <PaneCard>{list}</PaneCard>
        </ResizablePanel>
        <PaneHandle />
        <ResizablePanel id="conversation" minSize="360px">
          <PaneCard>
            <ConversationPane
              conversation={conversation}
              detail={open.detail}
              loading={open.loading}
              failed={open.failed}
              onRetry={open.retry}
              requestedId={open.requestedId}
              details={{
                open: detailsInSheet ? sheetOpen : detailsOpen,
                toggle: toggleDetails,
              }}
            />
          </PaneCard>
        </ResizablePanel>
        {detailsInSheet ? null : (
          <>
            <PaneHandle className="max-xl:hidden" />
            <ResizablePanel
              id="details"
              className="max-xl:hidden"
              panelRef={detailsRef}
              defaultSize={panes.details}
              minSize="240px"
              maxSize="380px"
              groupResizeBehavior="preserve-pixel-size"
              collapsible
              collapsedSize={0}
              onResize={(size) => setDetailsOpen(size.asPercentage > 0)}
            >
              <PaneCard className={cn(!detailsOpen && "ring-0")}>
                <div className="flex h-full min-h-0 flex-col">
                  <div className="flex h-14 shrink-0 items-center gap-2 border-b pr-2 pl-4">
                    <h2 className="text-sm font-semibold tracking-[-0.01em]">
                      Details
                    </h2>
                    <IconButton
                      label="Hide details"
                      side="bottom"
                      className="ml-auto"
                      onClick={toggleDetails}
                    >
                      <PanelRightCloseIcon />
                    </IconButton>
                  </div>
                  {conversation ? (
                    <ScrollArea className="min-h-0 flex-1">
                      <ConversationDetails conversation={conversation} />
                    </ScrollArea>
                  ) : (
                    <Empty>
                      <EmptyHeader>
                        <EmptyMedia variant="icon">
                          <InfoIcon />
                        </EmptyMedia>
                        <EmptyTitle>No details yet</EmptyTitle>
                        <EmptyDescription>
                          Open a conversation to see where the visitor is and
                          what they&apos;re looking at.
                        </EmptyDescription>
                      </EmptyHeader>
                    </Empty>
                  )}
                </div>
              </PaneCard>
            </ResizablePanel>
          </>
        )}
      </ResizablePanelGroup>
      {detailsInSheet ? (
        <DetailsSheet
          open={sheetOpen}
          onOpenChange={setSheetOpen}
          conversation={conversation}
        />
      ) : null}
    </div>
  );
}

/** The gap between cards is the drag target; the grip only shows on hover. */
function PaneHandle({ className }: { className?: string }) {
  return (
    <ResizableHandle
      className={cn(
        "w-3 bg-transparent after:inset-y-[40%] after:w-1 after:rounded-full after:transition-colors hover:after:bg-foreground/20 focus-visible:ring-0 focus-visible:after:bg-brand/60",
        className,
      )}
    />
  );
}

function PaneCard({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "h-full min-h-0 overflow-hidden rounded-xl bg-card ring-1 ring-foreground/10",
        className,
      )}
    >
      {children}
    </div>
  );
}

/** The details where there's no room for a third pane. */
function DetailsSheet({
  open,
  onOpenChange,
  conversation,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  conversation: ConversationSummary | null;
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="w-full gap-0 sm:max-w-sm">
        <SheetHeader className="border-b">
          <SheetTitle>Details</SheetTitle>
          <SheetDescription>
            {conversation
              ? visitorLabel(conversation.visitor)
              : "No conversation"}
          </SheetDescription>
        </SheetHeader>
        {conversation ? (
          <ScrollArea className="min-h-0 flex-1">
            <ConversationDetails conversation={conversation} />
          </ScrollArea>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

function MobileConversation({
  open,
  backHref,
}: {
  open: OpenConversation;
  backHref: string;
}) {
  const [detailsOpen, setDetailsOpen] = useState(false);
  const { conversation } = open;

  return (
    <>
      <ConversationPane
        conversation={conversation}
        detail={open.detail}
        loading={open.loading}
        failed={open.failed}
        onRetry={open.retry}
        requestedId={open.requestedId}
        backHref={backHref}
        details={{
          open: detailsOpen,
          toggle: () => setDetailsOpen((open) => !open),
        }}
      />
      <DetailsSheet
        open={detailsOpen}
        onOpenChange={setDetailsOpen}
        conversation={conversation}
      />
    </>
  );
}
