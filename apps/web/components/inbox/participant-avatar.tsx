"use client";

import type { MessageMember } from "@movindesk/shared";
import { useSuspenseQuery } from "@tanstack/react-query";
import { widgetAccent } from "@/components/widget/widget-theme";
import { AvatarPicture } from "@/components/avatar-picture";
import { Avatar } from "@/components/ui/avatar";
import { visitorAvatarUrl } from "@/lib/inbox/visitor-avatar";
import { orpc } from "@/lib/orpc/client";
import { generatedAgentAvatarUrl } from "@/lib/widget/agent-avatar";

type Size = "sm" | "default" | "lg";

export function useCurrentMember() {
  return useSuspenseQuery(orpc.member.getCurrent.queryOptions()).data.member;
}

/**
 * The agent as the widget shows it. Read from `member.getCurrent`, since only
 * `widget:manage` may read the widget settings; saving them refreshes it.
 */
export function useAgent(): { name: string; avatarUrl: string } {
  const { agent, accentColor } = useSuspenseQuery(
    orpc.member.getCurrent.queryOptions(),
  ).data.workspace;
  return {
    name: agent.name,
    avatarUrl:
      agent.avatarUrl ??
      generatedAgentAvatarUrl(agent.name, widgetAccent(accentColor).background),
  };
}

function initialsOf(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word.charAt(0))
    .join("")
    .toUpperCase();
}

export function VisitorAvatar({
  visitorId,
  size = "default",
  className,
}: {
  visitorId: string;
  size?: Size;
  className?: string;
}) {
  return (
    <Avatar size={size} className={className}>
      <AvatarPicture src={visitorAvatarUrl(visitorId)} initials="V" />
    </Avatar>
  );
}

export function AgentAvatar({ size = "default" }: { size?: Size }) {
  const agent = useAgent();
  return (
    <Avatar size={size}>
      <AvatarPicture
        src={agent.avatarUrl}
        alt={agent.name}
        initials={initialsOf(agent.name)}
      />
    </Avatar>
  );
}

export function MemberAvatar({
  member,
  size = "default",
}: {
  member: MessageMember;
  size?: Size;
}) {
  return (
    <Avatar size={size}>
      <AvatarPicture
        src={member.avatarUrl}
        alt={member.name}
        initials={initialsOf(member.name)}
      />
    </Avatar>
  );
}
