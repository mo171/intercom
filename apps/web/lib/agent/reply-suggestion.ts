import "server-only";
import { getWidgetSettings, listConversationHistory } from "@movindesk/db";
import { streamDraft } from "@movindesk/rag";
import {
  AGENT_HISTORY_MESSAGES,
  defaultAgentName,
  type ReplySuggestionEvent,
} from "@movindesk/shared";
import { toRagHistory } from "./rag-history";

const SUGGESTION_TIMEOUT_MS = 60_000;

export type ReplySuggestionRequest = {
  workspaceId: string;
  conversationId: string;
};

/**
 * Streams a reply suggestion for the conversation's latest visitor message.
 * `done` is sent only for a finished, non-empty draft. Every suggestion is logged
 * with its outcome, model, tokens, and latency.
 */
export async function* streamReplySuggestion(
  request: ReplySuggestionRequest,
  signal?: AbortSignal,
): AsyncGenerator<ReplySuggestionEvent, void> {
  const { workspaceId, conversationId } = request;
  const startedAt = performance.now();
  // Closing the stream stops the RAG's model call too.
  const controller = new AbortController();
  const signals = [
    controller.signal,
    AbortSignal.timeout(SUGGESTION_TIMEOUT_MS),
    ...(signal ? [signal] : []),
  ];
  let summary = "";
  let failure: string | null = "The member cancelled the draft";
  try {
    const [settings, history] = await Promise.all([
      getWidgetSettings(workspaceId),
      listConversationHistory(
        workspaceId,
        conversationId,
        AGENT_HISTORY_MESSAGES,
      ),
    ]);
    if (!settings) throw new Error(`Workspace ${workspaceId} has no settings`);
    const question = history.findLast(
      (message) => message.author === "visitor",
    );
    if (!question) {
      throw new Error("The conversation has no visitor message to reply to");
    }
    for await (const { event, data } of streamDraft({
      workspaceId,
      requestId: crypto.randomUUID(),
      message: question.body,
      history: toRagHistory(history.filter((m) => m.id !== question.id)),
      agentName: settings.agentName ?? defaultAgentName(settings.workspaceName),
      businessName: settings.workspaceName,
      signal: AbortSignal.any(signals),
    })) {
      if (event === "text") {
        yield { type: "delta", text: data.text };
      } else {
        summary = ` model=${data.model} tokensIn=${data.usage.input_tokens} tokensOut=${data.usage.output_tokens}`;
        failure = null;
        yield { type: "done", body: data.text };
      }
    }
  } catch (error) {
    failure = error instanceof Error ? error.message : String(error);
    throw error;
  } finally {
    controller.abort();
    console.info(
      `[suggestion] conversation=${conversationId.slice(-8)} outcome=${failure ? "failed" : "succeeded"}${summary} totalMs=${Math.round(performance.now() - startedAt)}${failure ? ` error=${JSON.stringify(failure)}` : ""}`,
    );
  }
}
