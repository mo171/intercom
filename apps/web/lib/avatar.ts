import "server-only";
import type { MemberRecord } from "@movindesk/db";
import { Avatar, Style } from "@dicebear/core";
import notionistsNeutral from "@dicebear/styles/notionists-neutral.json";

const generatedStyle = new Style(notionistsNeutral);

/** Kinde's stand-in for people without a photo: an invisible picture. */
function isBlankGravatar(url: string): boolean {
  return (
    URL.canParse(url) &&
    new URL(url).hostname.endsWith("gravatar.com") &&
    new URL(url).searchParams.get("d") === "blank"
  );
}

// Uploaded photos (avatarKey) take precedence once account settings exist.
export function resolveAvatarUrl(
  member: Pick<MemberRecord, "name" | "avatarUrl">,
): string {
  if (member.avatarUrl && !isBlankGravatar(member.avatarUrl)) {
    return member.avatarUrl;
  }
  return new Avatar(generatedStyle, { seed: member.name }).toDataUri();
}
