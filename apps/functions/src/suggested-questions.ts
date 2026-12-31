import {
  hasKnowledge,
  knowledgeFingerprint,
  setSuggestedQuestions,
} from "@movindesk/db";
import { suggestQuestions } from "@movindesk/rag";
import { SUGGESTED_QUESTIONS_MAX } from "@movindesk/shared";
import { logInfo } from "./log";
import { publishWorkspaceEvent } from "./realtime";

async function publishKnowledge(
  workspaceId: string,
  suggestedQuestions: string[],
): Promise<void> {
  await publishWorkspaceEvent(workspaceId, {
    type: "knowledge.updated",
    suggestedQuestions,
    hasKnowledge: await hasKnowledge(workspaceId),
  });
}

/**
 * Regenerates the workspace's suggested questions (PRD AI-10). Writes only if
 * the knowledge base didn't change meanwhile; the newer change regenerates.
 */
export async function regenerateSuggestedQuestions(
  workspaceId: string,
): Promise<void> {
  const fingerprint = await knowledgeFingerprint(workspaceId);
  if (fingerprint === "") {
    await setSuggestedQuestions(workspaceId, []);
    await publishKnowledge(workspaceId, []);
    logInfo("suggested_questions.cleared", { workspaceId });
    return;
  }

  const started = Date.now();
  const questions = (await suggestQuestions(workspaceId)).slice(
    0,
    SUGGESTED_QUESTIONS_MAX,
  );
  if ((await knowledgeFingerprint(workspaceId)) !== fingerprint) {
    logInfo("suggested_questions.stale", { workspaceId });
    return;
  }
  await setSuggestedQuestions(workspaceId, questions);
  await publishKnowledge(workspaceId, questions);
  logInfo("suggested_questions.updated", {
    workspaceId,
    count: questions.length,
    ms: Date.now() - started,
  });
}
