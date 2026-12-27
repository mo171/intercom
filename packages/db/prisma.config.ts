import { config as loadEnv } from "dotenv";
import { defineConfig as ormConfig } from "@prisma/orm-postgres/config";
import { definePrismaConfig } from "prisma/config";

// The web app's env file is the single source, so migrations and the app share a branch.
loadEnv({ path: "../../apps/web/.env.local", quiet: true });

const connection = process.env["DATABASE_URL_UNPOOLED"];

export default definePrismaConfig({
  parent: false,
  orm: ormConfig({
    contract: "./src/prisma/contract.prisma",
    migrations: { dir: "./migrations" },
    ...(connection ? { db: { connection } } : {}),
  }),
  skills: {
    check: false,
  },
});
