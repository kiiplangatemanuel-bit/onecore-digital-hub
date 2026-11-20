import type { ReactNode } from "react";
import {
  Activity, Annoyed, Bell, BookOpen, Boxes, Building2, ChartNoAxesCombined,
  Code2, CreditCard, Database, Globe2, LifeBuoy, Megaphone, Package,
  Plug, Settings, ShieldCheck, Users, Webhook, Workflow, Gauge,
} from "lucide-react";

type NavTab = { id: string; label: string };
type Props = {
  activeTab: string;
  onTabChange: (tab: string) => void;
  visibleTabs: NavTab[];
  children: ReactNode;
};

const groups = [
  { title: "Platform Administration", items: [
    { label: "Organizations", tab: "organizations", icon: Building2 },
    { label: "Module Catalogue", tab: "modules", icon: Boxes },
    { label: "Module Entitlements", tab: "entitlements", icon: Package },
    { label: "Subscriptions & Billing", tab: "subscriptions", icon: CreditCard },
  ]},
  { title: "User & Access Management", items: [
    { label: "Users", tab: "users", icon: Users },
    { label: "Roles & Permissions", tab: "roles", icon: ShieldCheck },
    { label: "Superadmin Roles", tab: "roles", icon: ShieldCheck },
    { label: "Security & MFA", tab: "security", icon: ShieldCheck },
  ]},
  { title: "System Management", items: [
    { label: "Integrations", tab: "integrations", icon: Plug },
    { label: "Developer Console", tab: "integrations", icon: Code2 },
    { label: "API Management", tab: "integrations", icon: Globe2 },
    { label: "Webhooks", tab: "integrations", icon: Webhook },
    { label: "Custom Domains", tab: "globalConfig", icon: Globe2 },
  ]},
  { title: "Monitoring & Compliance", items: [
    { label: "Audit Logs", tab: "audit", icon: Activity },
    { label: "System Monitoring", tab: "operations", icon: Gauge },
    { label: "Reports & Analytics", tab: "overview", icon: ChartNoAxesCombined },
    { label: "Data Management", tab: "operations", icon: Database },
  ]},
  { title: "Support & Communication", items: [
    { label: "Support Tickets", tab: "support", icon: LifeBuoy },
    { label: "Knowledge Base", tab: "support", icon: BookOpen },
    { label: "Announcements", tab: "notices", icon: Megaphone },
  ]},
  { title: "Settings", items: [
    { label: "Settings", tab: "globalConfig", icon: Settings },
  ]},
];

const highlights = [
  { title: "Platform Control", detail: "Manage organizations, modules and subscriptions.", icon: ChartNoAxesCombined },
  { title: "Advanced Security", detail: "Roles, permissions and MFA protection.", icon: ShieldCheck },
  { title: "Real-Time Insights", detail: "Monitor usage, adoption and system health.", icon: Activity },
  { title: "Complete Audit", detail: "Track administrative activity and compliance.", icon: BookOpen },
  { title: "Developer Tools", detail: "Integrations, APIs and webhook operations.", icon: Code2 },
  { title: "Reliable Operations", detail: "Monitor services, incidents and maintenance.", icon: Gauge },
];

export function SuperadminWorkspaceShell({ activeTab, onTabChange, visibleTabs, children }: Props) {
  const allowed = new Set(visibleTabs.map((item) => item.id));
  const activate = (tab: string) => {
    if (allowed.has(tab)) onTabChange(tab);
  };

  return (
    <div className="overflow-hidden rounded-2xl border bg-background shadow-sm">
      <div className="grid min-h-[calc(100vh-9rem)] grid-cols-1 lg:grid-cols-[248px_minmax(0,1fr)]">
        <aside className="flex min-h-0 flex-col bg-[#102344] text-white">
          <div className="flex items-center gap-3 border-b border-white/10 px-5 py-5">
            <span className="grid size-11 place-items-center rounded-xl bg-blue-600 text-xl font-black">◆</span>
            <span><strong className="block text-lg leading-tight">OneCore</strong><small className="text-blue-100/75">Digital Hub</small></span>
          </div>
          <nav aria-label="Superadmin navigation" className="min-h-0 flex-1 space-y-4 overflow-y-auto px-3 py-4">
            {allowed.has("overview") && <button type="button" onClick={() => activate("overview")} className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-semibold transition ${activeTab === "overview" ? "bg-blue-600 text-white shadow" : "text-blue-50 hover:bg-white/10"}`}>
              <ChartNoAxesCombined className="size-4" /> Dashboard
            </button>}
            {groups.map((group) => {
              const items = group.items.filter((item) => allowed.has(item.tab));
              if (!items.length) return null;
              return <section key={group.title}>
                <h2 className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.11em] text-blue-200/70">{group.title}</h2>
                <div className="space-y-1">
                  {items.map((item, index) => {
                    const Icon = item.icon;
                    const active = activeTab === item.tab;
                    return <button key={group.title + item.label + index} type="button" onClick={() => activate(item.tab)} aria-current={active ? "page" : undefined} className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[13px] transition ${active ? "bg-blue-600 text-white" : "text-blue-50/90 hover:bg-white/10"}`}>
                      <Icon className="size-4 shrink-0" /><span>{item.label}</span>
                    </button>;
                  })}
                </div>
              </section>;
            })}
          </nav>
          <div className="border-t border-white/10 px-4 py-3 text-[11px] text-blue-100/70">Secure · Scalable · Reliable</div>
        </aside>

        <div className="min-w-0 bg-slate-50/70">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b bg-white px-5 py-4">
            <div><p className="text-xs font-semibold uppercase tracking-[.12em] text-blue-700">OneCore Digital Hub</p><h1 className="text-xl font-bold tracking-tight text-slate-900">Superadmin Dashboard</h1><p className="text-xs text-slate-500">Complete platform control. Real-time insights. Enterprise-grade administration.</p></div>
            <div className="flex items-center gap-2"><span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700">● Platform workspace</span><span className="hidden rounded-full bg-slate-100 px-3 py-1.5 text-xs text-slate-600 sm:inline">Manage · Monitor · Grow</span></div>
          </div>
          <div className="grid min-w-0 gap-4 p-4 xl:grid-cols-[minmax(0,1fr)_190px] xl:p-5">
            <main className="min-w-0 space-y-5">{children}</main>
            <aside className="hidden space-y-3 xl:block" aria-label="Key platform features">
              <div className="overflow-hidden rounded-xl border bg-white shadow-sm">
                <div className="bg-blue-800 px-4 py-3 text-sm font-bold text-white">Key Features at a Glance</div>
                <div className="divide-y">
                  {highlights.map((item) => { const Icon = item.icon; return <div key={item.title} className="flex gap-2.5 p-3">
                    <span className="grid size-8 shrink-0 place-items-center rounded-full bg-blue-50 text-blue-700"><Icon className="size-4"/></span>
                    <div><p className="text-xs font-bold text-slate-800">{item.title}</p><p className="mt-1 text-[10px] leading-relaxed text-slate-500">{item.detail}</p></div>
                  </div>; })}
                </div>
              </div>
            </aside>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t bg-[#102f68] px-5 py-3 text-xs text-white">
            <strong>OneCore Digital Hub</strong><span className="text-blue-100">A powerful, secure and scalable platform</span>
            <span className="flex items-center gap-3 text-emerald-200"><span>✓ Secure</span><span>✓ Scalable</span><span>✓ Reliable</span></span>
          </div>
        </div>
      </div>
    </div>
  );
}
