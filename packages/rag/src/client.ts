import type * as z from "zod";
import {
  answerEventSchema,
  draftEventSchema,
  errorSchema,
  ingestResultSchema,
  type RagAnswerEvent,
  type RagDraftEvent,
  type RagIngestResult,
} from "./events";
import { signRagPass, type RagPassPurpose } from "./pass";

/** The RAG refused the request, failed, or can't be reached. */
export class RagError extends Error {
  constructor(
    readonly code: string,
    message: string,
  ) {
    super(`RAG ${code}: ${message}`);
    this.name = "RagError";
  }
}

export type RagMessage = { sender: "visitor" | "agent" | "team"; text: string };

type Conversation = {
  /** Only ever from the procedure context, never from client input. */
  workspaceId: string;
  requestId: string;
  message: string;
  /** Oldest first, without `message`. */
  history: readonly RagMessage[];
  agentName: string;
  businessName: string;
  signal?: AbortSignal;
};

/** Chats and files are two services, so a heavy file can't slow a chat. */
function serviceUrl(service: "answer" | "ingest"): string {
  const name = service === "answer" ? "RAG_URL" : "RAG_INGEST_URL";
  const url = process.env[name] ?? process.env["RAG_URL"];
  if (!url) throw new RagError("not_configured", `${name} is not set`);
  return url.replace(/\/$/, "");
}

async function post(
  service: "answer" | "ingest",
  path: string,
  purpose: RagPassPurpose,
  request: { workspaceId: string; requestId?: string; signal?: AbortSignal },
  body?: Record<string, unknown>,
): Promise<Response> {
  const pass = await signRagPass({
    workspaceId: request.workspaceId,
    purpose,
    ...(request.requestId ? { requestId: request.requestId } : {}),
  });
  let response: Response;
  try {
    response = await fetch(`${serviceUrl(service)}${path}`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${pass}`,
        "Content-Type": "application/json",
      },
      ...(body ? { body: JSON.stringify(body) } : {}),
      ...(request.signal ? { signal: request.signal } : {}),
    });
  } catch (error) {
    if (request.signal?.aborted) throw error;
    throw new RagError(
      "unreachable",
      error instanceof Error ? error.message : String(error),
    );
  }
  if (response.ok) return response;
  const parsed = errorSchema.safeParse(
    await response
      .json()
      .then((json: unknown) => (json as { error?: unknown }).error)
      .catch(() => null),
  );
  throw parsed.success
    ? new RagError(parsed.data.code, parsed.data.message)
    : new RagError("bad_response", `status ${response.status}`);
}

/** The events of an SSE body, each checked. An `error` event throws. */
async function* readEvents<T>(
  response: Response,
  schema: z.ZodType<T>,
): AsyncGenerator<T, void> {
  if (!response.body) throw new RagError("bad_response", "empty stream");
  const decoder = new TextDecoder();
  let buffer = "";
  const reader = response.body.getReader();
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) return;
    buffer += decoder.decode(value, { stream: true });
    let end: number;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const event = /^event: (.+)$/m.exec(block)?.[1];
      const data = /^data: (.+)$/m.exec(block)?.[1];
      if (!event || !data) continue;
      const parsed: unknown = JSON.parse(data);
      if (event === "error") {
        const problem = errorSchema.parse(parsed);
        throw new RagError(problem.code, problem.message);
      }
      yield schema.parse({ event, data: parsed });
    }
    }
  } finally {
    // Also when the caller stops early: the RAG then stops its model calls
    await reader.cancel().catch(() => undefined);
  }
}

function conversationBody(input: Conversation) {
  return {
    message: input.message,
    history: input.history,
    agent_name: input.agentName,
    business_name: input.businessName,
  };
}

/**
 * The agent's reaction to one visitor message. `done` has the last word: it can say
 * `handoff` after text was sent, and then that text must be taken back. A stream that
 * ends without `done` throws.
 */
export async function* streamAnswer(
  input: Conversation & {
    /** False when the plan's AI replies are used up: questions then hand off. */
    canAnswer: boolean;
    /** Put [1] markers in the text. */
    citations: boolean;
  },
): AsyncGenerator<RagAnswerEvent, void> {
  const response = await post("answer", "/v1/answer", "answer", input, {
    ...conversationBody(input),
    can_answer: input.canAnswer,
    citations: input.citations,
  });
  for await (const event of readEvents(response, answerEventSchema)) {
    yield event;
    if (event.event === "done") return;
  }
  throw new RagError("incomplete", "the stream ended without a result");
}

/** A draft for a team member. Private to them: never published to a room. */
export async function* streamDraft(
  input: Conversation,
): AsyncGenerator<RagDraftEvent, void> {
  const response = await post(
    "answer",
    "/v1/suggest",
    "suggest",
    input,
    conversationBody(input),
  );
  for await (const event of readEvents(response, draftEventSchema)) {
    yield event;
    if (event.event === "done") return;
  }
  throw new RagError("incomplete", "the stream ended without a draft");
}

/** Reads and indexes one source. Resolves when the work is done, which can take minutes. */
export async function indexSource(
  workspaceId: string,
  sourceId: string,
  { willRetry }: { willRetry: boolean },
): Promise<RagIngestResult> {
  const response = await post(
    "ingest",
    "/v1/ingest",
    "ingest",
    { workspaceId },
    { source_id: sourceId, will_retry: willRetry },
  );
  return ingestResultSchema.parse(await response.json());
}

/** Up to four questions the workspace's documents answer. */
export async function suggestQuestions(workspaceId: string): Promise<string[]> {
  const response = await post(
    "ingest",
    "/v1/suggested-questions",
    "ingest",
    { workspaceId },
  );
  const body = (await response.json()) as { questions?: unknown };
  return Array.isArray(body.questions)
    ? body.questions.filter((q): q is string => typeof q === "string")
    : [];
}

const WAKE_EVERY_MS = 60_000;
let lastWake = 0;

/** Starts a sleeping service before the visitor has finished typing. Never throws. */
export async function wakeRag(): Promise<void> {
  if (Date.now() - lastWake < WAKE_EVERY_MS) return;
  lastWake = Date.now();
  await fetch(`${serviceUrl("answer")}/health`, {
    signal: AbortSignal.timeout(20_000),
  }).catch(() => undefined);
}
