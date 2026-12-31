import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The badge would sit on top of the chat bubble on the demo page. Errors still show.
  devIndicators: false,
  experimental: {
    // A dashboard section visited in the last minute opens at once. Its data stays live
    // through TanStack Query and the real-time events, not through the page.
    staleTimes: { dynamic: 60, static: 300 },
  },
  transpilePackages: [
    "@movindesk/shared",
    "@movindesk/db",
    "@movindesk/kinde",
    "@movindesk/rag",
  ],
  serverExternalPackages: ["@prisma/orm-postgres", "pg"],
  async headers() {
    return [
      {
        // The widget route sets its own frame-ancestors from the allowed domains (proxy.ts).
        source: "/((?!widget/).*)",
        headers: [
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
        ],
      },
      {
        // Versioned names (components/landing/background-video.tsx), so a repeat visit
        // plays the video from the browser's own disk.
        source: "/media/:file*",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=31536000, immutable",
          },
        ],
      },
      {
        // Customers paste a fixed URL, so updates must reach them quickly.
        source: "/embed.js",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=300, stale-while-revalidate=86400",
          },
        ],
      },
    ];
  },
};

export default nextConfig;
