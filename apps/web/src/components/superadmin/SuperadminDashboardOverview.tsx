import type { ReactNode } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Building2,
  CheckCircle2,
  CircleHelp,
  Layers3,
  Package,
  ShieldCheck,
  Users,
} from "lucide-react";

type ActivityItem = {
  id?: number;
  action?: string;
  resource_type?: string;
  actor?: string;
  created_at?: string;
};
type Service = { service?: string; status?: string; detail?: string };
type Adoption = {
  module_key?: string;
  name?: string;
  enabled_organizations?: number;
  eligible_organizations?: number;
  percentage?: number;
};
type Overview = {
  users?: number;
  active_users?: number;
  inactive_users?: number;
  organizations?: number;
  active_organizations?: number;
  memberships?: number;
  enabled_modules?: number;
  total_modules?: number;
  total_products?: number;
  recent_audit_events?: number;
  registration_trend?: Array<{ date?: string; users?: number; organizations?: number }>;
  recent_activity?: ActivityItem[];
  system_services?: Service[];
  module_adoption?: Adoption[];
  open_incidents?: number;
  critical_open_incidents?: number;
  pending_subscription_payments?: number;
  active_subscriptions?: number;
  open_support_tickets?: number;
  security_events_last_7_days?: number;
};

const number = (value: unknown) =>
  typeof value === "number" ? value.toLocaleString() : "—";
const dateTime = (value?: string) => {
  if (!value) return "Time unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Time unavailable"
    : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
};
const label = (value?: string) => {
  const action = value ?? "unknown";
  const known: Record<string, string> = {
    "auth.session.refreshed": "User session refreshed",
    "auth.session.created": "User signed in",
    "auth.session.logged_out": "User signed out",
    "account.mfa.challenge_succeeded": "Multi-factor authentication verified",
    "account.mfa.challenge_issued": "Multi-factor authentication challenge issued",
    "account.mfa.challenge_failed": "Multi-factor authentication failed",
  };
  if (known[action]) return known[action];
  return action.replace(/[._-]+/g, " ").replace(/\\s+/g, " ").trim()
    .replace(/\\b\\w/g, (letter) => letter.toUpperCase()) || "Unspecified activity";
};

function StatCard({
  title,
  value,
  hint,
  icon: Icon,
  tone = "blue",
}: {
  title: string;
  value: unknown;
  hint: string;
  icon: typeof Users;
  tone?: "blue" | "violet" | "cyan" | "amber";
}) {
  const tones = {
    blue: "bg-blue-50 text-blue-700 ring-blue-100",
    violet: "bg-violet-50 text-violet-700 ring-violet-100",
    cyan: "bg-cyan-50 text-cyan-700 ring-cyan-100",
    amber: "bg-amber-50 text-amber-700 ring-amber-100",
  };
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium text-slate-500">{title}</p>
          <p className="mt-2 text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl">{number(value)}</p>
        </div>
        <span className={`grid size-10 shrink-0 place-items-center rounded-xl ring-1 ${tones[tone]}`}>
          <Icon className="size-5" aria-hidden="true" />
        </span>
      </div>
      <p className="mt-3 text-[11px] text-slate-500">{hint}</p>
    </article>
  );
}

function Panel({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
      <div className="mb-4">
        <h3 className="text-sm font-bold text-slate-900">{title}</h3>
        {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
      </div>
      {children}
    </section>
  );
}

export function SuperadminDashboardOverview({ data }: { data: Overview }) {
  const trend = data.registration_trend ?? [];
  const maxTrend = Math.max(1, ...trend.map((item) => (item.users ?? 0) + (item.organizations ?? 0)));
  const services = data.system_services ?? [];
  const activities = data.recent_activity ?? [];
  const modules = (data.module_adoption ?? []).slice(0, 8);
  const healthy = services.filter((service) => service.status === "healthy").length;
  const unknown = services.filter((service) => service.status === "unknown").length;

  return (
    <div className="space-y-5">
      <section className="overflow-hidden rounded-2xl bg-gradient-to-br from-[#10264b] via-[#173b70] to-[#1266a4] p-5 text-white shadow-lg sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <p className="text-[11px] font-semibold uppercase tracking-[.18em] text-blue-200">Platform workspace</p>
            <h2 className="mt-2 text-2xl font-bold tracking-tight sm:text-3xl">Your platform at a glance</h2>
            <p className="mt-2 text-sm leading-6 text-blue-100">
              Live operational visibility across users, organizations, products, security and platform services.
            </p>
          </div>
          <div className="rounded-xl border border-white/15 bg-white/10 px-3 py-2 text-xs font-semibold text-blue-50 backdrop-blur">
            <span className="mr-2 inline-block size-2 rounded-full bg-emerald-400" />
            Privileged workspace
          </div>
        </div>
        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            ["Active users", number(data.active_users)],
            ["Organizations", number(data.organizations)],
            ["Enabled modules", `${number(data.enabled_modules)} / ${number(data.total_modules)}`],
            ["Products", number(data.total_products)],
          ].map(([title, value]) => (
            <div key={title} className="rounded-xl border border-white/10 bg-white/10 p-3">
              <p className="text-[11px] text-blue-100">{title}</p>
              <p className="mt-1 text-xl font-bold tabular-nums">{value}</p>
            </div>
          ))}
        </div>
      </section>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Registered users" value={data.users} hint={`${number(data.inactive_users)} inactive accounts`} icon={Users} />
        <StatCard title="Active organizations" value={data.active_organizations} hint={`${number(data.memberships)} active memberships`} icon={Building2} tone="violet" />
        <StatCard title="Platform modules" value={data.enabled_modules} hint={`${number(data.total_modules)} modules available`} icon={Layers3} tone="cyan" />
        <StatCard title="Audit events in range" value={data.recent_audit_events} hint={`${number(data.security_events_last_7_days)} security events in 7 days`} icon={ShieldCheck} tone="amber" />
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.35fr_1fr]">
        <Panel title="Registration activity" subtitle="Daily user and organization registrations returned by the platform API">
          {trend.length ? (
            <div className="space-y-3">
              <div className="flex h-36 items-end gap-2 border-b border-slate-100 pb-2">
                {trend.map((item) => {
                  const users = item.users ?? 0;
                  const orgs = item.organizations ?? 0;
                  const total = users + orgs;
                  return (
                    <div key={item.date} className="flex h-full min-w-0 flex-1 flex-col justify-end gap-1">
                      <div className="flex h-full items-end justify-center gap-1">
                        <div title={`${users} users`} className="w-2.5 rounded-t bg-blue-600 sm:w-4" style={{ height: `${Math.max(users ? 7 : 0, (users / maxTrend) * 100)}%` }} />
                        <div title={`${orgs} organizations`} className="w-2.5 rounded-t bg-cyan-400 sm:w-4" style={{ height: `${Math.max(orgs ? 7 : 0, (orgs / maxTrend) * 100)}%` }} />
                      </div>
                      <span className="truncate text-center text-[9px] text-slate-400">{item.date?.slice(5) ?? "—"}</span>
                      <span className="text-center text-[10px] font-semibold text-slate-600">{total}</span>
                    </div>
                  );
                })}
              </div>
              <div className="flex gap-4 text-[11px] text-slate-500">
                <span><i className="mr-1.5 inline-block size-2 rounded-sm bg-blue-600" />Users</span>
                <span><i className="mr-1.5 inline-block size-2 rounded-sm bg-cyan-400" />Organizations</span>
              </div>
            </div>
          ) : <p className="py-8 text-center text-xs text-slate-500">No registration trend data is available.</p>}
        </Panel>

        <Panel title="System health" subtitle="Health checks reported by connected platform services">
          <div className="mb-4 flex items-center gap-3 rounded-xl bg-slate-50 p-3">
            <span className="grid size-10 place-items-center rounded-xl bg-emerald-100 text-emerald-700"><Activity className="size-5" /></span>
            <div>
              <p className="text-xl font-bold text-slate-900">{healthy} / {services.length}</p>
              <p className="text-[11px] text-slate-500">Services reporting healthy</p>
            </div>
            {unknown > 0 && <span className="ml-auto rounded-full bg-amber-100 px-2 py-1 text-[10px] font-semibold text-amber-800">{unknown} unverified</span>}
          </div>
          <div className="space-y-3">
            {services.map((service) => (
              <div key={service.service} className="flex items-start gap-3">
                <span className={`mt-1 size-2 shrink-0 rounded-full ${service.status === "healthy" ? "bg-emerald-500" : service.status === "unknown" ? "bg-amber-400" : "bg-rose-500"}`} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs font-semibold text-slate-800">{service.service}</p>
                    <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{service.status ?? "unknown"}</span>
                  </div>
                  <p className="mt-0.5 text-[11px] leading-5 text-slate-500">{service.detail}</p>
                </div>
              </div>
            ))}
            {!services.length && <p className="text-xs text-slate-500">No service health checks are available.</p>}
          </div>
        </Panel>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.35fr_1fr]">
        <Panel title="Recent platform activity" subtitle="Latest events from the platform audit stream">
          <div className="space-y-0">
            {activities.slice(0, 7).map((event, index) => (
              <div key={event.id ?? index} className="flex gap-3 border-b border-slate-100 py-3 last:border-0">
                <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-700"><Activity className="size-4" /></span>
                <div className="min-w-0 flex-1">
                  <p className="break-words text-xs font-semibold capitalize text-slate-800">{label(event.action)}</p>
                  <p className="mt-1 text-[11px] text-slate-500">{event.actor ?? "System"} · {label(event.resource_type)}</p>
                </div>
                <time className="shrink-0 text-right text-[10px] text-slate-400">{dateTime(event.created_at)}</time>
              </div>
            ))}
            {!activities.length && <p className="py-6 text-center text-xs text-slate-500">No recent audit activity was returned.</p>}
          </div>
        </Panel>

        <Panel title="Module adoption" subtitle="Organization adoption across enabled platform modules">
          <div className="space-y-3">
            {modules.map((module) => (
              <div key={module.module_key}>
                <div className="mb-1.5 flex items-center justify-between gap-3">
                  <span className="truncate text-xs font-medium text-slate-700">{module.name ?? module.module_key}</span>
                  <span className="text-[10px] tabular-nums text-slate-500">{module.percentage ?? 0}%</span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-blue-600" style={{ width: `${Math.max(0, Math.min(100, module.percentage ?? 0))}%` }} />
                </div>
                <p className="mt-1 text-[10px] text-slate-400">{number(module.enabled_organizations)} of {number(module.eligible_organizations)} eligible organizations</p>
              </div>
            ))}
            {!modules.length && <p className="py-6 text-center text-xs text-slate-500">No module adoption data is available.</p>}
          </div>
        </Panel>
      </div>

      <Panel title="Operational watchlist" subtitle="Items that may need administrator attention">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[
            { title: "Open incidents", value: data.open_incidents, icon: AlertTriangle },
            { title: "Pending payments", value: data.pending_subscription_payments, icon: ArrowUpRight },
            { title: "Active subscriptions", value: data.active_subscriptions, icon: CheckCircle2 },
            { title: "Open support tickets", value: data.open_support_tickets, icon: CircleHelp },
          ].map((item) => (
            <div key={item.title} className="flex items-center gap-3 rounded-xl border border-slate-100 p-3">
              <span className="grid size-9 place-items-center rounded-lg bg-slate-100 text-slate-600"><item.icon className="size-4" /></span>
              <div><p className="text-lg font-bold tabular-nums text-slate-900">{number(item.value)}</p><p className="text-[11px] text-slate-500">{item.title}</p></div>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}
