import type { ReactNode } from "react";
import { useNavigate } from "@tanstack/react-router";
import { api } from "@/lib/api";
import { LogoMark } from "@/components/site/Logo";
import {
  Activity, BookOpen, Building2, ChartNoAxesCombined, ClipboardCheck,
  CreditCard, Gauge, LifeBuoy, LogOut, Package, Plug,
  ShieldCheck, Users, BriefcaseBusiness, FileCheck2, Globe2,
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
  { title: "Client delivery", items: [
    { label: "Clients, quotations & products", tab: "productCentre", icon: Package },
    { label: "My assigned deliveries", tab: "myDeliveries", icon: ClipboardCheck },
  ]},
  { title: "Executive & company", items: [
    { label: "Company profile", tab: "companyProfile", icon: Building2 },
    { label: "Official documents", tab: "documents", icon: FileCheck2 },
    { label: "Recruitment & vacancies", tab: "recruitment", icon: BriefcaseBusiness },
    { label: "Public website", tab: "website", icon: Globe2 },
  ]},
  { title: "People & access", items: [
    { label: "Staff accounts", tab: "users", icon: Users },
    { label: "Roles & permissions", tab: "roles", icon: ShieldCheck },
    { label: "Security & MFA", tab: "security", icon: ShieldCheck },
  ]},
  { title: "Platform services", items: [
    { label: "Subscriptions", tab: "subscriptions", icon: CreditCard },
    { label: "Integrations", tab: "integrations", icon: Plug },
    { label: "Support queue", tab: "support", icon: LifeBuoy },
    { label: "Product releases", tab: "products", icon: Package },
    { label: "Module releases", tab: "modules", icon: BookOpen },
  ]},
  { title: "Oversight", items: [
    { label: "Maintenance windows", tab: "maintenance", icon: Gauge },
    { label: "Audit trail", tab: "audit", icon: Activity },
    { label: "Incidents & operations", tab: "operations", icon: Gauge },
  ]},
];

export function SuperadminWorkspaceShell({
  activeTab, onTabChange, visibleTabs, children,
  workspaceTitle = "Superadmin Control Centre",
  workspaceDescription = "Manage OneCore people, products, publishing and platform governance.",
}: Props) {
  const navigate = useNavigate();
  const allowed = new Set(visibleTabs.map((item) => item.id));
  const activate = (tab: string) => { if (allowed.has(tab)) onTabChange(tab); };

  return (
    <div className="onecore-admin-shell overflow-hidden rounded-2xl border border-slate-200 bg-slate-50 shadow-xl shadow-slate-900/5">
      <div className="grid min-h-[calc(100vh-7rem)] grid-cols-1 lg:grid-cols-[276px_minmax(0,1fr)]">
        <aside className="onecore-admin-sidebar flex min-h-0 flex-col bg-[#0b1d36] text-slate-100">
          <div className="flex items-center gap-3 border-b border-white/10 px-5 py-5">
            <span className="grid size-11 place-items-center rounded-xl bg-white"><LogoMark className="size-9 text-blue-700" /></span>
            <span><strong className="block text-lg leading-tight tracking-tight text-white">OneCore</strong><small className="text-xs text-blue-200/70">Digital Hub · Internal</small></span>
          </div>
          <div className="px-5 pb-2 pt-4">
            <p className="text-[10px] font-bold uppercase tracking-[.16em] text-blue-200/55">Workspace navigation</p>
          </div>
          <nav aria-label="OneCore administration navigation" className="onecore-admin-nav min-h-0 flex-1 space-y-5 overflow-y-auto px-3 pb-5">
            {allowed.has("overview") && (
              <button type="button" onClick={() => activate("overview")} aria-current={activeTab === "overview" ? "page" : undefined}
                className={`flex min-h-11 w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm font-semibold transition ${activeTab === "overview" ? "bg-blue-600 text-white shadow-lg shadow-blue-950/30" : "text-slate-300 hover:bg-white/10 hover:text-white"}`}>
                <ChartNoAxesCombined className="size-4" /> Overview
              </button>
            )}
            {groups.map((group) => {
              const items = group.items.filter((item) => allowed.has(item.tab));
              if (!items.length) return null;
              return <section key={group.title} className="onecore-admin-nav-group">
                <h2 className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.13em] text-blue-200/50">{group.title}</h2>
                <div className="space-y-1">
                  {items.map((item) => {
                    const Icon = item.icon;
                    const active = activeTab === item.tab;
                    return <button key={item.tab} type="button" onClick={() => activate(item.tab)}
                      aria-current={active ? "page" : undefined}
                      className={`flex min-h-10 w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-xs font-medium transition ${active ? "bg-blue-500/20 text-blue-100 ring-1 ring-inset ring-blue-300/30" : "text-slate-300/75 hover:bg-white/8 hover:text-white"}`}>
                      <Icon className="size-4 shrink-0" /><span>{item.label}</span>
                    </button>;
                  })}
                </div>
              </section>;
            })}
          </nav>
          <div className="border-t border-white/10 px-5 py-4">
            <div className="flex items-center gap-2 text-[10px] font-medium text-blue-100/70"><span className="size-1.5 rounded-full bg-emerald-400" /> Protected internal workspace</div>
            <p className="mt-1 text-[10px] text-slate-500">Access controlled by assigned permissions</p>
          </div>
        </aside>

        <div className="min-w-0 bg-slate-50">
          <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-4 sm:px-6">
            <div className="min-w-0">
              <p className="text-[10px] font-bold uppercase tracking-[.17em] text-blue-700">OneCore Solutions Ltd</p>
              <h1 className="mt-1 text-lg font-bold tracking-tight text-slate-950 sm:text-xl">{workspaceTitle}</h1>
              <p className="mt-0.5 text-xs text-slate-500">{workspaceDescription}</p>
            </div>
            <div className="flex items-center gap-2">
              <span className="hidden items-center gap-2 rounded-full border border-blue-100 bg-blue-50 px-3 py-2 text-[11px] font-semibold text-blue-800 sm:inline-flex"><span className="size-1.5 rounded-full bg-emerald-500" /> Secure session</span>
              <button type="button" onClick={() => { void api.logout().then(() => navigate({ to: "/" })); }}
                className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700" aria-label="Log out">
                <LogOut className="size-4" /> Log out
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
    </div>
  );
}
