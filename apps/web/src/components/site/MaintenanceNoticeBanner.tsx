import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Wrench } from "lucide-react";
import { api, getAccessToken, type MaintenanceNoticeAcknowledgement } from "@/lib/api";

const ACK_KEY = "onecore:maintenance-notice-acknowledged:v3";
const acknowledgementQueryKey = (userId: number) => ["maintenance-notice-acknowledgements", userId];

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

function readAcknowledgements(): Map<number, string> {
  try {
    const stored = window.sessionStorage.getItem(ACK_KEY);
    const parsed: unknown = stored ? JSON.parse(stored) : {};
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return new Map();
    const validEntries = Object.entries(parsed).filter(
      (entry): entry is [string, string] => /^\d+$/.test(entry[0]) && typeof entry[1] === "string",
    );
    return new Map(validEntries.map(([id, version]) => [Number(id), version]));
  } catch (error) {
    console.error("OneCore maintenance notice acknowledgements could not be read", error);
    return new Map();
  }
}

export function MaintenanceNoticeBanner() {
  const [token, setToken] = useState(getAccessToken);
  const [guestAcknowledgements, setGuestAcknowledgements] = useState<Map<number, string>>(
    () => new Map(),
  );
  const [optimisticAcknowledgements, setOptimisticAcknowledgements] = useState<Set<string>>(
    () => new Set(),
  );
  const [storageReady, setStorageReady] = useState(false);
  const [acknowledgementError, setAcknowledgementError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const observedToken = useRef(token);
  const queryClient = useQueryClient();
  const user = useQuery({
    queryKey: ["current-user"],
    queryFn: api.me,
    enabled: !!token,
    retry: false,
    staleTime: 30_000,
  });
  const userId = user.data?.id;
  const acknowledgements = useQuery({
    queryKey: userId ? acknowledgementQueryKey(userId) : ["maintenance-notice-acknowledgements"],
    queryFn: api.listMyMaintenanceNoticeAcknowledgements,
    enabled: !!token && !!userId,
    retry: false,
    staleTime: 15_000,
  });
  const notices = useQuery({
    queryKey: ["public-maintenance-notices"],
    queryFn: ({ signal }) => api.listPublicMaintenanceNotices(signal),
    staleTime: 15_000,
    refetchInterval: 3_000,
    retry: 2,
    refetchOnWindowFocus: true,
  });

  useEffect(() => {
    const updateToken = () => {
      const nextToken = getAccessToken();
      if (nextToken !== observedToken.current) {
        observedToken.current = nextToken;
        void queryClient.removeQueries({ queryKey: ["current-user"] });
        void queryClient.removeQueries({ queryKey: ["maintenance-notice-acknowledgements"] });
        setOptimisticAcknowledgements(new Set());
      }
      setToken(nextToken);
    };
    updateToken();
    window.addEventListener("onecore:auth-changed", updateToken);
    return () => window.removeEventListener("onecore:auth-changed", updateToken);
  }, [queryClient]);

  useEffect(() => {
    setGuestAcknowledgements(readAcknowledgements());
    setStorageReady(true);
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 15_000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (notices.error) console.error("OneCore maintenance notices request failed", notices.error);
  }, [notices.error]);

  useEffect(() => {
    if (acknowledgements.error) {
      console.error(
        "OneCore maintenance notice acknowledgements could not be loaded",
        acknowledgements.error,
      );
    }
  }, [acknowledgements.error]);

  const acknowledgedVersions = useMemo(
    () => new Map((acknowledgements.data ?? []).map((item) => [item.notice_id, item.version])),
    [acknowledgements.data],
  );
  const visibleNotices = useMemo(
    () =>
      (notices.data ?? []).filter((notice) => {
        const startsAt = Date.parse(notice.starts_at);
        const endsAt = Date.parse(notice.ends_at);
        const savedVersion = userId
          ? acknowledgedVersions.get(notice.id)
          : guestAcknowledgements.get(notice.id);
        return (
          notice.status === "active" && startsAt <= now &&
          endsAt > now &&
          savedVersion !== notice.version &&
          !optimisticAcknowledgements.has(`${notice.id}:${notice.version}`)
        );
      }),
    [
      notices.data,
      now,
      userId,
      acknowledgedVersions,
      guestAcknowledgements,
      optimisticAcknowledgements,
    ],
  );

  async function acknowledge(noticeId: number, version: string) {
    const key = `${noticeId}:${version}`;
    setAcknowledgementError(null);
    setOptimisticAcknowledgements((previous) => new Set(previous).add(key));

    if (!userId) {
      const next = new Map(readAcknowledgements());
      next.set(noticeId, version);
      try {
        window.sessionStorage.setItem(ACK_KEY, JSON.stringify(Object.fromEntries(next)));
        setGuestAcknowledgements(next);
      } catch (error) {
        console.error("OneCore maintenance notice acknowledgement could not be saved", error);
        setAcknowledgementError("This browser could not save your acknowledgement.");
      }
      return;
    }

    try {
      await api.acknowledgeMaintenanceNotice(noticeId, version);
      const queryKey = acknowledgementQueryKey(userId);
      const existing = queryClient.getQueryData<MaintenanceNoticeAcknowledgement[]>(queryKey) ?? [];
      queryClient.setQueryData(queryKey, [
        ...existing.filter((item) => item.notice_id !== noticeId),
        { notice_id: noticeId, version },
      ]);
    } catch (error) {
      console.error("OneCore maintenance notice acknowledgement could not be saved", error);
      setOptimisticAcknowledgements((previous) => {
        const next = new Set(previous);
        next.delete(key);
        return next;
      });
      setAcknowledgementError("Your acknowledgement could not be saved. Please try again.");
    }
  }

  if (
    !storageReady ||
    notices.isPending ||
    (token && !user.isFetched) ||
    (userId && !acknowledgements.isFetched)
  )
    return null;
  if (visibleNotices.length === 0) {
    if (acknowledgementError) {
      return (
        <p role="alert" className="border-b bg-muted/50 px-4 py-2 text-xs text-destructive">
          {acknowledgementError}
        </p>
      );
    }
    return notices.isError ? (
      <div
        role="status"
        className="flex items-center justify-between gap-3 border-b bg-muted/50 px-4 py-2 text-xs text-muted-foreground"
      >
        <span>OneCore service announcements could not be loaded.</span>
        <button
          type="button"
          onClick={() => void notices.refetch()}
          className="shrink-0 font-semibold text-foreground underline underline-offset-2"
        >
          Retry
        </button>
      </div>
    ) : null;
  }

  const notice = visibleNotices[0];
  const timezone = notice.timezone || "Africa/Nairobi";
  const startsAt = Date.parse(notice.starts_at);
  const endsAt = Date.parse(notice.ends_at);
  const isInProgress = startsAt <= now && now < endsAt;

  return (
    <div className="pointer-events-none fixed inset-x-3 bottom-4 z-[60] mx-auto w-auto max-w-xl sm:inset-x-auto sm:right-6 sm:w-[min(92vw,34rem)]">
    <section
      aria-label="Scheduled maintenance announcement"
      className="pointer-events-auto w-full rounded-xl border border-amber-500/60 bg-amber-50 text-slate-950 shadow-2xl ring-1 ring-black/5"
    >
      <div className="flex w-full items-start gap-2 px-3 py-2 sm:items-center">
        <span className="mt-0.5 grid size-9 shrink-0 place-items-center rounded-full bg-amber-100 text-amber-900 sm:mt-0">
          <Wrench className="size-4" aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <h2 className="text-sm font-semibold leading-5">
              {notice.title || "Scheduled maintenance"}
            </h2>
            <span className="rounded-full bg-amber-200/70 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide">
              {isInProgress ? "In progress" : "Scheduled"}
            </span>
          </div>
          <p className="mt-0.5 whitespace-pre-wrap text-xs leading-5 text-slate-700 sm:text-sm">
            {notice.description ||
              "OneCore has scheduled a maintenance window. Services remain available unless noted."}
          </p>
          <p className="mt-1 flex items-center gap-1.5 text-[11px] leading-4 text-slate-600">
            <CalendarClock className="size-3.5 shrink-0" aria-hidden="true" />
            {formatWindow(notice.starts_at, timezone)} – {formatWindow(notice.ends_at, timezone)} (
            {timezone})
            {notice.services.length > 0 && (
              <span className="hidden sm:inline"> · Affected: {notice.services.join(", ")}</span>
            )}
          </p>
          {acknowledgementError && (
            <p role="alert" className="mt-1 text-xs font-medium text-red-800">
              {acknowledgementError}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={() => void acknowledge(notice.id, notice.version)}
          className="min-h-9 shrink-0 rounded-md bg-amber-900 px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-amber-950 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-900 focus-visible:ring-offset-2 sm:px-4 sm:text-sm"
        >
          OK, Understood
        </button>
      </div>
    </section>
    </div>
  );
}
