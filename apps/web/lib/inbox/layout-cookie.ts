import * as z from "zod";

export const INBOX_LAYOUT_COOKIE = "inbox_pane_widths";

const width = z.number().int().min(0).max(1000);

/** The side panes' widths in pixels. The conversation takes whatever is left. */
const panesSchema = z.object({
  list: width,
  /** 0 while hidden. */
  details: width,
});
export type InboxPanes = z.infer<typeof panesSchema>;

const DEFAULT_PANES: InboxPanes = { list: 300, details: 264 };

export function formatInboxPanes(panes: InboxPanes): string {
  return encodeURIComponent(JSON.stringify(panes));
}

/** The saved widths, or the defaults when the cookie is missing or unreadable. */
export function parseInboxPanes(value: string | undefined): InboxPanes {
  if (!value) return DEFAULT_PANES;
  try {
    const parsed = panesSchema.safeParse(JSON.parse(decodeURIComponent(value)));
    return parsed.success ? parsed.data : DEFAULT_PANES;
  } catch {
    return DEFAULT_PANES;
  }
}
