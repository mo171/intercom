"use client";

import { useState } from "react";
import { LogoMark } from "@/components/brand/logo-mark";
import { Spinner } from "@/components/ui/spinner";

const CURTAIN_ID = "page-curtain";
/** On a very slow line the video's first frame, already on the page, has to do. */
const MAX_WAIT_MS = 5000;

// Runs while the HTML is still being read, long before React starts, so the page shows
// the moment it's complete. If it never runs, the animation in globals.css lifts it.
const LIFT_WHEN_READY = `(function(){var d=document,c=d.getElementById("${CURTAIN_ID}");if(!c)return;
function lift(){c.dataset.lifted=""}
function start(){var v=d.querySelector("video[data-background]"),s=v&&v.lastElementChild;
var frame=new Promise(function(ok){if(!v||v.error||v.readyState>1)return ok();v.addEventListener("loadeddata",ok,{once:true});if(s)s.addEventListener("error",ok,{once:true})});
Promise.all([frame,d.fonts.ready]).then(function(){requestAnimationFrame(lift)})}
setTimeout(lift,${MAX_WAIT_MS});
if(d.readyState==="loading")d.addEventListener("DOMContentLoaded",start);else start()})()`;

/**
 * Covers the page until its video, fonts and header are there, then fades once.
 * Only when a visit starts here: coming from another page, all of it is loaded.
 */
export function PageCurtain() {
  const [visitStartsHere] = useState(
    () =>
      typeof document === "undefined" ||
      document.getElementById(CURTAIN_ID) !== null,
  );
  if (!visitStartsHere) return null;
  return (
    <>
      <div
        id={CURTAIN_ID}
        aria-hidden
        className="page-curtain"
        suppressHydrationWarning
      >
        <div className="page-curtain-loader">
          <LogoMark className="size-12 text-white [--logo-dots:#000]" />
          <Spinner className="size-5 text-white/60" />
        </div>
      </div>
      <script dangerouslySetInnerHTML={{ __html: LIFT_WHEN_READY }} />
    </>
  );
}
