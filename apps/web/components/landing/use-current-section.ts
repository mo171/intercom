import { useEffect, useState } from "react";

/** Id of the first screen, where the nav shows "Home". */
export const FIRST_SCREEN_ID = "top";

/**
 * The id of the section in the middle of the screen, or null between the
 * sections it watches, and whether the first screen has scrolled away.
 */
export function useCurrentSection(ids: readonly string[]): {
  current: string | null;
  past: boolean;
} {
  const [current, setCurrent] = useState<string | null>(FIRST_SCREEN_ID);
  const [past, setPast] = useState(false);

  useEffect(() => {
    const visible = new Set<string>();
    const middle = new IntersectionObserver(
      (entries) => {
        for (const { target, isIntersecting } of entries) {
          if (isIntersecting) visible.add(target.id);
          else visible.delete(target.id);
        }
        setCurrent(ids.find((id) => visible.has(id)) ?? null);
      },
      { rootMargin: "-50% 0px -50% 0px" },
    );
    // The header is about 48px tall and sits up to 28px from the top.
    const underHeader = new IntersectionObserver(
      ([entry]) => setPast(!entry?.isIntersecting),
      { rootMargin: "-48px 0px 0px 0px" },
    );
    for (const id of ids) {
      const section = document.getElementById(id);
      if (!section) continue;
      middle.observe(section);
      if (id === FIRST_SCREEN_ID) underHeader.observe(section);
    }
    return () => {
      middle.disconnect();
      underHeader.disconnect();
    };
  }, [ids]);

  return { current, past };
}
