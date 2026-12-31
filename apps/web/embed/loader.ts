import {
  EMBED_MOBILE_MAX_WIDTH,
  type EmbedLayoutMessage,
  type EmbedViewportMessage,
  isEmbedLayoutMessage,
} from "../lib/widget/embed-protocol";

// `currentScript` is only set while the script first runs.
const script = document.currentScript;

const FRAME_ATTRIBUTE = "data-movindesk-widget";
const COLLAPSED_SIZE = 84;
const OPEN_WIDTH = 448;
const OPEN_HEIGHT = 740;

type Styles = Record<string, string>;

function setStyles(element: HTMLElement, styles: Styles) {
  for (const [name, value] of Object.entries(styles)) {
    // `important` so the customer's own CSS for iframes can't resize the widget.
    element.style.setProperty(name, value, "important");
  }
}

function isMobile(): boolean {
  return window.innerWidth <= EMBED_MOBILE_MAX_WIDTH;
}

function mount(appOrigin: string, workspaceId: string) {
  const iframe = document.createElement("iframe");
  iframe.setAttribute(FRAME_ATTRIBUTE, "");
  iframe.title = "Chat";
  // Lets the widget see the full page URL (visitor details), not just the origin.
  iframe.referrerPolicy = "no-referrer-when-downgrade";
  iframe.src = `${appOrigin}/widget/${encodeURIComponent(workspaceId)}?host=${encodeURIComponent(location.hostname)}`;
  setStyles(iframe, {
    position: "fixed",
    "z-index": "2147483000",
    border: "0",
    margin: "0",
    padding: "0",
    background: "transparent",
    // A color scheme that differs from the widget document's makes the iframe opaque.
    "color-scheme": "light",
    "max-width": "none",
    "max-height": "none",
    "min-width": "0",
    "min-height": "0",
    top: "auto",
    bottom: "0",
    left: "auto",
    right: "0",
    width: "0",
    height: "0",
    visibility: "hidden",
  });

  let layout: EmbedLayoutMessage | null = null;
  let lastMobile: boolean | null = null;
  let savedOverflow: { html: string; body: string } | null = null;

  function lockScroll() {
    if (savedOverflow) return;
    savedOverflow = {
      html: document.documentElement.style.overflow,
      body: document.body.style.overflow,
    };
    document.documentElement.style.overflow = "hidden";
    document.body.style.overflow = "hidden";
  }

  function unlockScroll() {
    if (!savedOverflow) return;
    document.documentElement.style.overflow = savedOverflow.html;
    document.body.style.overflow = savedOverflow.body;
    savedOverflow = null;
  }

  function postViewport() {
    const mobile = isMobile();
    if (mobile === lastMobile) return;
    lastMobile = mobile;
    const message: EmbedViewportMessage = {
      type: "movindesk:viewport",
      mobile,
    };
    iframe.contentWindow?.postMessage(message, appOrigin);
  }

  /**
   * The iframe always has its open size, and while the chat is closed everything but
   * the launcher's corner is clipped away, which also lets clicks through. Resizing it
   * instead would make the launcher jump and cut off the window's opening.
   */
  function placeFrame(position: EmbedLayoutMessage["position"], open: boolean) {
    const side = position === "bottom-left" ? "left" : "right";
    const cut = `calc(100% - ${COLLAPSED_SIZE}px)`;
    const corner =
      side === "right"
        ? `inset(${cut} 0 0 ${cut})`
        : `inset(${cut} ${cut} 0 0)`;
    setStyles(iframe, {
      visibility: "visible",
      top: "auto",
      bottom: "0",
      [side]: "0",
      [side === "left" ? "right" : "left"]: "auto",
      width: isMobile() ? "100vw" : `min(${OPEN_WIDTH}px, 100vw)`,
      height: isMobile() ? "100dvh" : `min(${OPEN_HEIGHT}px, 100dvh)`,
      "clip-path": open ? "none" : corner,
    });
  }

  function applyLayout() {
    if (!layout) return;

    switch (layout.state) {
      case "hidden":
        unlockScroll();
        setStyles(iframe, { visibility: "hidden", width: "0", height: "0" });
        return;
      case "collapsed":
        unlockScroll();
        placeFrame(layout.position, false);
        return;
      case "open":
        if (isMobile()) lockScroll();
        else unlockScroll();
        placeFrame(layout.position, true);
        return;
      default: {
        const unhandled: never = layout.state;
        throw new Error(`Unhandled layout: ${String(unhandled)}`);
      }
    }
  }

  window.addEventListener("message", (event) => {
    if (event.origin !== appOrigin || event.source !== iframe.contentWindow) {
      return;
    }
    if (!isEmbedLayoutMessage(event.data)) return;
    layout = event.data;
    postViewport();
    applyLayout();
  });

  window.addEventListener("resize", () => {
    if (!layout) return;
    postViewport();
    applyLayout();
  });

  // The customer's own page comes first.
  const load = () => {
    if (document.querySelector(`iframe[${FRAME_ATTRIBUTE}]`)) return;
    document.body.appendChild(iframe);
  };
  if (typeof window.requestIdleCallback === "function") {
    window.requestIdleCallback(load, { timeout: 2000 });
  } else {
    setTimeout(load, 200);
  }
}

function init() {
  if (!(script instanceof HTMLScriptElement) || !script.src) return;
  if (document.querySelector(`iframe[${FRAME_ATTRIBUTE}]`)) return;
  const workspaceId = script.dataset.workspace;
  if (!workspaceId) {
    console.warn("MovinDesk: add data-workspace to the embed script.");
    return;
  }
  const appOrigin = new URL(script.src).origin;

  if (document.body) {
    mount(appOrigin, workspaceId);
  } else {
    document.addEventListener(
      "DOMContentLoaded",
      () => {
        if (!document.querySelector(`iframe[${FRAME_ATTRIBUTE}]`)) {
          mount(appOrigin, workspaceId);
        }
      },
      { once: true },
    );
  }
}

init();
