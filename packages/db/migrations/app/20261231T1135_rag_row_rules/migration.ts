#!/usr/bin/env -S node
import type { Contract as Start } from '../../snapshots/ec9702e25c0b6189b5a04462ee5fd32f76e4a6fd0a9c1f9f1577b347b9aa0848/contract';
import startContract from '../../snapshots/ec9702e25c0b6189b5a04462ee5fd32f76e4a6fd0a9c1f9f1577b347b9aa0848/contract.json' with { type: 'json' };
import type { Contract as End } from '../../snapshots/f319c9733f7d9cf01bc7b215586e6b3e12163fe3d05ccd1cca7cc249484b37bc/contract';
import endContract from '../../snapshots/f319c9733f7d9cf01bc7b215586e6b3e12163fe3d05ccd1cca7cc249484b37bc/contract.json' with { type: 'json' };
import { Migration, MigrationCLI } from '@prisma/orm-postgres/migration';

export default class M extends Migration<Start, End> {
  override readonly startContractJson = startContract;
  override readonly endContractJson = endContract;

  override get operations() {
    return [
      this.enableRowLevelSecurity({ schema: 'public', table: 'chunks' }),
      this.enableRowLevelSecurity({ schema: 'public', table: 'sources' }),
      this.createRlsPolicy({
        schema: 'public',
        table: 'chunks',
        policy: {
          naming: { kind: 'wire', prefix: 'rag_service_chunks', hash: '4607ad4e' },
          tableName: 'chunks',
          namespaceId: 'public',
          operation: 'all',
          roles: ['rag_service'],
          using:
            "workspace_id = (SELECT nullif(current_setting('app.workspace_id', true), '')::uuid)",
          withCheck:
            "workspace_id = (SELECT nullif(current_setting('app.workspace_id', true), '')::uuid)",
          permissive: true,
        },
      }),
      this.createRlsPolicy({
        schema: 'public',
        table: 'sources',
        policy: {
          naming: { kind: 'wire', prefix: 'rag_service_sources', hash: '4607ad4e' },
          tableName: 'sources',
          namespaceId: 'public',
          operation: 'all',
          roles: ['rag_service'],
          using:
            "workspace_id = (SELECT nullif(current_setting('app.workspace_id', true), '')::uuid)",
          withCheck:
            "workspace_id = (SELECT nullif(current_setting('app.workspace_id', true), '')::uuid)",
          permissive: true,
        },
      }),
    ];
  }
}

MigrationCLI.run(import.meta.url, M);
