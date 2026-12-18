import type { ReactNode } from "react";
import { useNavigate } from "@tanstack/react-router";
import { api } from "@/lib/api";
import { LogoMark } from "@/components/site/Logo";
import {
  Activity,
  BookOpen,
  Boxes,
  Building2,
  ChartNoAxesCombined,
  Code2,
  CreditCard,
  ClipboardCheck,
  Database,
  Globe2,
  LifeBuoy,
  LogOut,
  Megaphone,
  Package,
  Plug,
  Settings,
  ShieldCheck,
  Users,
  Webhook,
  Gauge,
} from "lucide-react";

type NavTab = { id: string; label: string };
type Props = {
  activeTab: string;
  onTabChange: (tab: string) => void;
  visibleTabs: NavTab[];
  children: ReactNode;
};

const groups = [
  {
    title: "Platform Administration",
    items: [
      { label: "Product & Client Centre", tab: "productCentre", icon: Package },
      { label: "Company Profile & Contacts", tab: "companyProfile", icon: Building2 },
      { label: "Organizations", tab: "organizations", icon: Building2 },
      { label: "Client Implementation", tab: "clientImplementation", icon: ClipboardCheck },
      { label: "Documents & Master Plans", tab: "documents", icon: BookOpen },
      { label: "Module Catalogue", tab: "modules", icon: Boxes },
      { label: "Module Entitlements", tab: "entitlements", icon: Package },
      { label: "Subscriptions & Billing", tab: "subscriptions", icon: CreditCard },
    ],
  },
  {
    title: "User & Access Management",
    items: [
      { label: "Users", tab: "users", icon: Users },
      { label: "Roles & Permissions", tab: "roles", icon: ShieldCheck },
      { label: "Superadmin Roles", tab: "roles", icon: ShieldCheck },
      { label: "Security & MFA", tab: "security", icon: ShieldCheck },
    ],
  },
  {
    title: "System Management",
    items: [
      { label: "Integrations", tab: "integrations", icon: Plug },
      { label: "Developer Console", tab: "integrations", icon: Code2 },
      { label: "API Management", tab: "integrations", icon: Globe2 },
      { label: "Webhooks", tab: "integrations", icon: Webhook },
      { label: "Custom Domains", tab: "globalConfig", icon: Globe2 },
    ],
  },
  {
    title: "Monitoring & Compliance",
    items: [
      { label: "Audit Logs", tab: "audit", icon: Activity },
      { label: "System Monitoring", tab: "operations", icon: Gauge },
      { label: "Reports & Analytics", tab: "overview", icon: ChartNoAxesCombined },
      { label: "Data Management", tab: "operations", icon: Database },
    ],
  },
  {
    title: "Support & Communication",
    items: [
      { label: "Support Tickets", tab: "support", icon: LifeBuoy },
      { label: "Knowledge Base", tab: "support", icon: BookOpen },
      { label: "Announcements", tab: "notices", icon: Megaphone },
    ],
  },
  { title: "Settings", items: [{ label: "Settings", tab: "globalConfig", icon: Settings }] },
];

const highlights = [
  {
    title: "Platform Control",
    detail: "Manage organizations, modules and subscriptions.",
    icon: ChartNoAxesCombined,
  },
  {
    title: "Advanced Security",
    detail: "Roles, permissions and MFA protection.",
    icon: ShieldCheck,
  },
  {
    title: "Real-Time Insights",
    detail: "Monitor usage, adoption and system health.",
    icon: Activity,
  },
  {
    title: "Complete Audit",
    detail: "Track administrative activity and compliance.",
    icon: BookOpen,
  },
  { title: "Developer Tools", detail: "Integrations, APIs and webhook operations.", icon: Code2 },
  {
    title: "Reliable Operations",
    detail: "Monitor services, incidents and maintenance.",
    icon: Gauge,
  },
];

export function SuperadminWorkspaceShell({ activeTab, onTabChange, visibleTabs, children }: Props) {
  const navigate = useNavigate();
  const allowed = new Set(visibleTabs.map((item) => item.id));
  const activate = (tab: string) => {
    if (allowed.has(tab)) onTabChange(tab);
  };

  return (
    <div className="overflow-hidden rounded-2xl border bg-background shadow-sm">
      <div className="grid min-h-[calc(100vh-9rem)] grid-cols-1 lg:grid-cols-[248px_minmax(0,1fr)]">
        <aside className="flex min-h-0 flex-col border-r border-slate-200 bg-white text-slate-900">
          <div className="flex items-center gap-3 border-b border-slate-200 px-5 py-5">
            <span className="grid size-11 place-items-center">
              <LogoMark className="size-10 text-[#d92332]" />
            </span>
            <span>
              <strong className="block text-lg leading-tight">OneCore</strong>
              <small className="text-slate-500">Digital Hub</small>
            </span>
          </div>
          <nav
            aria-label="Superadmin navigation"
            className="min-h-0 flex-1 space-y-4 overflow-y-auto px-3 py-4"
          >
            {allowed.has("overview") && (
              <button
                type="button"
                onClick={() => activate("overview")}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-semibold transition ${activeTab === "overview" ? "bg-[#d92332] text-white shadow-sm" : "text-slate-700 hover:bg-slate-100"}`}
              >
                <ChartNoAxesCombined className="size-4" /> Dashboard
              </button>
            )}
            {groups.map((group) => {
              const items = group.items.filter((item) => allowed.has(item.tab));
              if (!items.length) return null;
              return (
                <section key={group.title}>
                  <h2 className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.11em] text-slate-400">
                    {group.title}
                  </h2>
                  <div className="space-y-1">
                    {items.map((item, index) => {
                      const Icon = item.icon;
                      const active = activeTab === item.tab;
                      return (
                        <button
                          key={group.title + item.label + index}
                          type="button"
                          onClick={() => activate(item.tab)}
                          aria-current={active ? "page" : undefined}
                          className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[13px] transition ${active ? "bg-[#d92332] text-white" : "text-slate-700 hover:bg-slate-100"}`}
                        >
                          <Icon className="size-4 shrink-0" />
                          <span>{item.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </section>
              );
            })}
          </nav>
          <div className="border-t border-slate-200 px-4 py-3 text-[11px] text-slate-500">
            Secure · Scalable · Reliable
          </div>
        </aside>

        <div className="min-w-0 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b bg-white px-5 py-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[.12em] text-[#d92332]">
                OneCore Digital Hub
              </p>
              <h1 className="text-xl font-bold tracking-tight text-slate-900">
                Superadmin Dashboard
              </h1>
              <p className="text-xs text-slate-500">
                Complete platform control. Real-time insights. Enterprise-grade administration.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700">
                ● Platform workspace
              </span>
              <button
                type="button"
                onClick={() => {
                  void api.logout().then(() => navigate({ to: "/" }));
                }}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#b91c2b] transition hover:bg-rose-50"
                aria-label="Log out"
              >
                <LogOut className="size-4" />
                Log out
              </button>
            </div>
          </div>
          <div className="grid min-w-0 gap-4 p-4 xl:grid-cols-[minmax(0,1fr)_190px] xl:p-5">
            <main className="min-w-0 space-y-5">{children}</main>
            <aside className="hidden space-y-3 xl:block" aria-label="Key platform features">
              <div className="overflow-hidden rounded-xl border bg-white shadow-sm">
                <div className="bg-[#0b0d10] px-4 py-3 text-sm font-bold text-white">
                  Key Features at a Glance
                </div>
                <div className="divide-y">
                  {highlights.map((item) => {
                    const Icon = item.icon;
                    return (
                      <div key={item.title} className="flex gap-2.5 p-3">
                        <span className="grid size-8 shrink-0 place-items-center rounded-full bg-rose-50 text-[#d92332]">
                          <Icon className="size-4" />
                        </span>
                        <div>
                          <p className="text-xs font-bold text-slate-800">{item.title}</p>
                          <p className="mt-1 text-[10px] leading-relaxed text-slate-500">
                            {item.detail}
                          </p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </aside>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-white px-5 py-3 text-xs text-slate-700">
            <strong>OneCore Digital Hub</strong>
            <span className="text-slate-500">A powerful, secure and scalable platform</span>
            <span className="flex items-center gap-3 text-emerald-200">
              <span>✓ Secure</span>
              <span>✓ Scalable</span>
              <span>✓ Reliable</span>
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
