import { useState } from "react";
import { ArrowUpRight, MessageCircle, X } from "lucide-react";

/**
 * Lightweight public-site entry point for OneCore's shared AI capability.
 * Intentionally has no workspace API client, auth token, or tenant context.
 * Public answers must be connected only to a separately governed public
 * knowledge endpoint; this launcher never exposes authenticated AI routes.
 */
export function PublicAiLauncher() {
  const [open, setOpen] = useState(false);

  return (
    <div className="pointer-events-none fixed bottom-[max(1rem,env(safe-area-inset-bottom))] left-4 z-30 flex flex-col items-start gap-3 sm:left-6">
      {open && (
        <section
          id="public-ai-panel"
          aria-label="OneCore public AI assistant"
          className="pointer-events-auto w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-xl border bg-background text-foreground shadow-2xl"
        >
          <div className="flex items-start justify-between gap-3 border-b p-4">
            <div>
              <p className="text-sm font-semibold">OneCore AI</p>
              <p className="mt-1 text-xs text-muted-foreground">Public website assistant</p>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close OneCore AI assistant"
              className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <X className="size-4" />
            </button>
          </div>
          <div className="space-y-3 p-4">
            <p className="text-sm leading-relaxed">
              Explore OneCore services, platform capabilities and public resources.
            </p>
            <p className="text-xs text-muted-foreground">
              This public entry point is limited to public information. Sign in to use
              organisation-specific tools and data.
            </p>
            <nav aria-label="Public OneCore resources" className="grid gap-2">
              <a
                href="/solutions"
                className="flex items-center justify-between rounded-lg border px-3 py-2.5 text-sm hover:bg-muted"
              >
                Explore solutions <ArrowUpRight className="size-4" />
              </a>
              <a
                href="/docs"
                className="flex items-center justify-between rounded-lg border px-3 py-2.5 text-sm hover:bg-muted"
              >
                Read documentation <ArrowUpRight className="size-4" />
              </a>
              <a
                href="/support"
                className="flex items-center justify-between rounded-lg border px-3 py-2.5 text-sm hover:bg-muted"
              >
                Contact support <ArrowUpRight className="size-4" />
              </a>
            </nav>
          </div>
        </section>
      )}
      <button
        type="button"
        aria-controls="public-ai-panel"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className="pointer-events-auto inline-flex min-h-11 items-center gap-2 rounded-full border border-primary/20 bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground shadow-lg transition-transform hover:-translate-y-0.5 hover:shadow-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
      >
        {open ? <X className="size-4" /> : <MessageCircle className="size-4" />}
        <span>{open ? "Close" : "Ask OneCore AI"}</span>
      </button>
    </div>
  );
}
