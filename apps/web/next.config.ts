import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  transpilePackages: ["@movindesk/shared", "@movindesk/db"],
  serverExternalPackages: ["@prisma/orm-postgres", "pg"],
};

export default nextConfig;
