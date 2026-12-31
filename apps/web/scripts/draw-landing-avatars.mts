// Draws the landing page's avatars as small pictures: `pnpm avatars:landing` after
// changing a name or a color. As live drawings each one runs blur filters every time the
// browser paints it, and twenty of them on one screen left it blank on a fast scroll.
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { WIDGET_COLOR_HEX } from "@movindesk/shared";
import { resolveAvatarUrl } from "../lib/avatar";
import { visitorAvatarUrl } from "../lib/inbox/visitor-avatar";
import { generatedAgentAvatarUrl } from "../lib/widget/agent-avatar";
import { landingAvatar } from "../components/landing/avatars";
import {
  demoInbox,
  demoStore,
  team,
} from "../components/landing/story-content";

// Next.js already installs it for its own image optimizer.
const sharp = createRequire(
  createRequire(import.meta.url).resolve("next/package.json"),
)("sharp");

const drawings: [string, string][] = [
  ...Object.entries(WIDGET_COLOR_HEX).map(([name, hex]): [string, string] => [
    landingAvatar.agent(name),
    generatedAgentAvatarUrl(demoStore.agentName, hex),
  ]),
  ...[demoStore.visitorSeed, ...demoInbox.map((row) => row.seed)].map(
    (seed): [string, string] => [
      landingAvatar.visitor(seed),
      visitorAvatarUrl(seed),
    ],
  ),
  ...[demoStore.member, ...team.members.list.map((member) => member.name)].map(
    (name): [string, string] => [
      landingAvatar.member(name),
      resolveAvatarUrl({ name, avatarUrl: null }),
    ],
  ),
];

await mkdir("public/media/avatars", { recursive: true });
for (const [path, uri] of new Map(drawings)) {
  const svg = decodeURIComponent(uri.slice(uri.indexOf(",") + 1));
  const picture = await sharp(Buffer.from(svg), { density: 300 })
    .resize(96, 96)
    .webp({ quality: 88 })
    .toBuffer();
  await writeFile(`public${path}`, picture);
  console.log(path, picture.length);
}
