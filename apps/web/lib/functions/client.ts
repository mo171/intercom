import "server-only";
import {
  FUNCTION_ROUTES,
  type SuggestedQuestionsRequest,
  type TextIngestRequest,
  type TriggerEnvelope,
} from "@movindesk/shared";

const FUNCTION_TIMEOUT_MS = 10_000;

/** Calls a route of the `jobs` Neon Function. Never throws; `false` on any failure. */
async function callFunction(
  route: (typeof FUNCTION_ROUTES)[
    "ingestText" | "suggestedQuestions" | "sourceUploadedTrigger"],
  body: TextIngestRequest | SuggestedQuestionsRequest | TriggerEnvelope,
  timeoutMs = FUNCTION_TIMEOUT_MS,
): Promise<boolean> {
  const baseUrl = process.env["FUNCTIONS_URL"];
  const secret = process.env["FUNCTIONS_SECRET"];
  if (!baseUrl || !secret) {
    console.error(
      `Can't call ${route}: FUNCTIONS_URL or FUNCTIONS_SECRET is unset`,
    );
    return false;
  }
  try {
    const response = await fetch(`${baseUrl.replace(/\/$/, "")}${route}`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${secret}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (response.ok) return true;
    console.error(`Function call ${route} failed with ${response.status}`);
  } catch (error) {
    console.error(
      `Function call ${route} failed:`,
      error instanceof Error ? error.message : error,
    );
  }
  return false;
}

export function requestTextIngest(
  workspaceId: string,
  sourceId: string,
): Promise<boolean> {
  return callFunction(FUNCTION_ROUTES.ingestText, { workspaceId, sourceId });
}

export function requestSuggestedQuestions(
  workspaceId: string,
): Promise<boolean> {
  return callFunction(FUNCTION_ROUTES.suggestedQuestions, { workspaceId });
}

/**
 * Whether the `jobs` function runs on this computer. Neon's storage trigger can't
 * reach it there, so the web app sends the "file uploaded" event itself.
 */
export function jobsRunLocally(): boolean {
  const url = process.env["FUNCTIONS_URL"];
  return url !== undefined && URL.canParse(url)
    ? ["localhost", "127.0.0.1"].includes(new URL(url).hostname)
    : false;
}

const LOCAL_INGEST_TIMEOUT_MS = 15 * 60_000;

/** The event Neon would send when a file lands in the uploads bucket. */
export function sendUploadedEvent(storageKey: string): Promise<boolean> {
  return callFunction(
    FUNCTION_ROUTES.sourceUploadedTrigger,
    {
      version: 1,
      invocation_id: `local-${crypto.randomUUID()}`,
      trigger: {
        type: "storage_object_created",
        id: "local",
        name: "source-uploaded",
      },
      data: {
        bucket_name: process.env["STORAGE_UPLOADS_BUCKET"] ?? "uploads",
        object_key: storageKey,
      },
      // Nobody delivers it again here, so this is the last try.
      previous_attempts: [],
      previous_attempts_omitted: 99,
    },
    LOCAL_INGEST_TIMEOUT_MS,
  );
}
