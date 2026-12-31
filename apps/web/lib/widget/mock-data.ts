import type { WidgetMessage } from "@/components/widget/types";

// Sample conversations for the settings preview. Nothing here is persisted.

export const mockPreviewConversation: readonly WidgetMessage[] = [
  {
    id: "preview-visitor-1",
    author: "visitor",
    body: "Do you ship to Canada?",
  },
  {
    id: "preview-agent-1",
    author: "agent",
    body: "Yes, we ship to Canada. Orders usually arrive within 5 to 8 business days, and you'll get a tracking link by email once it's on its way.",
  },
];

export const mockPreviewCitedConversation: readonly WidgetMessage[] = [
  {
    id: "preview-visitor-1",
    author: "visitor",
    body: "Do you ship to Canada?",
  },
  {
    id: "preview-agent-cited",
    author: "agent",
    body: "Yes, we ship to Canada. Orders usually arrive within 5 to 8 business days [1]. You'll get a tracking link by email once it's on its way [2].",
    citations: [
      {
        number: 1,
        source: "shipping_policy.pdf",
        section: "International orders",
        page: 2,
        quote: "Orders to Canada arrive within 5 to 8 business days.",
      },
      {
        number: 2,
        source: "shipping_policy.pdf",
        section: "Tracking",
        page: 3,
        quote: "We email a tracking link as soon as the order leaves.",
      },
    ],
  },
];

export const mockPreviewAgentOffConversation: readonly WidgetMessage[] = [
  {
    id: "preview-visitor-1",
    author: "visitor",
    body: "Do you ship to Canada?",
  },
  {
    id: "preview-system-1",
    author: "system",
    body: "You'll be connected to a person shortly. It can take a little while, so please hang on.",
  },
];
