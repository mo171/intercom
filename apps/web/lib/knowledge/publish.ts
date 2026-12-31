import "server-only";
import type { SourceRecord } from "@movindesk/db";
import type { Source } from "@movindesk/shared";
import { publishWorkspaceEvent } from "@/lib/realtime/publish";

export function toSource(record: SourceRecord): Source {
  return {
    id: record.id,
    kind: record.kind,
    name: record.name,
    status: record.status,
    error: record.error,
    size: record.size,
    chunkCount: record.chunkCount,
    notes: record.notes,
    createdAt: record.createdAt,
    updatedAt: record.updatedAt,
  };
}

export async function publishSourceUpdated(
  workspaceId: string,
  source: Source,
): Promise<void> {
  await publishWorkspaceEvent(workspaceId, { type: "source.updated", source });
}

export async function publishSourceDeleted(
  workspaceId: string,
  sourceId: string,
): Promise<void> {
  await publishWorkspaceEvent(workspaceId, {
    type: "source.deleted",
    sourceId,
  });
}
