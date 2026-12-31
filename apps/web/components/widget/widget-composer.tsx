"use client";

import { MESSAGE_MAX_LENGTH, messageBodySchema } from "@movindesk/shared";
import { ArrowUpIcon } from "lucide-react";
import { type FormEvent, type KeyboardEvent, useRef, useState } from "react";
import { cn } from "@/lib/utils";

export const WIDGET_MESSAGE_FIELD_ID = "widget-message";

export function WidgetComposer({
  onSend,
  onTyping,
}: {
  /** Resolves to `false` when the message wasn't sent, to put it back. */
  onSend?: (body: string) => Promise<boolean> | void;
  onTyping?: (typing: boolean) => void;
}) {
  const [body, setBody] = useState("");
  const [error, setError] = useState<string | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const tooLong = body.trim().length > MESSAGE_MAX_LENGTH;
  const canSend = body.trim().length > 0 && !tooLong;
  const shownError = tooLong
    ? messageBodySchema.safeParse(body).error?.issues[0]?.message
    : error;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (body.trim().length === 0) return;
    const parsed = messageBodySchema.safeParse(body);
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message ?? null);
      return;
    }
    onTyping?.(false);
    setBody("");
    setError(null);
    void Promise.resolve(onSend?.(parsed.data)).then((sent) => {
      if (sent === false) {
        setBody((current) => (current.trim() ? current : parsed.data));
      }
    });
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter also confirms a word in keyboards that compose them.
    if (
      event.key !== "Enter" ||
      event.shiftKey ||
      event.nativeEvent.isComposing
    )
      return;
    event.preventDefault();
    formRef.current?.requestSubmit();
  }

  return (
    <div className="flex flex-col gap-1.5">
      <form
        ref={formRef}
        onSubmit={submit}
        className={cn(
          "flex items-end gap-2 rounded-2xl border bg-background py-1.5 pr-1.5 pl-3.5 transition-[border-color,box-shadow] duration-150 focus-within:border-(--widget-accent)/50 focus-within:shadow-[0_0_0_3px_color-mix(in_oklch,var(--widget-accent)_14%,transparent)] dark:bg-input/30",
          shownError && "border-destructive focus-within:border-destructive",
        )}
      >
        <label htmlFor={WIDGET_MESSAGE_FIELD_ID} className="sr-only">
          Message
        </label>
        <textarea
          id={WIDGET_MESSAGE_FIELD_ID}
          rows={1}
          value={body}
          onChange={(event) => {
            setBody(event.target.value);
            setError(null);
            onTyping?.(event.target.value.trim().length > 0);
          }}
          onKeyDown={onKeyDown}
          onBlur={() => onTyping?.(false)}
          placeholder="Write a message…"
          autoComplete="off"
          enterKeyHint="send"
          aria-invalid={shownError ? true : undefined}
          aria-describedby={shownError ? "widget-message-error" : undefined}
          className="field-sizing-content max-h-32 min-h-8 min-w-0 flex-1 resize-none [scrollbar-width:thin] bg-transparent py-1 text-base/6 outline-none placeholder:text-muted-foreground sm:text-sm/6"
        />
        <button
          type="submit"
          aria-label="Send message"
          disabled={!canSend}
          className="flex size-8 shrink-0 items-center justify-center rounded-xl bg-(--widget-accent) text-(--widget-accent-foreground) transition-[opacity,scale] duration-150 ease-out outline-none focus-visible:ring-2 focus-visible:ring-(--widget-accent)/50 focus-visible:ring-offset-2 focus-visible:ring-offset-background active:scale-90 disabled:scale-90 disabled:opacity-35 motion-reduce:transition-none"
        >
          <ArrowUpIcon className="size-4" aria-hidden />
        </button>
      </form>
      {shownError ? (
        <p
          id="widget-message-error"
          role="alert"
          className="px-1 text-xs text-destructive"
        >
          {shownError}
        </p>
      ) : null}
    </div>
  );
}
