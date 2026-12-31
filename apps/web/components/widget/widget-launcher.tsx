import { ChevronDownIcon } from "lucide-react";
import type { ComponentProps } from "react";
import { LogoMark } from "@/components/brand/logo-mark";
import { Spinner } from "@/components/ui/spinner";
import { cn } from "@/lib/utils";

function openLabel(unread: number): string {
  if (unread === 0) return "Open chat";
  return unread === 1
    ? "Open chat, 1 new reply"
    : `Open chat, ${unread} new replies`;
}

/** Both icons stay in place and turn past each other. */
const ICON =
  "absolute inset-0 grid place-items-center transition-[opacity,scale,rotate] duration-200 ease-out-expo motion-reduce:transition-none";

/** The round bubble that opens the widget. Its icon is fixed (PRD D-9). */
export function WidgetLauncher({
  open,
  loading = false,
  unread = 0,
  onToggle,
  className,
  ...props
}: {
  open: boolean;
  /** Clicked before the chat had finished loading. */
  loading?: boolean;
  /** Replies that arrived while the widget was closed. */
  unread?: number;
  onToggle?: () => void;
} & Omit<ComponentProps<"button">, "children">) {
  const showUnread = !open && unread > 0;
  return (
    <button
      {...props}
      type="button"
      onClick={onToggle}
      aria-label={open ? "Close chat" : openLabel(unread)}
      aria-expanded={open}
      className={cn(
        "relative size-12 shrink-0 rounded-full bg-(--widget-accent) text-(--widget-accent-foreground) shadow-[0_1px_4px_rgb(9_14_21/0.16),0_4px_16px_rgb(9_14_21/0.18)] transition-[scale,opacity,visibility] duration-200 ease-out-expo outline-none hover:scale-[1.06] focus-visible:ring-4 focus-visible:ring-(--widget-accent)/35 active:scale-[0.94] motion-reduce:transition-none",
        className,
      )}
    >
      <span
        aria-hidden
        className={cn(ICON, open && "scale-50 rotate-45 opacity-0")}
      >
        <LogoMark className="size-6.5 [--logo-dots:var(--widget-accent)]" />
      </span>
      <span
        aria-hidden
        className={cn(ICON, !open && "scale-50 -rotate-60 opacity-0")}
      >
        {loading ? (
          <Spinner className="size-5" />
        ) : (
          <ChevronDownIcon className="size-6" />
        )}
      </span>
      <span
        aria-hidden
        className={cn(
          "absolute -top-1 -right-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-[#e5323b] px-1 text-[11px] font-semibold text-white tabular-nums ring-2 ring-white transition-[opacity,scale] duration-200 ease-out-expo motion-reduce:transition-none",
          !showUnread && "scale-0 opacity-0",
        )}
      >
        {unread > 9 ? "9+" : Math.max(unread, 1)}
      </span>
    </button>
  );
}
