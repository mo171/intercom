import { randomUUID } from "node:crypto";
import { importJWK, SignJWT } from "jose";

const ISSUER = "movindesk";
const AUDIENCE = "rag";
const ALGORITHM = "EdDSA";

/** Checked once, when a request arrives: a longer answer isn't cut off. */
export const RAG_PASS_TTL_SECONDS = 60;

/** What a pass may be used for. A pass for one purpose is refused for the others. */
export type RagPassPurpose = "answer" | "suggest" | "ingest";

export type RagPassInput = {
  /** Only ever from the procedure context or a claimed source, never from client input. */
  workspaceId: string;
  purpose: RagPassPurpose;
  /** The groups whose documents may be searched. */
  groups?: readonly string[];
  /** Ties the RAG's log lines to the request they belong to. */
  requestId?: string;
};

type SigningKey = {
  id: string;
  key: Awaited<ReturnType<typeof importJWK>>;
};

let cached: { value: string; key: Promise<SigningKey> } | null = null;

async function readKey(value: string): Promise<SigningKey> {
  const [id, d, x, ...rest] = value.split(":");
  if (!id || !d || !x || rest.length > 0) {
    throw new Error("RAG_SIGNING_KEY must look like <id>:<private>:<public>.");
  }
  const jwk = { kty: "OKP", crv: "Ed25519", d, x };
  return { id, key: await importJWK(jwk, ALGORITHM) };
}

function signingKey(): Promise<SigningKey> {
  const value = process.env["RAG_SIGNING_KEY"];
  if (!value) throw new Error("RAG_SIGNING_KEY is not set.");
  if (cached?.value !== value) cached = { value, key: readKey(value) };
  return cached.key;
}

/**
 * A signed statement for the RAG service: "this request is for this workspace". The RAG only
 * holds the public key, so it can check a pass but never make one.
 */
export async function signRagPass({
  workspaceId,
  purpose,
  groups = ["everyone"],
  requestId = randomUUID(),
}: RagPassInput): Promise<string> {
  const { id, key } = await signingKey();
  return new SignJWT({ wid: workspaceId, purpose, groups: [...groups] })
    .setProtectedHeader({ alg: ALGORITHM, kid: id, typ: "JWT" })
    .setIssuer(ISSUER)
    .setAudience(AUDIENCE)
    .setJti(requestId)
    .setIssuedAt()
    .setExpirationTime(`${RAG_PASS_TTL_SECONDS}s`)
    .sign(key);
}
