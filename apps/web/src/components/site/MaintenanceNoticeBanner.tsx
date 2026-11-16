import { useQuery } from "@tanstack/react-query";
import { CalendarClock, Wrench } from "lucide-react";
import { api } from "@/lib/api";

function formatWindow(value: string, timezone: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  try {
    return new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: timezone || "UTC",
    }).format(date);
  } catch {
    return date.toLocaleString();
  }
}

export function MaintenanceNoticeBanner() {
  const notices = useQuery({
    queryKey: ["public-maintenance-notices"],
    queryFn: ({ signal }) => api.listPublicMaintenanceNotices(signal),
    staleTime: 30_000,
    refetchInterval: 60_000,
    retry: 1,
  });

  if (!notices.data?.length) return null;

  return (
    <section aria-label="OneCore maintenance notices" className="border-b border-amber-500/40 bg-amber-50 text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
      <div className="container-page space-y-3 py-3">
        {notices.data.map((notice) => (
          <article key={notice.id} className="flex gap-3">
            <div className="mt-0.5 shrink-0"><Wrench className="size-5" aria-hidden="true"/></div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm font-semibold">{notice.title}</h2>
                <span className="rounded-full border border-current/25 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide">
                  {notice.status === "active" ? "Maintenance in progress" : "Scheduled maintenance"}
                </span>
              </div>
              {notice.description && <p className="mt-1 whitespace-pre-wrap text-sm">{notice.description}</p>}
              <p className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs opacity-80">
                <CalendarClock className="size-3.5" aria-hidden="true"/>
                <span>From {formatWindow(notice.starts_at, notice.timezone)}</span>
                <span aria-hidden="true">·</span>
                <span>Until {formatWindow(notice.ends_at, notice.timezone)}</span>
                {notice.services?.length > 0 && <><span aria-hidden="true">·</span><span>Affected services: {notice.services.join(", ")}</span></>}
              </p>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
