import { Avatar, Style } from "@dicebear/core";
import thumbs from "@dicebear/styles/thumbs.json";

// Visitors are anonymous, so each one gets a generated avatar seeded by its id.
// A different style from the agent's and the members', so the three read apart.
const visitorStyle = new Style(thumbs);

/** Drawing one is slow, and lists ask for the same ones on every render. */
const drawn = new Map<string, string>();
const MAX_DRAWN = 500;

export function visitorAvatarUrl(visitorId: string): string {
  const known = drawn.get(visitorId);
  if (known) return known;
  if (drawn.size >= MAX_DRAWN) drawn.clear();
  const url = new Avatar(visitorStyle, { seed: visitorId }).toDataUri();
  drawn.set(visitorId, url);
  return url;
}
