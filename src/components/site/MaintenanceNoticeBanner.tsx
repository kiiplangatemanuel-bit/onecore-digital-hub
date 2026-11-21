import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CalendarClock, Wrench } from "lucide-react";
import { api } from "@/lib/api";

const ACK_KEY = "onecore:maintenance-notice-acknowledged:v2";

function formatWindow(value: string, timezone: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  try {
    return new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: timezone || "Africa/Nairobi",
    }).format(date);
  } catch {
    return date.toLocaleString();
  }
}

function readAcknowledgements(): Set<string> {
  try {
    const value = sessionStorage.getItem(ACK_KEY);
    const parsed: unknown = value ? JSON.parse(value) : [];
    return new Set(Array.isArray(parsed) ? parsed.filter((key): key is string => typeof key === "string") : []);
  } catch {
    return new Set();
  }
}

export function MaintenanceNoticeBanner() {
  const [acknowledged, setAcknowledged] = useState<Set<string>>(() => new Set());
  const [storageReady, setStorageReady] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const notices = useQuery({
    queryKey: ["public-maintenance-notices"],
    queryFn: ({ signal }) => api.listPublicMaintenanceNotices(signal),
    // Refresh on every page mount and continue polling while backgrounded,
    // so Superadmin publications reach users without a manual reload.
    staleTime: 0,
    refetchInterval: 15_000,
    refetchIntervalInBackground: true,
    retry: 2,
    refetchOnMount: "always",
    refetchOnWindowFocus: true,
  });

  useEffect(() => {
    setAcknowledged(readAcknowledgements());
    setStorageReady(true);
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 15_000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (notices.error) console.error("OneCore maintenance notices request failed", notices.error);
  }, [notices.error]);

  const visibleNotices = useMemo(
    () => (notices.data ?? []).filter((notice) => {
      const startsAt = Date.parse(notice.starts_at);
      const endsAt = Date.parse(notice.ends_at);
      return (notice.status === "active" || startsAt <= now)
        && endsAt > now
        && !acknowledged.has(`${notice.id}:${notice.updated_at}`);
    }),
    [notices.data, acknowledged, now],
  );

  function acknowledge(noticeKey: string) {
    const next = new Set(acknowledged);
    next.add(noticeKey);
    setAcknowledged(next);
    try {
      sessionStorage.setItem(ACK_KEY, JSON.stringify([...next]));
    } catch {
      // Acknowledgement still works for the current mounted page if storage is unavailable.
    }
  }

  if (!storageReady) return null;
  const requestError = notices.isError && (
    <div className="fixed bottom-4 right-4 z-[110] flex max-w-sm items-center gap-3 rounded-lg border border-amber-500/40 bg-background p-3 text-sm text-foreground shadow-xl" role="status">
      <span className="min-w-0">OneCore service announcements could not be loaded.</span>
      <button type="button" onClick={() => void notices.refetch()} className="shrink-0 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground">
        Retry
      </button>
    </div>
  );
  if (visibleNotices.length === 0) return requestError || null;
  const notice = visibleNotices[0];
  const startsAt = Date.parse(notice.starts_at);
  const endsAt = Date.parse(notice.ends_at);
  const isInProgress = startsAt <= now && now < endsAt;

  return (
    <>
      {requestError}
      <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/60 p-4" role="presentation">
        <section
          role="dialog"
          aria-modal="true"
          aria-labelledby={`maintenance-title-${notice.id}`}
          aria-describedby={`maintenance-description-${notice.id}`}
          className="w-full max-w-lg rounded-xl border border-amber-500/40 bg-background p-5 text-foreground shadow-2xl sm:p-6"
        >
          <div className="flex items-start gap-3">
            <div className="mt-0.5 rounded-full bg-amber-500/15 p-2 text-amber-700 dark:text-amber-300">
              <Wrench className="size-5" aria-hidden="true" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold uppercase tracking-wider text-amber-700 dark:text-amber-300">OneCore service announcement</p>
              <h2 id={`maintenance-title-${notice.id}`} className="mt-1 text-lg font-semibold">{notice.title}</h2>
            </div>
            <span className="shrink-0 rounded-full bg-amber-500/15 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-amber-800 dark:text-amber-200">
              {isInProgress ? "In progress" : "Scheduled"}
            </span>
          </div>
          <p id={`maintenance-description-${notice.id}`} className="mt-4 whitespace-pre-wrap text-sm leading-6 text-muted-foreground">
            {notice.description || "OneCore has scheduled a maintenance window."}
          </p>
          <div className="mt-4 rounded-lg bg-muted/60 p-3 text-xs text-muted-foreground">
            <p className="flex items-center gap-2 font-medium text-foreground"><CalendarClock className="size-4" /> Maintenance schedule ({notice.timezone || "Africa/Nairobi"})</p>
            <p className="mt-2">Starts: {formatWindow(notice.starts_at, notice.timezone)}</p>
            <p className="mt-1">Ends: {formatWindow(notice.ends_at, notice.timezone)}</p>
            {notice.services?.length > 0 && <p className="mt-2">Affected services: {notice.services.join(", ")}</p>}
          </div>
          <p className="mt-4 text-sm font-medium text-emerald-700 dark:text-emerald-400">
            This is an announcement only. You can continue using OneCore services normally.
          </p>
          <button
            type="button"
            onClick={() => acknowledge(`${notice.id}:${notice.updated_at}`)}
            className="mt-5 inline-flex min-h-11 w-full items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            OK, Continue
          </button>
        </section>
      </div>
    </>
  );
}
