import type { Citation, WidgetColor, WidgetPosition } from "@movindesk/shared";

/** Everything the widget needs to render itself, resolved for display. */
export type WidgetAppearance = {
  agentEnabled: boolean;
  agentName: string;
  agentAvatarUrl: string;
  color: WidgetColor;
  position: WidgetPosition;
  greeting: string;
  suggestedQuestions: readonly string[];
};

export type WidgetMember = {
  name: string;
  avatarUrl: string;
};

export type WidgetMessage =
  | { id: string; author: "visitor" | "system"; body: string }
  | {
      id: string;
      author: "agent";
      body: string;
      /** Still streaming in; not saved yet. */
      streaming?: boolean;
      /** What the visitor may see of its sources. Empty when citations are off. */
      citations?: readonly Citation[];
    }
  | { id: string; author: "member"; body: string; member: WidgetMember };
