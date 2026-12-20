import type { ReactNode } from "react";
import { useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import { api } from "@/lib/api";
import { LogoMark } from "@/components/site/Logo";
import {
  Activity, Building2, BriefcaseBusiness, ChartNoAxesCombined, Check,
  ClipboardCheck, FileCheck2, Globe2, LifeBuoy, LogOut, Menu, Package,
  ShieldCheck, Users, X,
} from "lucide-react";

type NavTab = { id: string; label: string };
type Props = {
  activeTab: string;
  onTabChange: (tab: string) => void;
  visibleTabs: NavTab[];
  children: ReactNode;
  workspaceTitle?: string;
  workspaceDescription?: string;
};

const groups = [
  { title: "Solutions & delivery", items: [
    { label: "Solutions & products", tab: "productCentre", icon: Package },
    { label: "Assigned deliveries", tab: "myDeliveries", icon: ClipboardCheck },
    { label: "Product releases", tab: "productReleases", icon: Package },
    { label: "Module releases", tab: "moduleReleases", icon: Package },
  ]},
  { title: "Company workspace", items: [
    { label: "Company profile", tab: "companyProfile", icon: Building2 },
    { label: "Official documents", tab: "documents", icon: FileCheck2 },
    { label: "Recruitment & vacancies", tab: "recruitment", icon: BriefcaseBusiness },
    { label: "Public website", tab: "website", icon: Globe2 },
    { label: "Subscriptions", tab: "subscriptions", icon: Building2 },
    { label: "Integrations", tab: "integrations", icon: Activity },
  ]},
  { title: "People & governance", items: [
    { label: "Staff accounts", tab: "users", icon: Users },
    { label: "Roles & permissions", tab: "roles", icon: ShieldCheck },
    { label: "Security & MFA", tab: "security", icon: ShieldCheck },
  ]},
  { title: "Service desk", items: [
    { label: "Support queue", tab: "support", icon: LifeBuoy },
    { label: "Audit trail", tab: "audit", icon: Activity },
    { label: "Incidents & operations", tab: "operations", icon: Activity },
    { label: "Maintenance windows", tab: "maintenance", icon: Activity },
  ]},
];

export function SuperadminWorkspaceShell({
  activeTab, onTabChange, visibleTabs, children,
  workspaceTitle = "Superadmin Control Centre",
  workspaceDescription = "Manage OneCore people, products, publishing and platform governance.",
}: Props) {
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const allowed = new Set(visibleTabs.map((item) => item.id));
  const activate = (tab: string) => {
    if (allowed.has(tab)) onTabChange(tab);
    setMobileOpen(false);
  };
  const nav = (compact = false) => (
    <nav aria-label="OneCore administration navigation" className={compact ? "space-y-4" : "onecore-admin-nav min-h-0 flex-1 space-y-5 overflow-y-auto px-3 pb-5"}>
      {allowed.has("overview") && (
        <button type="button" onClick={() => activate("overview")} aria-current={activeTab === "overview" ? "page" : undefined}
          className={`flex min-h-11 w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm font-semibold transition ${activeTab === "overview" ? "bg-blue-600 text-white shadow-lg shadow-blue-950/30" : "text-slate-300 hover:bg-white/10 hover:text-white"}`}>
          <ChartNoAxesCombined className="size-4" /> Overview
        </button>
      )}
      {groups.map((group) => {
        const items = group.items.filter((item) => allowed.has(item.tab));
        if (!items.length) return null;
        return <section key={group.title}>
          <h2 className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.13em] text-blue-200/55">{group.title}</h2>
          <div className="space-y-1">
            {items.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.tab;
              return <button key={item.tab} type="button" onClick={() => activate(item.tab)}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-medium transition ${active ? "bg-blue-500/20 text-blue-100 ring-1 ring-inset ring-blue-300/30" : "text-slate-300/80 hover:bg-white/10 hover:text-white"}`}>
                <Icon className="size-4 shrink-0" /><span>{item.label}</span>
                {active && <Check className="ml-auto size-3.5" />}
              </button>;
            })}
          </div>
        </section>;
      })}
    </nav>
  );

  return (
    <div className="onecore-admin-shell overflow-hidden rounded-2xl border border-slate-200 bg-slate-50 shadow-xl shadow-slate-900/5">
      <div className="grid min-h-[calc(100vh-7rem)] grid-cols-1 lg:grid-cols-[272px_minmax(0,1fr)]">
        <aside className="onecore-admin-sidebar hidden min-h-0 flex-col bg-[#0b1d36] text-slate-100 lg:flex">
          <div className="flex items-center gap-3 border-b border-white/10 px-5 py-5">
            <span className="grid size-11 place-items-center rounded-xl bg-white"><LogoMark className="size-9 text-blue-700" /></span>
            <span><strong className="block text-lg leading-tight tracking-tight text-white">OneCore</strong><small className="text-xs text-blue-200/70">Digital Hub · Internal</small></span>
          </div>
          <div className="px-5 pb-2 pt-4"><p className="text-[10px] font-bold uppercase tracking-[.16em] text-blue-200/55">Workspace navigation</p></div>
          {nav()}
          <div className="border-t border-white/10 px-5 py-4">
            <div className="flex items-center gap-2 text-[10px] font-medium text-blue-100/70"><span className="size-1.5 rounded-full bg-emerald-400" /> Protected internal workspace</div>
            <p className="mt-1 text-[10px] text-slate-500">Access controlled by assigned permissions</p>
          </div>
        </aside>

        <div className="min-w-0 bg-slate-50">
          <header className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-3 py-3 sm:px-6 sm:py-4">
            <div className="flex min-w-0 items-center gap-3">
              <button type="button" onClick={() => setMobileOpen(true)} className="grid size-11 shrink-0 place-items-center rounded-xl border border-slate-200 text-slate-700 hover:bg-slate-50 lg:hidden" aria-label="Open workspace navigation"><Menu className="size-5" /></button>
              <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-blue-50 lg:hidden"><LogoMark className="size-8 text-blue-700" /></span>
              <div className="min-w-0">
                <p className="hidden text-[10px] font-bold uppercase tracking-[.17em] text-blue-700 sm:block">OneCore Solutions Ltd</p>
                <h1 className="truncate text-base font-bold tracking-tight text-slate-950 sm:mt-1 sm:text-xl">{workspaceTitle}</h1>
                <p className="hidden max-w-2xl truncate text-xs text-slate-500 sm:block">{workspaceDescription}</p>
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <span className="hidden items-center gap-2 rounded-full border border-blue-100 bg-blue-50 px-3 py-2 text-[11px] font-semibold text-blue-800 md:inline-flex"><span className="size-1.5 rounded-full bg-emerald-500" /> Secure session</span>
              <button type="button" onClick={() => { void api.logout().then(() => navigate({ to: "/" })); }}
                className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700" aria-label="Log out">
                <LogOut className="size-4" /><span className="hidden sm:inline">Log out</span>
              </button>
            </div>
          </header>
          <div className="grid min-w-0 gap-4 p-3 sm:p-5 xl:p-6"><main className="min-w-0 space-y-5">{children}</main></div>
          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-white px-4 py-3 text-[11px] sm:px-6">
            <strong className="text-slate-800">OneCore Digital Hub</strong>
            <span className="text-slate-500">Internal company operations and governance</span>
            <span className="flex gap-3 font-medium text-emerald-700"><span>✓ Protected</span><span>✓ Audited</span></span>
          </footer>
        </div>
      </div>
      {mobileOpen && <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Workspace navigation">
        <button className="absolute inset-0 bg-slate-950/60" onClick={() => setMobileOpen(false)} aria-label="Close navigation overlay" />
        <aside className="absolute inset-y-0 left-0 flex w-[min(86vw,340px)] flex-col bg-[#0b1d36] text-slate-100 shadow-2xl">
          <div className="flex items-center justify-between border-b border-white/10 px-4 py-4">
            <div className="flex items-center gap-3"><span className="grid size-10 place-items-center rounded-xl bg-white"><LogoMark className="size-8 text-blue-700" /></span><span><strong className="block text-base text-white">OneCore</strong><small className="text-xs text-blue-200/70">Digital Hub · Internal</small></span></div>
            <button onClick={() => setMobileOpen(false)} className="grid size-11 place-items-center rounded-lg text-slate-200 hover:bg-white/10" aria-label="Close navigation"><X className="size-5" /></button>
          </div>
          <div className="px-5 py-4 text-[10px] font-bold uppercase tracking-[.16em] text-blue-200/55">Workspace navigation</div>
          <div className="min-h-0 flex-1 overflow-y-auto px-3 pb-6">{nav(true)}</div>
          <div className="border-t border-white/10 px-5 py-4 text-[10px] text-blue-100/70">Protected · Permission controlled</div>
        </aside>
      </div>}
    </div>
  );
}
