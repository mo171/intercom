import "server-only";
import { setTimeout as sleep } from "node:timers/promises";
import {
  applyAgentOutcome,
  claimAiReply,
  finishAiReply,
  getConversationSummary,
  getMessagesByIds,
  getWidgetSettings,
  hasKnowledge,
  isAgentTurnCurrent,
  listConversationHistory,
  recordAgentTurn,
  setMessageClassification,
  type AgentTurnOutcomeValue,
  type HandoffReasonValue,
  type MessageClassificationValue,
  type MessageRecord,
} from "@movindesk/db";
import { streamAnswer, type RagAnswerDone } from "@movindesk/rag";
import {
  AGENT_HISTORY_MESSAGES,
  defaultAgentName,
  type StoredCitations,
} from "@movindesk/shared";
import { toMessages } from "@/lib/orpc/handlers/conversation-mappers";
import { publishSavedChange } from "@/lib/orpc/handlers/realtime";
import { publishConversationEvent } from "@/lib/realtime/publish";
import {
  checkAiReplyAllowance,
  reportAiReplyUsageSafely,
  type AiReplyAllowance,
} from "./ai-replies";
import { joinUnanswered, toRagHistory } from "./rag-history";
import { ChunkPublisher } from "./stream-publisher";

const FIRST_EVENT_TIMEOUT_MS = 45_000;
const TURN_TIMEOUT_MS = 90_000;
const TURN_CHECK_INTERVAL_MS = 300;

export type AgentTurnRequest = {
  workspaceId: string;
  conversationId: string;
  visitorMessageId: string;
};

type Persona = { agentName: string; workspaceName: string };

type TurnLog = {
  classification: MessageClassificationValue;
  outcome: AgentTurnOutcomeValue;
  handoffReason: HandoffReasonValue | null;
  replyMessageId: string | null;
  /** What the RAG said about this message, once it finished. */
  result: RagAnswerDone | null;
  errors: string[];
};

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

class AgentTurn {
  readonly log: TurnLog = {
    classification: "support_question",
    outcome: "failed",
    handoffReason: null,
    replyMessageId: null,
    result: null,
    errors: [],
  };
  private publisher: ChunkPublisher | null = null;
  private readonly marks: string[] = [];

  /** Records how long the turn took to reach a stage, for the log line. */
  mark(stage: string): void {
    this.marks.push(
      `${stage}=${Math.round(performance.now() - this.startedAt)}`,
    );
  }

  /** Adds a detail to the log line. */
  note(detail: string): void {
    this.marks.push(detail);
  }

  constructor(
    readonly startedAt: number,
    readonly request: AgentTurnRequest,
    readonly persona: Persona,
    readonly message: string,
    readonly history: readonly MessageRecord[],
    readonly agentEnabled: boolean,
    readonly showCitations: boolean,
  ) {}

  isCurrent(): Promise<boolean> {
    const { workspaceId, conversationId, visitorMessageId } = this.request;
    return isAgentTurnCurrent(workspaceId, conversationId, visitorMessageId);
  }

  async handoff(
    reason: HandoffReasonValue,
    outcome: "handoff" | "failed" = "handoff",
  ): Promise<void> {
    const { workspaceId, conversationId, visitorMessageId } = this.request;
    await this.publisher?.abandon();
    const messageIds = await applyAgentOutcome(
      workspaceId,
      conversationId,
      visitorMessageId,
      { kind: "handoff", reason },
    );
    if (!messageIds) {
      this.log.outcome = "discarded";
      return;
    }
    this.log.outcome = outcome;
    this.log.handoffReason = reason;
    await publishSavedChange({
      workspaceId,
      conversationId,
      messageIds,
      stateChanged: true,
    });
  }

  /** Saves a finished reply, unless something newer happened meanwhile. */
  private async reply(
    kind: "answered" | "small_talk" | "declined",
    publisher: ChunkPublisher,
    done: RagAnswerDone,
  ): Promise<void> {
    const { workspaceId, conversationId, visitorMessageId } = this.request;
    await publisher.drain();
    const messageIds = await applyAgentOutcome(
      workspaceId,
      conversationId,
      visitorMessageId,
      {
        kind: "reply",
        messageId: publisher.messageId,
        body: done.text,
        ...(done.citations.length > 0
          ? { citations: storedCitations(done, this.showCitations) }
          : {}),
      },
    );
    if (messageIds) {
      this.log.outcome = kind;
      this.log.replyMessageId = publisher.messageId;
      await publishSavedChange({
        workspaceId,
        conversationId,
        messageIds,
        stateChanged: false,
      });
    } else {
      this.log.outcome = "discarded";
    }
    await publisher.done();
  }

  /**
   * Lets the RAG react to the message and streams its reply to the room, while
   * re-checking every 300 ms that the turn is still current. When it isn't, the
   * request is aborted, and the RAG stops its model calls. `done` has the last
   * word: a reply that failed a check halfway is taken back and handed off.
   */
  async run(canAnswer: boolean): Promise<void> {
    const { workspaceId, conversationId, visitorMessageId } = this.request;
    const publisher = new ChunkPublisher(conversationId);
    this.publisher = publisher;

    const controller = new AbortController();
    let obsolete = false;
    let finished = false;
    let timeoutError = null as Error | null;
    const timeOut = (message: string) => {
      timeoutError ??= new Error(message);
      controller.abort();
    };
    const firstEventTimer = setTimeout(
      () => timeOut(`No decision within ${FIRST_EVENT_TIMEOUT_MS / 1000} s`),
      FIRST_EVENT_TIMEOUT_MS,
    );
    const overallTimer = setTimeout(
      () => timeOut(`The turn took longer than ${TURN_TIMEOUT_MS / 1000} s`),
      TURN_TIMEOUT_MS,
    );
    const watcher = (async () => {
      while (!finished) {
        await sleep(TURN_CHECK_INTERVAL_MS);
        if (finished) return;
        try {
          if (!(await this.isCurrent())) {
            obsolete = true;
            controller.abort();
            return;
          }
        } catch {
          // A failed check isn't evidence the turn is obsolete; try again.
        }
      }
    })();

    const { message, history } = joinUnanswered(this.history, this.message);
    let done: RagAnswerDone | null = null;
    try {
      for await (const { event, data } of streamAnswer({
        workspaceId,
        requestId: visitorMessageId,
        message,
        history: toRagHistory(history),
        agentName: this.persona.agentName,
        businessName: this.persona.workspaceName,
        canAnswer,
        citations: this.showCitations,
        signal: controller.signal,
      })) {
        if (obsolete) break;
        switch (event) {
          case "decision":
            clearTimeout(firstEventTimer);
            this.mark("decided");
            break;
          case "text":
            publisher.push(data.text);
            break;
          case "done":
            done = data;
            break;
          default: {
            const unhandled: never = event;
            throw new Error(`Unhandled RAG event: ${String(unhandled)}`);
          }
        }
      }
    } catch (error) {
      if (!obsolete) throw timeoutError ?? error;
    } finally {
      finished = true;
      clearTimeout(firstEventTimer);
      clearTimeout(overallTimer);
      await watcher;
    }

    if (obsolete || !done) {
      await publisher.abandon();
      this.log.outcome = "discarded";
      return;
    }
    this.log.result = done;
    this.log.classification = done.kind;
    if (done.outcome === "handoff") {
      await this.handoff(done.reason ?? "low_confidence");
      return;
    }
    await this.reply(done.outcome, publisher, done);
  }

  async finish(): Promise<void> {
    const { workspaceId, conversationId, visitorMessageId } = this.request;
    const { log } = this;
    const latencyMs = performance.now() - this.startedAt;
    const firstChunkAt = this.publisher?.firstChunkAt ?? null;
    const firstTokenMs =
      firstChunkAt === null ? null : firstChunkAt - this.startedAt;
    const { result } = log;
    const passages = (result?.passages ?? []).flatMap((passage) =>
      passage.chunk_id ? [{ ...passage, chunkId: passage.chunk_id }] : [],
    );
    const quoted = new Set(result?.citations.map((c) => c.passage));
    try {
      await recordAgentTurn(workspaceId, {
        conversationId,
        messageId: visitorMessageId,
        replyMessageId: log.replyMessageId,
        classification: log.classification,
        outcome: log.outcome,
        handoffReason: log.handoffReason,
        chunkIds: passages.map((passage) => passage.chunkId),
        scores: passages.map((passage) => passage.relevance ?? 0),
        sourceIds:
          log.outcome === "answered"
            ? [
                ...new Set(
                  passages.flatMap((passage) =>
                    passage.source_id && quoted.has(passage.number)
                      ? [passage.source_id]
                      : [],
                  ),
                ),
              ]
            : [],
        classifierModel: result?.model ?? "none",
        model: result?.model ?? null,
        tokensIn: result?.usage.input_tokens ?? 0,
        tokensOut: result?.usage.output_tokens ?? 0,
        latencyMs,
        firstTokenMs,
        detail: result?.detail || null,
        requestId: result?.request_id ?? null,
        error: log.errors.length > 0 ? log.errors.join("; ") : null,
      });
    } catch (error) {
      console.error(
        JSON.stringify({
          event: "agent_turn_log_failed",
          conversationId,
          visitorMessageId,
          error: errorText(error),
        }),
      );
    }
    console.info(
      `[agent] conversation=${conversationId.slice(-8)} message=${visitorMessageId.slice(-8)} classification=${log.classification} outcome=${log.outcome}${log.handoffReason ? ` reason=${log.handoffReason}` : ""} firstChunkMs=${firstTokenMs === null ? "-" : Math.round(firstTokenMs)} totalMs=${Math.round(latencyMs)}${this.marks.length > 0 ? ` ${this.marks.join(" ")}` : ""}`,
    );
  }
}

/** The quotes of a reply, as they are saved with the message. */
function storedCitations(done: RagAnswerDone, shown: boolean): StoredCitations {
  return {
    shown,
    items: done.citations.flatMap((citation) => {
      const passage = done.passages.find((p) => p.number === citation.passage);
      return passage
        ? [
            {
              number: citation.number,
              source: passage.source,
              section: passage.section,
              page: passage.page,
              quote: citation.quote,
              sourceId: passage.source_id,
              chunkId: passage.chunk_id,
            },
          ]
        : [];
    }),
  };
}

/**
 * Runs the turn as one metered AI reply. The visitor message is claimed in the
 * usage ledger before any model is called, so a rerun for the same message never
 * counts twice. Only a saved answer counts: small talk, a declined message or a
 * handoff releases the claim.
 */
async function runAsAiReply(turn: AgentTurn): Promise<void> {
  const { workspaceId, conversationId, visitorMessageId } = turn.request;
  const claim = await claimAiReply(workspaceId, {
    conversationId,
    messageId: visitorMessageId,
    model: "rag",
  });
  switch (claim.kind) {
    case "claimed":
      break;
    case "succeeded":
    case "in_progress":
      turn.note(`aiReply=${claim.kind}`);
      turn.log.outcome = "discarded";
      return;
    default: {
      const unhandled: never = claim;
      throw new Error(`Unhandled AI reply claim: ${String(unhandled)}`);
    }
  }

  const startedAt = performance.now();
  let failure: string | null = null;
  try {
    await turn.run(true);
    if (turn.log.outcome !== "answered") {
      failure = `The turn ended as ${turn.log.outcome}`;
    }
  } catch (error) {
    failure = errorText(error);
    throw error;
  } finally {
    const usage = {
      tokensIn: turn.log.result?.usage.input_tokens ?? 0,
      tokensOut: turn.log.result?.usage.output_tokens ?? 0,
      latencyMs: performance.now() - startedAt,
    };
    await finishAiReply(
      workspaceId,
      claim.aiReplyId,
      failure === null
        ? { status: "succeeded", ...usage }
        : { status: "failed", error: failure, ...usage },
    ).catch((error: unknown) => {
      turn.log.errors.push(`AI reply ledger: ${errorText(error)}`);
    });
  }
  if (failure === null) await reportAiReplyUsageSafely(workspaceId);
}

async function respond(
  turn: AgentTurn,
  allowanceCheck: Promise<AiReplyAllowance>,
): Promise<void> {
  if (!turn.agentEnabled) {
    await turn.handoff("agent_off");
    return;
  }
  const allowance = await allowanceCheck;
  turn.mark("allowance");
  if (allowance.kind === "denied") {
    // Small talk still gets a reply; a question hands off as `ai_reply_limit`.
    turn.note(`aiReplies=${allowance.reason}`);
    await turn.run(false);
    return;
  }
  await runAsAiReply(turn);
}

async function loadTurn(
  startedAt: number,
  request: AgentTurnRequest,
): Promise<AgentTurn | null> {
  const { workspaceId, conversationId, visitorMessageId } = request;
  const [conversation, settings, [visitorMessage], history, knowledge] =
    await Promise.all([
      getConversationSummary(workspaceId, conversationId),
      getWidgetSettings(workspaceId),
      getMessagesByIds(workspaceId, conversationId, [visitorMessageId]),
      listConversationHistory(
        workspaceId,
        conversationId,
        AGENT_HISTORY_MESSAGES + 1,
      ),
      hasKnowledge(workspaceId),
    ]);
  if (
    !conversation ||
    !settings ||
    !visitorMessage ||
    visitorMessage.author !== "visitor" ||
    conversation.state !== "ai"
  ) {
    return null;
  }
  const persona = {
    agentName: settings.agentName ?? defaultAgentName(settings.workspaceName),
    workspaceName: settings.workspaceName,
  };
  const earlier = history
    .filter((message) => message.id !== visitorMessageId)
    .slice(-AGENT_HISTORY_MESSAGES);
  return new AgentTurn(
    startedAt,
    request,
    persona,
    visitorMessage.body,
    earlier,
    knowledge,
    settings.showCitations,
  );
}

/** Republishes the visitor message so the inbox shows it as declined. */
async function publishVisitorMessage(request: AgentTurnRequest): Promise<void> {
  const { workspaceId, conversationId, visitorMessageId } = request;
  const [record] = await getMessagesByIds(workspaceId, conversationId, [
    visitorMessageId,
  ]);
  const [message] = toMessages(record ? [record] : []);
  if (!message) return;
  await publishConversationEvent(conversationId, {
    type: "message.created",
    conversationId,
    message,
  });
}

/** Without a loaded turn, hands off so the visitor isn't left without a reply. */
async function handOffAfterLoadFailure(
  request: AgentTurnRequest,
  startedAt: number,
  error: string,
): Promise<void> {
  const { workspaceId, conversationId, visitorMessageId } = request;
  try {
    const messageIds = await applyAgentOutcome(
      workspaceId,
      conversationId,
      visitorMessageId,
      { kind: "handoff", reason: "low_confidence" },
    );
    if (!messageIds) return;
    await publishSavedChange({
      workspaceId,
      conversationId,
      messageIds,
      stateChanged: true,
    });
    await recordAgentTurn(workspaceId, {
      conversationId,
      messageId: visitorMessageId,
      replyMessageId: null,
      classification: "support_question",
      outcome: "failed",
      handoffReason: "low_confidence",
      chunkIds: [],
      scores: [],
      sourceIds: [],
      classifierModel: "none",
      model: null,
      tokensIn: 0,
      tokensOut: 0,
      latencyMs: performance.now() - startedAt,
      firstTokenMs: null,
      detail: null,
      requestId: null,
      error: `load: ${error}`,
    });
  } catch (handoffError) {
    console.error(
      JSON.stringify({
        event: "agent_turn_failed",
        stage: "load_handoff",
        conversationId,
        visitorMessageId,
        error: errorText(handoffError),
      }),
    );
  }
}

/**
 * Runs the agent for one visitor message (PRD Flow B). The RAG decides whether to
 * decline, chat, hand off or answer; this keeps the state, the live stream and the
 * usage count. Never throws; whatever fails, the visitor isn't left without a reply
 * or a handoff.
 */
export async function runAgentTurn(request: AgentTurnRequest): Promise<void> {
  const { workspaceId, conversationId, visitorMessageId } = request;
  const startedAt = performance.now();
  // Asked while the conversation loads: the visitor is waiting.
  const allowance = checkAiReplyAllowance(workspaceId);
  allowance.catch(() => undefined); // awaited, and handled, in `respond`
  let turn: AgentTurn | null = null;
  try {
    turn = await loadTurn(startedAt, request);
  } catch (error) {
    console.error(
      JSON.stringify({
        event: "agent_turn_failed",
        stage: "load",
        conversationId,
        visitorMessageId,
        error: errorText(error),
      }),
    );
    await handOffAfterLoadFailure(request, startedAt, errorText(error));
    return;
  }
  if (!turn) return;
  turn.mark("loaded");

  try {
    await respond(turn, allowance);
    if (turn.log.outcome !== "discarded" && turn.log.result) {
      const declined = turn.log.outcome === "declined";
      await setMessageClassification(workspaceId, visitorMessageId, {
        classification: turn.log.classification,
        declined,
      }).catch((error: unknown) => {
        turn?.log.errors.push(`classification write: ${errorText(error)}`);
      });
      if (declined) await publishVisitorMessage(request);
    }
  } catch (error) {
    turn.log.errors.push(errorText(error));
    console.error(
      JSON.stringify({
        event: "agent_turn_failed",
        stage: "respond",
        conversationId,
        visitorMessageId,
        classification: turn.log.classification,
        error: errorText(error),
      }),
    );
    try {
      await turn.handoff("low_confidence", "failed");
    } catch (handoffError) {
      turn.log.errors.push(`handoff: ${errorText(handoffError)}`);
    }
  } finally {
    await turn.finish();
  }
}
