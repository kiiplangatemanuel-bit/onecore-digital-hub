import type { ReactNode } from "react";
import { useNavigate } from "@tanstack/react-router";
import { api } from "@/lib/api";
import { LogoMark } from "@/components/site/Logo";
import {
  Activity, BookOpen, Building2, ChartNoAxesCombined, ClipboardCheck,
  CreditCard, Database, Gauge, LifeBuoy, LogOut, Package, Plug,
  Settings, ShieldCheck, Users,
} from "lucide-react";

type NavTab = { id: string; label: string };
type Props = {
  activeTab: string;
  onTabChange: (tab: string) => void;
  visibleTabs: NavTab[];
  children: ReactNode;
};

const groups = [
  { title: "Developer Workspace", items: [
    { label: "My Assigned Deliveries", tab: "myDeliveries", icon: ClipboardCheck },
  ]},
  { title: "Platform Administration", items: [
    { label: "Product & Client Centre", tab: "productCentre", icon: Package },
    { label: "Company Profile & Contacts", tab: "companyProfile", icon: Building2 },
    { label: "Organizations", tab: "organizations", icon: Building2 },
    { label: "Client Implementation", tab: "clientImplementation", icon: ClipboardCheck },
    { label: "Documents & Master Plans", tab: "documents", icon: BookOpen },
    { label: "Subscriptions & Billing", tab: "subscriptions", icon: CreditCard },
  ]},
  { title: "User & Access Management", items: [
    { label: "Users", tab: "users", icon: Users },
    { label: "Roles & Permissions", tab: "roles", icon: ShieldCheck },
    { label: "Security & MFA", tab: "security", icon: ShieldCheck },
  ]},
  { title: "System Management", items: [
    { label: "Integrations", tab: "integrations", icon: Plug },
  ]},
  { title: "Monitoring & Compliance", items: [
    { label: "Audit Logs", tab: "audit", icon: Activity },
    { label: "System Monitoring", tab: "operations", icon: Gauge },
    { label: "Reports & Analytics", tab: "overview", icon: ChartNoAxesCombined },
    { label: "Data Management", tab: "operations", icon: Database },
  ]},
  { title: "Support & Communication", items: [
    { label: "Support Tickets", tab: "support", icon: LifeBuoy },
  ]},
  { title: "Website & Publishing", items: [
    { label: "Public Website CMS", tab: "website", icon: BookOpen },
  ]},
  { title: "Settings", items: [{ label: "Settings", tab: "globalConfig", icon: Settings }] },
];

export function SuperadminWorkspaceShell({ activeTab, onTabChange, visibleTabs, children }: Props) {
  const navigate = useNavigate();
  const allowed = new Set(visibleTabs.map((item) => item.id));
  const activate = (tab: string) => { if (allowed.has(tab)) onTabChange(tab); };

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-slate-50 shadow-xl shadow-slate-900/5">
      <div className="grid min-h-[calc(100vh-7rem)] grid-cols-1 lg:grid-cols-[264px_minmax(0,1fr)]">
        <aside className="flex min-h-0 flex-col bg-[#0d1b32] text-slate-100">
          <div className="flex items-center gap-3 border-b border-white/10 px-5 py-5">
            <span className="grid size-11 place-items-center rounded-xl bg-white"><LogoMark className="size-9 text-[#d92332]" /></span>
            <span><strong className="block text-lg leading-tight tracking-tight text-white">OneCore</strong><small className="text-xs text-slate-400">Digital Hub</small></span>
          </div>
          <div className="px-5 pb-2 pt-4">
            <p className="text-[10px] font-bold uppercase tracking-[.16em] text-slate-500">OneCore operations</p>
          </div>
          <nav aria-label="OneCore staff navigation" className="min-h-0 flex-1 space-y-5 overflow-y-auto px-3 pb-5">
            {allowed.has("overview") && (
              <button type="button" onClick={() => activate("overview")} aria-current={activeTab === "overview" ? "page" : undefined}
                className={`flex min-h-11 w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm font-semibold transition ${activeTab === "overview" ? "bg-blue-600 text-white shadow-lg shadow-blue-950/30" : "text-slate-300 hover:bg-white/8 hover:text-white"}`}>
                <ChartNoAxesCombined className="size-4" /> Dashboard
              </button>
            )}
            {groups.map((group) => {
              const items = group.items.filter((item) => allowed.has(item.tab));
              if (!items.length) return null;
              return <section key={group.title}>
                <h2 className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.13em] text-slate-500">{group.title}</h2>
                <div className="space-y-1">
                  {items.map((item, index) => {
                    const Icon = item.icon;
                    const active = activeTab === item.tab;
                    return <button key={group.title + item.label + index} type="button" onClick={() => activate(item.tab)}
                      aria-current={active ? "page" : undefined}
                      className={`flex min-h-10 w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[12px] font-medium transition ${active ? "bg-blue-600/20 text-blue-200 ring-1 ring-inset ring-blue-400/25" : "text-slate-400 hover:bg-white/5 hover:text-slate-100"}`}>
                      <Icon className="size-4 shrink-0" /><span>{item.label}</span>
                    </button>;
                  })}
                </div>
              </section>;
            })}
          </nav>
          <div className="border-t border-white/10 px-5 py-4">
            <div className="flex items-center gap-2 text-[10px] font-medium text-slate-400"><span className="size-1.5 rounded-full bg-emerald-400" /> Secure · Scalable · Reliable</div>
            <p className="mt-1 text-[10px] text-slate-600">Restricted platform environment</p>
          </div>
        </aside>

        <div className="min-w-0 bg-slate-50">
          <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-4 sm:px-6">
            <div>
              <p className="text-[10px] font-bold uppercase tracking-[.17em] text-blue-700">OneCore Digital Hub</p>
              <h1 className="mt-1 text-lg font-bold tracking-tight text-slate-950 sm:text-xl">Superadmin Control Centre</h1>
              <p className="mt-0.5 text-xs text-slate-500">Complete platform control. Real-time insights. Enterprise-grade administration.</p>
            </div>
            <div className="flex items-center gap-2">
              <span className="hidden items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-2 text-[11px] font-semibold text-emerald-800 sm:inline-flex"><span className="size-1.5 rounded-full bg-emerald-500" /> Platform workspace</span>
              <button type="button" onClick={() => { void api.logout().then(() => navigate({ to: "/" })); }}
                className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700" aria-label="Log out">
                <LogOut className="size-4" /> Log out
              </button>
            </div>
          </header>
          <div className="grid min-w-0 gap-4 p-3 sm:p-5 xl:p-6"><main className="min-w-0 space-y-5">{children}</main></div>
          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-white px-4 py-3 text-[11px] sm:px-6">
            <strong className="text-slate-800">OneCore Digital Hub</strong>
            <span className="text-slate-500">A powerful, secure and scalable platform</span>
            <span className="flex gap-3 font-medium text-emerald-700"><span>✓ Secure</span><span>✓ Scalable</span><span>✓ Reliable</span></span>
          </footer>
        </div>
      </div>
    </div>
  );
}
