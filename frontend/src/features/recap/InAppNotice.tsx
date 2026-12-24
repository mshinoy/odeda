import { useState } from "react";
import { Button } from "@/components/ui/button";
import { inAppBrowser } from "@/features/recap/inApp";

/** Says so plainly when the page is inside another app, and how to get out. */
export function InAppNotice() {
  const app = inAppBrowser(navigator.userAgent);
  const [copied, setCopied] = useState(false);
  if (!app) return null;
  const address = `${location.host}${location.pathname}`;
  return (
    <aside
      role="note"
      className="flex flex-col items-center gap-2 bg-[var(--make-run)] px-4 py-3 text-center text-sm text-black"
    >
      <p>
        <strong>{app}'s browser may not save your video.</strong> Open in Safari or Chrome from the
        ⋯ menu.
      </p>
      <div className="flex gap-2">
        {/Android/.test(navigator.userAgent) && (
          <Button asChild size="sm" variant="secondary">
            <a href={`intent://${address}#Intent;scheme=https;package=com.android.chrome;end`}>
              Open in Chrome
            </a>
          </Button>
        )}
        <Button
          size="sm"
          variant="secondary"
          onClick={() =>
            void navigator.clipboard?.writeText(`https://${address}`).then(() => setCopied(true))
          }
        >
          {copied ? "Link copied" : "Copy link"}
        </Button>
      </div>
    </aside>
  );
}
