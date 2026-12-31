import {
  claimSourceIngest,
  failSourceIngest,
  getSource,
  type SourceRecord,
} from "@movindesk/db";
import { indexSource, RagError, type RagIngestResult } from "@movindesk/rag";
import { logError, logInfo } from "./log";
import { publishSourceUpdated } from "./realtime";
import { regenerateSuggestedQuestions } from "./suggested-questions";

const UNREACHABLE =
  "We couldn't process this source right now. Upload or save it again in a minute.";
const RETRYING =
  "We couldn't process this source right now. We'll try again in a few minutes.";

/** `retry`: it failed for a passing reason, and the caller said it will try again. */
export type IngestResult = "done" | "retry";

/** The RAG can't write a reason when it can't be reached, so this does. */
async function recordUnreachable(
  workspaceId: string,
  sourceId: string,
  reason: string,
): Promise<void> {
  const claim = await claimSourceIngest(workspaceId, sourceId);
  if (!claim) return;
  await failSourceIngest(workspaceId, sourceId, claim.revision, reason);
}

/** Dashboards show "Processing" at once; the RAG saves that status a moment later. */
async function publishProcessing(
  workspaceId: string,
  source: SourceRecord,
): Promise<void> {
  await publishSourceUpdated(workspaceId, {
    ...source,
    status: "processing",
    error: null,
  });
}

/**
 * Has the RAG read, split and embed the source's current content and swap it in,
 * then tells the dashboards. Safe to run twice or concurrently: in the RAG, only
 * the run that claimed last writes.
 */
export async function ingestSource(
  workspaceId: string,
  sourceId: string,
  { willRetry = false }: { willRetry?: boolean } = {},
): Promise<IngestResult> {
  const fields = { workspaceId, sourceId };
  const before = await getSource(workspaceId, sourceId);
  if (!before) {
    logInfo("ingest.gone", fields);
    return "done";
  }
  await publishProcessing(workspaceId, before);

  const started = Date.now();
  let result: RagIngestResult | null = null;
  try {
    result = await indexSource(workspaceId, sourceId, { willRetry });
  } catch (error) {
    if (error instanceof RagError && error.code === "source_not_found") {
      logInfo("ingest.gone", fields);
      return "done";
    }
    logError("ingest.rag", fields, error);
    await recordUnreachable(
      workspaceId,
      sourceId,
      willRetry ? RETRYING : UNREACHABLE,
    );
  }

  const after = await getSource(workspaceId, sourceId);
  if (after) await publishSourceUpdated(workspaceId, after);
  logInfo("ingest.finished", {
    ...fields,
    status: result?.status ?? "unreachable",
    chunks: result?.chunks ?? null,
    embedded: result?.embedded ?? null,
    reason: result?.error ?? null,
    ms: Date.now() - started,
  });
  if (willRetry && (result === null || result.retry)) return "retry";

  await regenerateSuggestedQuestions(workspaceId);
  return "done";
}
