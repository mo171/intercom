import * as z from "zod";

/** What the RAG sends. Unknown fields are ignored, so it can add some first. */

const outcomeSchema = z.enum(["answered", "small_talk", "declined", "handoff"]);
const reasonSchema = z.enum([
  "visitor_requested",
  "no_relevant_knowledge",
  "low_confidence",
  "ai_reply_limit",
]);

const passageSchema = z.object({
  number: z.number().int(),
  chunk_id: z.string().nullable(),
  source_id: z.string().nullable(),
  source: z.string(),
  section: z.string().nullable(),
  page: z.number().int().nullable(),
  relevance: z.number().nullable(),
});

const usageSchema = z.object({
  latency_ms: z.number(),
  first_text_ms: z.number().nullable(),
  model_calls: z.number().int(),
  input_tokens: z.number().int(),
  output_tokens: z.number().int(),
});

export const answerDoneSchema = z.object({
  outcome: outcomeSchema,
  reason: reasonSchema.nullable(),
  detail: z.string(),
  kind: z.enum([
    "support_question",
    "small_talk",
    "human_request",
    "off_topic",
  ]),
  text: z.string(),
  citations: z.array(
    z.object({
      number: z.number().int(),
      passage: z.number().int(),
      quote: z.string(),
    }),
  ),
  passages: z.array(passageSchema),
  searches: z.array(z.string()),
  model: z.string().nullable(),
  usage: usageSchema,
  request_id: z.string(),
});
export type RagAnswerDone = z.infer<typeof answerDoneSchema>;

export const answerEventSchema = z.discriminatedUnion("event", [
  z.object({
    event: z.literal("decision"),
    data: z.object({
      outcome: outcomeSchema,
      reason: reasonSchema.nullable(),
    }),
  }),
  z.object({ event: z.literal("text"), data: z.object({ text: z.string() }) }),
  z.object({ event: z.literal("done"), data: answerDoneSchema }),
]);
export type RagAnswerEvent = z.infer<typeof answerEventSchema>;

export const draftEventSchema = z.discriminatedUnion("event", [
  z.object({ event: z.literal("text"), data: z.object({ text: z.string() }) }),
  z.object({
    event: z.literal("done"),
    data: z.object({
      text: z.string(),
      model: z.string().nullable(),
      usage: usageSchema,
    }),
  }),
]);
export type RagDraftEvent = z.infer<typeof draftEventSchema>;

export const ingestResultSchema = z.object({
  /** `replaced`: a newer upload or a delete won, so this run saved nothing. */
  status: z.enum(["ready", "failed", "replaced"]),
  chunks: z.number().int(),
  embedded: z.number().int(),
  error: z.string().nullable(),
  retry: z.boolean(),
  notes: z.array(z.string()),
});
export type RagIngestResult = z.infer<typeof ingestResultSchema>;

export const errorSchema = z.object({
  code: z.string(),
  message: z.string(),
});
