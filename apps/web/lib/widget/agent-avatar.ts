import { Avatar, Style } from "@dicebear/core";
import glass from "@dicebear/styles/glass.json";

// Glass orbs rather than the faces used for members (lib/avatar.ts), so
// visitors can tell the agent apart from a person joining the conversation.
const agentStyle = new Style(glass);

/** Every agent message asks for the same one, on every render. */
const drawn = new Map<string, string>();
const MAX_DRAWN = 100;

export function generatedAgentAvatarUrl(
  agentName: string,
  accentHex: string,
): string {
  const seed = agentName.trim().toLowerCase();
  const key = `${accentHex}:${seed}`;
  const known = drawn.get(key);
  if (known) return known;
  if (drawn.size >= MAX_DRAWN) drawn.clear();
  const url = new Avatar(agentStyle, {
    seed,
    backgroundColor: accentHex,
  }).toDataUri();
  drawn.set(key, url);
  return url;
}
