#!/usr/bin/env -S node
import type { Contract as Start } from '../../snapshots/7904bab7874dafef270fcace11827f3353473954f0c751a1c378f8162fb2ee47/contract';
import startContract from '../../snapshots/7904bab7874dafef270fcace11827f3353473954f0c751a1c378f8162fb2ee47/contract.json' with { type: 'json' };
import type { Contract as End } from '../../snapshots/ec9702e25c0b6189b5a04462ee5fd32f76e4a6fd0a9c1f9f1577b347b9aa0848/contract';
import endContract from '../../snapshots/ec9702e25c0b6189b5a04462ee5fd32f76e4a6fd0a9c1f9f1577b347b9aa0848/contract.json' with { type: 'json' };
import { Migration, MigrationCLI, col, lit, rawSql } from '@prisma/orm-postgres/migration';

export default class M extends Migration<Start, End> {
  override readonly startContractJson = startContract;
  override readonly endContractJson = endContract;

  override get operations() {
    return [
      this.addColumn({
        schema: 'public',
        table: 'chunks',
        column: col('access_group', 'text', {
          notNull: true,
          default: lit('everyone'),
          codecRef: { codecId: 'pg/text@1' },
        }),
      }),
      this.addColumn({
        schema: 'public',
        table: 'chunks',
        column: col('content_type', 'text', {
          notNull: true,
          default: lit('text'),
          codecRef: { codecId: 'pg/text@1' },
        }),
      }),
      this.addColumn({
        schema: 'public',
        table: 'chunks',
        column: col('flagged', 'text', { codecRef: { codecId: 'pg/text@1' } }),
      }),
      this.addColumn({
        schema: 'public',
        table: 'chunks',
        column: col('page', 'int4', { codecRef: { codecId: 'pg/int4@1' } }),
      }),
      this.addColumn({
        schema: 'public',
        table: 'chunks',
        column: col('section', 'text', { codecRef: { codecId: 'pg/text@1' } }),
      }),
      this.addColumn({
        schema: 'public',
        table: 'sources',
        column: col('access_group', 'text', {
          notNull: true,
          default: lit('everyone'),
          codecRef: { codecId: 'pg/text@1' },
        }),
      }),
      this.addColumn({
        schema: 'public',
        table: 'sources',
        column: col('index_version', 'text', { codecRef: { codecId: 'pg/text@1' } }),
      }),
      this.addColumn({
        schema: 'public',
        table: 'sources',
        column: col('notes', 'text[]', {
          notNull: true,
          default: lit([]),
          codecRef: { codecId: 'pg/text@1', many: true },
        }),
      }),
      this.addCheckConstraint({
        schema: 'public',
        table: 'sources',
        constraint: 'sources_notes_elem_not_null_f914e30f',
        expression: 'array_position("notes", NULL) IS NULL',
      }),
      rawSql({
        id: 'raw.public.chunks.search',
        label: 'Add the generated full-text column "search" to "chunks", with its index',
        operationClass: 'additive',
        target: { id: 'postgres' },
        precheck: [],
        execute: [
          {
            description: 'add the generated column: headings count more than the text',
            sql: `ALTER TABLE "public"."chunks" ADD COLUMN "search" tsvector GENERATED ALWAYS AS (
              setweight(to_tsvector('english', coalesce("section", '')), 'A') ||
              setweight(to_tsvector('english', "content"), 'B')
            ) STORED`,
          },
          {
            description: 'index the generated column',
            sql: `CREATE INDEX "chunks_search_idx" ON "public"."chunks" USING gin ("search")`,
          },
        ],
        postcheck: [
          {
            description: 'verify the index exists',
            sql: `SELECT to_regclass('"public"."chunks_search_idx"') IS NOT NULL AS "result"`,
          },
        ],
      }),
      // The role has no password and can't sign in until one is set outside the
      // migration, so no secret is ever in the repository.
      rawSql({
        id: 'raw.role.rag_service',
        label: 'Create the role "rag_service": chunks and sources, nothing else',
        operationClass: 'additive',
        target: { id: 'postgres' },
        precheck: [],
        execute: [
          {
            description: 'create the role',
            sql: `DO $$ BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_service') THEN
                CREATE ROLE "rag_service" NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
              END IF;
            END $$`,
          },
          {
            description: 'stop its slow or forgotten queries',
            sql: `ALTER ROLE "rag_service" SET statement_timeout = '30s'`,
          },
          {
            description: 'stop its forgotten transactions',
            sql: `ALTER ROLE "rag_service" SET idle_in_transaction_session_timeout = '30s'`,
          },
          {
            description: 'let it see the schema',
            sql: `GRANT USAGE ON SCHEMA "public" TO "rag_service"`,
          },
          {
            description: 'let it replace a source\'s chunks',
            sql: `GRANT SELECT, INSERT, DELETE ON "public"."chunks" TO "rag_service"`,
          },
          {
            description: 'let it read sources',
            sql: `GRANT SELECT ON "public"."sources" TO "rag_service"`,
          },
          {
            description: 'let it record how indexing went, and nothing else about a source',
            sql: `GRANT UPDATE ("status", "error", "size", "chunk_count", "ingested_etag", "index_version", "notes", "revision", "updated_at") ON "public"."sources" TO "rag_service"`,
          },
        ],
        postcheck: [
          {
            // Also run before the role exists, so it can't use has_table_privilege().
            description: 'verify it may read chunks and sources, and no other table',
            sql: `SELECT array_agg(DISTINCT "table_name"::text ORDER BY "table_name"::text) = ARRAY['chunks', 'sources'] AS "result" FROM information_schema.table_privileges WHERE "grantee" = 'rag_service' AND "privilege_type" = 'SELECT'`,
          },
        ],
      }),
    ];
  }
}

MigrationCLI.run(import.meta.url, M);
