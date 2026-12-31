import { LogoMark } from "@/components/brand/logo-mark";
import { Spinner } from "@/components/ui/spinner";
import { cn } from "@/lib/utils";

/** Waits a moment, so something that loads quickly never shows it. */
export const LATE =
  "animate-fade-in [animation-delay:160ms] motion-reduce:animate-none";

/** A spinner in the middle of whatever is loading. */
export function LoadingArea({
  label,
  className,
}: {
  /** What is loading, in a few words. */
  label: string;
  className?: string;
}) {
  return (
    <div
      aria-busy
      className={cn(
        "flex flex-1 flex-col items-center justify-center gap-3 p-6 text-sm text-muted-foreground",
        LATE,
        className,
      )}
    >
      <Spinner aria-hidden className="size-5" />
      <p role="status">{label}</p>
    </div>
  );
}

/** The whole window while the app opens. */
export function LoadingScreen() {
  return (
    <div
      aria-busy
      className="flex min-h-svh flex-1 flex-col items-center justify-center gap-5 bg-sidebar"
    >
      <LogoMark className={cn("size-10 [--logo-dots:var(--sidebar)]", LATE)} />
      <div className={LATE}>
        <Spinner className="size-5 text-muted-foreground" />
      </div>
    </div>
  );
}
