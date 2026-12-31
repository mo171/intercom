#!/usr/bin/env -S node
import type { Contract as Start } from '../../snapshots/f319c9733f7d9cf01bc7b215586e6b3e12163fe3d05ccd1cca7cc249484b37bc/contract';
import startContract from '../../snapshots/f319c9733f7d9cf01bc7b215586e6b3e12163fe3d05ccd1cca7cc249484b37bc/contract.json' with { type: 'json' };
import type { Contract as End } from '../../snapshots/fc5bded428908e4d95c45710b73fe82df844683b96d5b7efc9f7eea78f52d35b/contract';
import endContract from '../../snapshots/fc5bded428908e4d95c45710b73fe82df844683b96d5b7efc9f7eea78f52d35b/contract.json' with { type: 'json' };
import { Migration, MigrationCLI, col, lit } from '@prisma/orm-postgres/migration';

export default class M extends Migration<Start, End> {
  override readonly startContractJson = startContract;
  override readonly endContractJson = endContract;

  override get operations() {
    return [
      this.addColumn({
        schema: 'public',
        table: 'agent_turns',
        column: col('detail', 'text', { codecRef: { codecId: 'pg/text@1' } }),
      }),
      this.addColumn({
        schema: 'public',
        table: 'agent_turns',
        column: col('request_id', 'text', { codecRef: { codecId: 'pg/text@1' } }),
      }),
      this.addColumn({
        schema: 'public',
        table: 'messages',
        column: col('citations', 'jsonb', { codecRef: { codecId: 'pg/jsonb@1' } }),
      }),
      this.addColumn({
        schema: 'public',
        table: 'workspaces',
        column: col('show_citations', 'bool', {
          notNull: true,
          default: lit(false),
          codecRef: { codecId: 'pg/bool@1' },
        }),
      }),
    ];
  }
}

MigrationCLI.run(import.meta.url, M);
