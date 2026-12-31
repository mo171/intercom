import { useCallback, useSyncExternalStore } from "react";

const MOBILE_BREAKPOINT = 768;

/** Whether the window is narrower than `width` pixels. `false` on the server. */
export function useNarrowerThan(width: number): boolean {
  const query = `(max-width: ${width - 1}px)`;
  const subscribe = useCallback(
    (onChange: () => void) => {
      const mql = window.matchMedia(query);
      mql.addEventListener("change", onChange);
      return () => mql.removeEventListener("change", onChange);
    },
    [query],
  );
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(query).matches,
    () => false,
  );
}

export function useIsMobile() {
  return useNarrowerThan(MOBILE_BREAKPOINT);
}
