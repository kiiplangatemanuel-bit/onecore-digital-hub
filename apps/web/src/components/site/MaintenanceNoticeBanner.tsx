import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CalendarClock, ChevronDown, X } from "lucide-react";
import { api } from "@/lib/api";

const ACK_KEY = "onecore:maintenance-notice-acknowledged:v2";

function formatWindow(value: string, timezone: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  try {
    return new Intl.DateTimeFormat("en-KE", {
      month: "short", day: "numeric", year: "numeric",
      hour: "numeric", minute: "2-digit", hour12: true,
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

/** Published Superadmin maintenance notices are displayed as a site-wide announcement bar. */
export function MaintenanceNoticeBanner() {
  const [acknowledged, setAcknowledged] = useState<Set<string>>(() => new Set());
  const [storageReady, setStorageReady] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const notices = useQuery({
    queryKey: ["public-maintenance-notices"],
    queryFn: ({ signal }) => api.listPublicMaintenanceNotices(signal),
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
        && acknowledged.has(`${notice.id}:${notice.updated_at}`) === false;
    }),
    [notices.data, acknowledged, now],
  );

  function acknowledge(noticeKey: string) {
    const next = new Set(acknowledged);
    next.add(noticeKey);
    setAcknowledged(next);
    setExpanded(false);
    try {
      sessionStorage.setItem(ACK_KEY, JSON.stringify([...next]));
    } catch {
      // The notice remains dismissible for this mounted page if storage is unavailable.
    }
  }

  if (!storageReady) return null;
  const requestError = notices.isError && (
    <div className="fixed bottom-4 right-4 z-[100] flex max-w-sm items-center gap-3 rounded-lg border border-amber-500/40 bg-background p-3 text-sm text-foreground shadow-xl" role="status">
      <span className="min-w-0">OneCore service announcements could not be loaded.</span>
      <button type="button" onClick={() => void notices.refetch()} className="shrink-0 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground">
        Retry
      </button>
    </div>
  );
  if (visibleNotices.length === 0) return requestError || null;
  const notice = visibleNotices[0];
  const noticeKey = `${notice.id}:${notice.updated_at}`;
  const startsAt = new Date(notice.starts_at).getTime();
  const endsAt = new Date(notice.ends_at).getTime();
  const isInProgress = Number.isFinite(startsAt) && Number.isFinite(endsAt) && startsAt <= now && now < endsAt;
  const timezone = notice.timezone || "Africa/Nairobi";
  const services = notice.services?.length ? notice.services.join(", ") : "All Services";

  return (
    <>
      {requestError}
    <section aria-label="Scheduled maintenance announcement" className="relative z-30 w-full border-y border-amber-500/70 bg-[#ffe18a] text-slate-950 shadow-sm">
      <div className="mx-auto flex w-full max-w-[1600px] items-center gap-3 px-4 py-3 sm:gap-5 sm:px-6 lg:px-8">
        <div className="hidden shrink-0 border-r-2 border-amber-600/60 pr-5 sm:block">
          <AlertTriangle className="size-10 text-amber-950" strokeWidth={1.8} aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <AlertTriangle className="size-5 shrink-0 text-amber-950 sm:hidden" aria-hidden="true" />
            <h2 className="text-sm font-bold leading-5 sm:text-base">{notice.title || "Scheduled Maintenance"}</h2>
            {isInProgress && <span className="rounded-full bg-amber-950/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide">In progress</span>}
          </div>
          <p className="mt-0.5 text-xs leading-5 sm:text-sm">{notice.description || "We will be performing scheduled maintenance to improve system performance and reliability."}</p>
          <p className="mt-0.5 text-[11px] font-semibold leading-4 sm:text-xs">
            From: {formatWindow(notice.starts_at, timezone)} <span className="px-1">To:</span> {formatWindow(notice.ends_at, timezone)} (EAT) <span className="px-1">|</span> Affected Services: {services}
          </p>
          {expanded && (
            <div id={`maintenance-details-${notice.id}`} className="mt-3 flex flex-wrap items-start gap-x-8 gap-y-2 border-t border-amber-700/25 pt-3 text-xs">
              <p><span className="font-bold">Time zone:</span> {timezone}</p>
              <p><span className="font-bold">Status:</span> {isInProgress ? "Maintenance in progress" : "Scheduled"}</p>
              <p><span className="font-bold">Notice:</span> {notice.description || "Scheduled service maintenance."}</p>
            </div>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-2 sm:gap-4">
          <button type="button" aria-expanded={expanded} aria-controls={`maintenance-details-${notice.id}`} onClick={() => setExpanded(value => !value)} className="inline-flex min-h-9 items-center gap-1 rounded-lg border border-amber-800/60 px-3 py-2 text-xs font-bold transition-colors hover:bg-amber-100 sm:px-5 sm:text-sm">
            Learn More <ChevronDown className={`size-3.5 transition-transform ${expanded ? "rotate-180" : ""}`} />
          </button>
          <button type="button" aria-label="Dismiss maintenance announcement" onClick={() => acknowledge(noticeKey)} className="grid size-9 shrink-0 place-items-center rounded-md text-slate-950 transition-colors hover:bg-amber-900/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-900">
            <X className="size-5" />
          </button>
        </div>
      </div>
    </section>
    </>
  );
}
