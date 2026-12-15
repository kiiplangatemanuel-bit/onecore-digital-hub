import { useEffect, useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Building2, GitBranch, RefreshCw, ShieldAlert, ShieldCheck, Users, CreditCard, FileText, Package, Bell, CheckCircle2, XCircle, LayoutDashboard, Boxes, Settings, Rocket, Plug, ScrollText, Wrench, LifeBuoy, TrendingUp, Server, Clock3, ArrowUpRight, Globe2, Search, LogOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Section, EmptyNotice } from "@/components/site/blocks";
import { api, apiRequest, describeApiError, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";
import { CatalogControls } from "@/components/superadmin/CatalogControls";
import { HomepageMediaPanel } from "@/components/superadmin/HomepageMediaPanel";
import { SupportInbox } from "@/components/superadmin/SupportInbox";
import { IntegrationRegistryPanel } from "@/components/integrations/IntegrationRegistryPanels";
import { PlatformSharedCredentialsPanel } from "@/components/integrations/CommunicationSettingsPanels";
import { KnowledgeBasePanel } from "@/components/knowledge/KnowledgeBasePanel";
import { PublicWebsitePanel } from "@/components/superadmin/PublicWebsitePanel";
import { LegalDocumentsPanel } from "@/components/superadmin/LegalDocumentsPanel";

type Tab = "overview"|"access"|"security"|"organizations"|"users"|"roles"|"subscriptions"|"payments"|"plans"|"notices"|"audit"|"featureFlags"|"maintenance"|"incidents"|"products"|"modules"|"globalConfig"|"entitlements"|"support"|"partners"|"integrations"|"operations"|"knowledge"|"website"|"legal";
type Row = Record<string,unknown>;
export const ORGANIZATION_INVITATION_ROLES = [
  "org_admin", "branch_admin", "manager", "accountant", "staff", "viewer",
  "hr_admin", "hr_manager", "payroll_manager", "payroll_approver",
  "payroll_payment", "payroll_accounting", "sacco_officer", "sacco_manager",
  "sacco_kyc_approver", "sacco_treasurer", "sacco_auditor",
  "sacco_credit_officer", "sacco_credit_approver", "sacco_guarantor_verifier",
  "hospital_clinician", "hospital_nurse", "hospital_receptionist", "pharmacist",
  "laboratory_technician", "hotel_receptionist", "hotel_manager", "property_officer",
  "property_manager", "finance_controller", "finance_approver",
] as const;
export const SUPERADMIN_SIDEBAR_GROUPS: { label: string; items: { id: Tab; label: string }[] }[] = [
  {
    label: "PLATFORM ADMINISTRATION",
    items: [
      { id: "organizations", label: "Organizations" },
      { id: "modules", label: "Solutions & Catalogue" },
      { id: "subscriptions", label: "Subscriptions & Billing" },
      { id: "payments", label: "Subscription Payments" },
      { id: "plans", label: "Subscription Plans" },
      { id: "products", label: "Products" },
    ],
  },
  {
    label: "USER & ACCESS MANAGEMENT",
    items: [
      { id: "users", label: "Users" },
      { id: "roles", label: "Roles & Permissions" },
      { id: "access", label: "My Permissions" },
      { id: "security", label: "Security & MFA" },
    ],
  },
  {
    label: "SYSTEM MANAGEMENT",
    items: [
      { id: "integrations", label: "Integrations" },
      { id: "operations", label: "Platform Operations" },
      { id: "featureFlags", label: "Feature Flags" },
      { id: "globalConfig", label: "Global Configuration" },
      { id: "partners", label: "Partner Programme" },
    ],
  },
  {
    label: "MONITORING & COMPLIANCE",
    items: [
      { id: "audit", label: "Audit Logs" },
      { id: "incidents", label: "Incidents" },
    ],
  },
  {
    label: "SUPPORT & COMMUNICATION",
    items: [
      { id: "support", label: "Support Tickets" },
      { id: "knowledge", label: "Knowledge Base" },
      { id: "notices", label: "Announcements" },
    ],
  },
  { label: "PUBLIC WEBSITE", items: [{ id: "website", label: "Public Website & Publishing" }] },
  { label: "LEGAL & COMPLIANCE", items: [{ id: "legal", label: "Legal Documents" }] },
  { label: "SETTINGS", items: [{ id: "maintenance", label: "Maintenance Windows" }] },
];
const tabs: {id:Tab;label:string}[] = [
  {id:"overview",label:"Dashboard"},{id:"website",label:"Public Website & Publishing"},{id:"legal",label:"Legal Documents"},{id:"access",label:"My Permissions"},{id:"security",label:"Security & MFA"},{id:"organizations",label:"Organizations"},{id:"users",label:"Users"},{id:"roles",label:"Superadmin Roles"},{id:"support",label:"Support Tickets"},
  {id:"subscriptions",label:"Subscriptions & Billing"},{id:"payments",label:"Payment Reviews"},{id:"plans",label:"Subscription Plans"},
  {id:"notices",label:"Announcements"},{id:"products",label:"Products"},{id:"modules",label:"Solutions & Catalogue"},{id:"globalConfig",label:"Platform Settings"},{id:"partners",label:"Partner Programme"},{id:"featureFlags",label:"Feature Flags"},{id:"maintenance",label:"Maintenance Windows"},{id:"incidents",label:"Incident Management"},{id:"audit",label:"Audit Logs"},{id:"integrations",label:"Integrations"},{id:"operations",label:"System Monitoring"},{id:"knowledge",label:"Knowledge Base"}
];
function localDateTimeValue(value:unknown):string {
  const date=new Date(String(value??""));
  if(Number.isNaN(date.getTime()))return "";
  return new Date(date.getTime()-date.getTimezoneOffset()*60_000).toISOString().slice(0,16);
}
const PLATFORM_ADMIN_ROLES = new Set([
  "root_superadmin", "platform_admin", "security_admin", "cms_admin", "support_admin",
  "developer_api_admin", "maintenance_admin", "incident_commander", "release_manager",
  "analytics_admin", "recruitment_admin",
]);

// Client-side routing is only a presentation guard. The API remains the
// authority for platform permissions; an email address must never confer role.
export function isPlatformAdministratorRole(role: string | null | undefined): boolean {
  return typeof role === "string" && PLATFORM_ADMIN_ROLES.has(role);
}

export function isRootSuperadminRole(role: string | null | undefined): boolean {
  return role === "root_superadmin";
}
const TAB_PERMISSIONS: Record<Tab, string> = {
  overview: "dashboard.read", access: "dashboard.read", security: "security.read", organizations: "organizations.read",
  users: "identity.users.read", roles: "identity.roles.read", subscriptions: "subscriptions.read",
  payments: "payments.read", plans: "subscriptions.manage", notices: "notices.read",
  audit: "audit.read", featureFlags: "feature_flags.read", maintenance: "maintenance.read",
  incidents: "incidents.read", products: "products.read", modules: "modules.read",
  globalConfig: "global_config.read", entitlements: "tenant_entitlements.read",
  support: "support.read", partners: "partners.read", integrations: "integrations.read", operations: "dashboard.read", knowledge: "dashboard.read", website: "notices.read", legal: "legal_documents.manage",
};
export const Route = createFileRoute("/superadmin")({
  // This authenticated administration console depends on browser session state.
  // Render it on the client so browser-only UI dependencies cannot crash SSR.
  ssr: false,
  head: () => pageHead({ title: "Platform administration", description: "Restricted OneCore platform administration.", path: "/superadmin", noindex: true }),
  component: Superadmin,
  errorComponent: SuperadminRouteError,
});

export function SuperadminRouteError({ error, reset }: { error: Error; reset: () => void }) {
  // Keep this fallback independent of SiteLayout/SiteHeader: if a shared shell
  // component caused the original render failure, reusing it here would hide
  // the diagnostic screen behind a second render failure.
  return <main className="flex min-h-screen items-center justify-center bg-background px-4 py-10">
    <section role="alert" className="w-full max-w-2xl rounded-xl border border-destructive/30 bg-card p-6 shadow-sm">
      <div className="flex items-center gap-2 font-semibold"><ShieldAlert className="size-5 text-destructive"/> Superadmin page could not be displayed</div>
      <p className="mt-2 text-sm text-muted-foreground">The administration workspace encountered an unexpected rendering error. Your sign-in session has not been cleared. Retry the page or return to the administrator sign-in page.</p>
      <pre className="mt-4 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-muted p-3 text-xs">{error?.message || "Unknown page error"}</pre>
      <div className="mt-4 flex flex-wrap gap-2"><Button onClick={reset}>Try again</Button><Button variant="outline" onClick={() => window.location.assign("/superadmin")}>Reload Superadmin</Button><Button variant="ghost" onClick={() => window.location.assign("/admin/login")}>Administrator sign-in</Button></div>
    </section>
  </main>;
}

export function Superadmin() {
  const [token,setToken]=useState<string|null>(null);
  const qc = useQueryClient();
  const [tab,setTab]=useState<Tab>("overview");
  const [sidebarOpen,setSidebarOpen]=useState(false);
  const [sidebarSearch,setSidebarSearch]=useState("");
  const [dateRange,setDateRange]=useState("30");
  const [reason,setReason]=useState("Administrative action approved");
  const [subscriptionReason,setSubscriptionReason]=useState("");
  const [provision,setProvision]=useState({name:"",slug:"",owner_email:"",industry:"general",country:"KE",currency:"KES",timezone:"Africa/Nairobi",initial_branch_code:"HQ",initial_branch_name:"Head Office",initial_branch_address:"",reason:"Approved customer onboarding"});
  const [selectedOrgId,setSelectedOrgId]=useState("");
  const [organizationSearch,setOrganizationSearch]=useState("");
  const [organizationStatusFilter,setOrganizationStatusFilter]=useState("all");
  const [organizationIndustryFilter,setOrganizationIndustryFilter]=useState("all");
  const [organizationPage,setOrganizationPage]=useState(0);
  const [organizationMemberEdits,setOrganizationMemberEdits]=useState<Record<string,{role:string;branch_scope:string;is_active:boolean}>>({});
  const [lastInvitation,setLastInvitation]=useState("");
  const [branchForm,setBranchForm]=useState({code:"",name:"",address:"",reason:"Approved branch setup"});
  const [invitationForm,setInvitationForm]=useState({email:"",role:"staff",branch_scope:"*",reason:"Approved organization access"});
  const [plan,setPlan]=useState({code:"starter-monthly",name:"Starter",description:"",amount:"0",currency:"KES",interval:"monthly",entitlements:"{}"});
  const [notice,setNotice]=useState({title:"",message:"",severity:"info"});
  const [paymentNote,setPaymentNote]=useState("Settlement confirmed against provider statement");
  const [featureFlag,setFeatureFlag]=useState({flag_key:"",name:"",description:"",scope_type:"global",scope_id:"",is_enabled:false,rollout_percentage:"100",conditions:"{}",reason:"Approved controlled feature rollout"});
  const [maintenance,setMaintenance]=useState({title:"",description:"",mode:"announcement_only",services:"",starts_at:"",ends_at:"",timezone:"Africa/Nairobi",reason:"Scheduled maintenance window"});
  const [maintenanceEditId,setMaintenanceEditId]=useState<number|null>(null);
  const [maintenanceScope,setMaintenanceScope]=useState<Record<string,unknown>>({});
  const [incident,setIncident]=useState({title:"",summary:"",severity:"SEV-3",impact:"",affected_services:"",event_note:"Incident detected and recorded"});
  useEffect(()=>{setToken(getAccessToken());},[]);
  useEffect(()=>{if(typeof window==="undefined")return;const requested=new URLSearchParams(window.location.search).get("tab") as Tab|null;if(requested&&tabs.some(item=>item.id===requested))setTab(requested);},[]);

  const me=useQuery({queryKey:["current-user"],queryFn:api.me,enabled:!!token,retry:false});
  const role=me.data?.platform_role??"";
  const isRootSuperadmin=isRootSuperadminRole(role);
  const isPlatformAdministrator=isPlatformAdministratorRole(role);
  useEffect(()=>{
    if(!me.data||typeof window==="undefined")return;
    const path=window.location.pathname.replace(/\/$/,"")||"/";
    if(isRootSuperadmin&&path==="/admin")window.location.replace("/superadmin");
    else if(!isRootSuperadmin&&path==="/superadmin")window.location.replace("/admin");
  },[me.data?.id,role,isRootSuperadmin]);
  const access=useQuery({queryKey:["superadmin-platform-permissions"],queryFn:()=>apiRequest<Row>("/admin/platform/permissions/me"),enabled:!!token&&isPlatformAdministrator&&me.isSuccess,retry:false});
  const grants=Array.isArray(access.data?.permissions)?access.data.permissions.map(String):[];
  const grantKey=grants.join(",");
  const can=(permission:string)=>grants.includes("*")||grants.includes(permission);
  const visibleTabs=useMemo(()=>{
    const effective = new Set(grantKey.split(",").filter(Boolean));
    return isPlatformAdministrator?tabs.filter(item=>item.id==="knowledge" ? isRootSuperadmin : item.id==="operations" ? ["maintenance.read","incidents.read","integrations.read","security.read"].some(permission=>effective.has("*")||effective.has(permission)) : effective.has("*")||effective.has(TAB_PERMISSIONS[item.id])):[];
  },[isPlatformAdministrator,grantKey]);
  useEffect(()=>{
    const selectHashTab=()=>{const requested=window.location.hash.slice(1) as Tab; if(tabs.some(item=>item.id===requested)&&visibleTabs.some(item=>item.id===requested))setTab(requested);};
    selectHashTab();
    window.addEventListener("hashchange",selectHashTab);
    return ()=>window.removeEventListener("hashchange",selectHashTab);
  },[visibleTabs]);
  useEffect(()=>{if(visibleTabs.length&&!visibleTabs.some(item=>item.id===tab))setTab(visibleTabs[0].id);},[role,tab,visibleTabs]);
  const overview=useQuery({queryKey:["superadmin-overview",dateRange],queryFn:()=>{const end=new Date();const start=new Date(end.getTime()-(Number(dateRange)-1)*24*60*60*1000);return apiRequest<Row>("/admin/platform/overview?date_from="+encodeURIComponent(start.toISOString())+"&date_to="+encodeURIComponent(end.toISOString()));},enabled:!!token&&can("dashboard.read"),retry:false});
  const dashboardOrganizations=useQuery({queryKey:["superadmin-dashboard-organizations"],queryFn:()=>apiRequest<Row[]>("/admin/platform/organizations?limit=5"),enabled:!!token&&tab==="overview"&&can("organizations.read"),retry:false});
  const integrations=useQuery({queryKey:["superadmin-integrations"],queryFn:()=>apiRequest<Row>("/admin/platform/integrations/overview"),enabled:!!token&&(tab==="integrations"||tab==="operations")&&can("integrations.read"),retry:false});
  const operationsStatus=useQuery({queryKey:["superadmin-operations-status"],queryFn:()=>api.status(),enabled:!!token&&tab==="operations",retry:false,refetchInterval:30_000});
  // Platform Operations is a permission-aware aggregation of existing operational APIs.
  // Each request is made only when the current administrator has its server-side grant.
  const operationsMaintenance=useQuery({queryKey:["superadmin-operations-maintenance"],queryFn:()=>apiRequest<Row[]>("/admin/platform/maintenance-windows"),enabled:!!token&&tab==="operations"&&can("maintenance.read"),retry:false});
  const operationsIncidents=useQuery({queryKey:["superadmin-operations-incidents"],queryFn:()=>apiRequest<Row[]>("/admin/platform/incidents"),enabled:!!token&&tab==="operations"&&can("incidents.read"),retry:false});
  const operationsSecurity=useQuery({queryKey:["superadmin-operations-security-events"],queryFn:()=>apiRequest<{items:Row[];total:number}>("/admin/platform/security/events?limit=8"),enabled:!!token&&tab==="operations"&&can("security.read"),retry:false});
  const dashboardTrend = Array.isArray(overview.data?.registration_trend) ? overview.data.registration_trend as Row[] : [];
  const dashboardIndustries = Array.isArray(overview.data?.organizations_by_industry) ? overview.data.organizations_by_industry as Row[] : [];
  const dashboardActivity = Array.isArray(overview.data?.recent_activity) ? overview.data.recent_activity as Row[] : [];
  const dashboardServices = Array.isArray(overview.data?.system_services) ? overview.data.system_services as Row[] : [];
  const securityOverview=useQuery({queryKey:["superadmin-security-overview"],queryFn:()=>apiRequest<Row>("/admin/platform/security/overview"),enabled:!!token&&tab==="security"&&can("security.read"),retry:false});
  const organizations=useQuery({queryKey:["superadmin-organizations"],queryFn:()=>apiRequest<Row[]>("/admin/platform/organizations?limit=100"),enabled:!!token&&tab==="organizations"&&can("organizations.read"),retry:false});
  const filteredOrganizations=useMemo(()=>{
    const needle=organizationSearch.trim().toLowerCase();
    return (organizations.data??[]).filter(row=>{
      const matchesSearch=!needle||[row.name,row.slug,row.industry,row.currency,row.id].some(value=>String(value??"").toLowerCase().includes(needle));
      const matchesStatus=organizationStatusFilter==="all"||(organizationStatusFilter==="active"?row.is_active===true:row.is_active===false);
      const matchesIndustry=organizationIndustryFilter==="all"||String(row.industry??"general")===organizationIndustryFilter;
      return matchesSearch&&matchesStatus&&matchesIndustry;
    });
  },[organizations.data,organizationSearch,organizationStatusFilter,organizationIndustryFilter]);
  const organizationPageSize=25;
  const organizationPageRows=filteredOrganizations.slice(organizationPage*organizationPageSize,(organizationPage+1)*organizationPageSize);
  const organizationIndustryOptions=Array.from(new Set((organizations.data??[]).map(row=>String(row.industry??"general")))).sort();

  const organizationProfile=useQuery({queryKey:["superadmin-organization-profile",selectedOrgId],queryFn:()=>apiRequest<Row>(`/admin/platform/organizations/${selectedOrgId}`),enabled:!!token&&tab==="organizations"&&!!selectedOrgId&&can("organizations.read"),retry:1});
  const organizationBranches=useQuery({queryKey:["superadmin-organization-branches",selectedOrgId],queryFn:()=>apiRequest<unknown>(`/admin/platform/organizations/${selectedOrgId}/branches`),enabled:!!token&&tab==="organizations"&&!!selectedOrgId&&can("organizations.read"),retry:1});
  const organizationInvitations=useQuery({queryKey:["superadmin-organization-invitations",selectedOrgId],queryFn:()=>apiRequest<unknown>(`/admin/platform/organizations/${selectedOrgId}/invitations`),enabled:!!token&&tab==="organizations"&&!!selectedOrgId&&can("organizations.read"),retry:1});
  const organizationMembers=useQuery({queryKey:["superadmin-organization-members",selectedOrgId],queryFn:()=>apiRequest<{items:Row[];total:number;has_more:boolean}>(`/admin/platform/organizations/${selectedOrgId}/members?limit=100&offset=0`),enabled:!!token&&tab==="organizations"&&!!selectedOrgId&&can("organizations.read"),retry:1});
  const users=useQuery({queryKey:["superadmin-users"],queryFn:()=>apiRequest<Row[]>("/admin/platform/users"),enabled:!!token&&(tab==="users"||tab==="roles")&&can("identity.users.read"),retry:false});
  const roles=useQuery({queryKey:["superadmin-roles"],queryFn:()=>apiRequest<Row[]>("/admin/platform/roles"),enabled:!!token&&tab==="roles"&&can("identity.roles.read"),retry:false});
  const subscriptions=useQuery({queryKey:["superadmin-subscriptions"],queryFn:()=>apiRequest<Row[]>("/admin/platform/subscriptions"),enabled:!!token&&tab==="subscriptions"&&can("subscriptions.read"),retry:false});
  const subscriptionChangeRequests=useQuery({queryKey:["superadmin-subscription-change-requests"],queryFn:()=>apiRequest<{items:Row[];total:number}>("/admin/platform/subscription-change-requests?status=pending_review&limit=100"),enabled:!!token&&tab==="subscriptions"&&can("subscriptions.read"),retry:false});
  const payments=useQuery({queryKey:["superadmin-payments"],queryFn:()=>apiRequest<Row[]>("/admin/platform/subscription-payments?status=pending_verification"),enabled:!!token&&tab==="payments"&&can("payments.read"),retry:false});
  const plans=useQuery({queryKey:["superadmin-plans"],queryFn:()=>apiRequest<Row[]>("/admin/platform/subscription-plans"),enabled:!!token&&tab==="plans"&&can("subscriptions.manage"),retry:false});
  const notices=useQuery({queryKey:["superadmin-notices"],queryFn:()=>apiRequest<Row[]>("/admin/notices"),enabled:!!token&&tab==="notices"&&can("notices.read"),retry:false});
  const audit=useQuery({queryKey:["superadmin-audit"],queryFn:()=>apiRequest<Row[]>("/admin/platform/audit?limit=200"),enabled:!!token&&tab==="audit"&&can("audit.read"),retry:false});
  const featureFlags=useQuery({queryKey:["superadmin-feature-flags"],queryFn:()=>apiRequest<Row[]>("/admin/platform/feature-flags"),enabled:!!token&&tab==="featureFlags"&&can("feature_flags.read"),retry:false});
  const maintenanceWindows=useQuery({queryKey:["superadmin-maintenance"],queryFn:()=>apiRequest<Row[]>("/admin/platform/maintenance-windows"),enabled:!!token&&tab==="maintenance"&&can("maintenance.read"),retry:false});
  const incidents=useQuery({queryKey:["superadmin-incidents"],queryFn:()=>apiRequest<Row[]>("/admin/platform/incidents"),enabled:!!token&&tab==="incidents"&&can("incidents.read"),retry:false});
  const products=useQuery({queryKey:["superadmin-products"],queryFn:()=>apiRequest<Row[]>("/admin/platform/products"),enabled:!!token&&tab==="products"&&can("products.read"),retry:false});
  const modules=useQuery({queryKey:["superadmin-modules"],queryFn:()=>apiRequest<Row[]>("/admin/platform/modules"),enabled:!!token&&tab==="modules"&&can("modules.read"),retry:false});
  const globalConfig=useQuery({queryKey:["superadmin-global-config"],queryFn:()=>apiRequest<Row[]>("/admin/platform/global-config"),enabled:!!token&&tab==="globalConfig"&&can("global_config.read"),retry:false});
  const [tenantOrgId,setTenantOrgId]=useState("");
  const tenantEntitlements=useQuery({queryKey:["superadmin-tenant-entitlements",tenantOrgId],queryFn:()=>apiRequest<Row>("/admin/platform/organizations/"+tenantOrgId+"/entitlements"),enabled:!!token&&tab==="entitlements"&&!!tenantOrgId&&can("tenant_entitlements.read"),retry:false});
  const busy=overview.isFetching||access.isFetching||securityOverview.isFetching||operationsStatus.isFetching||operationsMaintenance.isFetching||operationsIncidents.isFetching||operationsSecurity.isFetching||integrations.isFetching||organizations.isFetching||users.isFetching||roles.isFetching||subscriptions.isFetching||subscriptionChangeRequests.isFetching||payments.isFetching||plans.isFetching||notices.isFetching||audit.isFetching||featureFlags.isFetching||maintenanceWindows.isFetching||incidents.isFetching||products.isFetching||modules.isFetching||globalConfig.isFetching||tenantEntitlements.isFetching;
  async function refresh(){await qc.invalidateQueries({queryKey:["superadmin-platform-permissions"]});await qc.invalidateQueries({queryKey:["superadmin-user-permissions"]});await Promise.all(["superadmin-overview","superadmin-organizations","superadmin-users","superadmin-roles","superadmin-subscriptions","superadmin-subscription-change-requests","superadmin-payments","superadmin-plans","superadmin-notices","superadmin-audit","superadmin-feature-flags","superadmin-maintenance","superadmin-incidents","superadmin-products","superadmin-modules","superadmin-global-config","superadmin-tenant-entitlements","superadmin-integrations","superadmin-operations-status","superadmin-operations-maintenance","superadmin-operations-incidents","superadmin-operations-security-events"].map(queryKey=>qc.invalidateQueries({queryKey:[queryKey]})));}

  async function provisionOrganization(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    try{
      const result=await apiRequest<Row>("/admin/platform/organizations",{method:"POST",body:provision});
      setLastInvitation(String(result.invitation_token??""));
      setSelectedOrgId(String(result.id));
      setProvision({...provision,name:"",slug:"",owner_email:""});
      toast.success(result.owner_status==="assigned"?"Organization created and existing owner assigned":"Organization created; owner invitation generated");
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }

  async function createPlatformBranch(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!selectedOrgId)return;
    try{
      await apiRequest(`/admin/platform/organizations/${selectedOrgId}/branches`,{method:"POST",body:branchForm});
      setBranchForm({...branchForm,code:"",name:"",address:""});
      toast.success("Branch created");
      await qc.invalidateQueries({queryKey:["superadmin-organization-branches",selectedOrgId]});
    }catch(error){toast.error(describeApiError(error));}
  }
  async function setPlatformBranchStatus(row:Row){
    const active=Boolean(row.is_active);
    if(!window.confirm(`${active?"Deactivate":"Reactivate"} branch ${String(row.name)}?`))return;
    try{
      await apiRequest(`/admin/platform/organizations/${selectedOrgId}/branches/${String(row.id)}/status`,{method:"PATCH",body:{is_active:!active,reason:reason.trim()||"Approved branch lifecycle action"}});
      await qc.invalidateQueries({queryKey:["superadmin-organization-branches",selectedOrgId]});
      toast.success("Branch status updated");
    }catch(error){toast.error(describeApiError(error));}
  }
  async function createPlatformInvitation(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!selectedOrgId)return;
    try{
      const result=await apiRequest<Row>(`/admin/platform/organizations/${selectedOrgId}/invitations`,{method:"POST",body:invitationForm});
      setLastInvitation(String(result.invitation_token??""));
      setInvitationForm({...invitationForm,email:""});
      toast.success("Invitation created. The token is displayed once below.");
      await qc.invalidateQueries({queryKey:["superadmin-organization-invitations",selectedOrgId]});
    }catch(error){toast.error(describeApiError(error));}
  }
  async function savePlatformOrganizationMember(row:Row){
    if(!selectedOrgId)return;
    const id=String(row.id);
    const current=organizationMemberEdits[id]??{role:String(row.role??"staff"),branch_scope:String(row.branch_scope??"*"),is_active:Boolean(row.is_active)};
    if(!window.confirm(`Save access changes for ${String(row.email??row.full_name??"this member")}?`))return;
    try{
      await apiRequest(`/admin/platform/organizations/${selectedOrgId}/members/${id}`,{method:"PATCH",body:{...current,reason:reason.trim()||"Approved Superadmin organization member access update"}});
      toast.success("Organization member access updated");
      await qc.invalidateQueries({queryKey:["superadmin-organization-members",selectedOrgId]});
      await qc.invalidateQueries({queryKey:["superadmin-organizations"]});
    }catch(error){toast.error(describeApiError(error));}
  }

  async function revokePlatformInvitation(row:Row){
    if(!window.confirm(`Revoke invitation for ${String(row.email)}?`))return;
    try{
      await apiRequest(`/admin/platform/organizations/${selectedOrgId}/invitations/${Number(row.id)}`,{method:"DELETE",body:{reason:reason.trim()||"Invitation revoked by platform administrator"}});
      await qc.invalidateQueries({queryKey:["superadmin-organization-invitations",selectedOrgId]});
      toast.success("Invitation revoked");
    }catch(error){toast.error(describeApiError(error));}
  }
  async function revokeAllSessions(row:Row){
    if(String(row.platform_role)==="root_superadmin")return;
    if(!window.confirm(`Invalidate all active sign-ins for ${String(row.email)}? The account remains active and must sign in again.`))return;
    try{
      await apiRequest(`/admin/platform/users/${Number(row.id)}/sessions/revoke-all`,{method:"POST",body:{reason:reason.trim()||"Security response"}});
      toast.success("All existing sign-ins invalidated");
    }catch(error){toast.error(describeApiError(error));}
  }

  async function setStatus(kind:"organizations"|"users",row:Row){
    const id=Number(row.id);const isActive=Boolean(row.is_active);
    if(kind==="users" && isActive && id===Number(me.data?.id)){toast.error("You cannot suspend your own administrator account.");return;}
    if(kind==="users" && row.platform_role==="root_superadmin"){toast.error("Root Superadmin accounts are protected from ordinary suspension.");return;}
    if(kind==="users" && row.platform_role==="platform_admin" && me.data?.platform_role!=="root_superadmin"){toast.error("Only Root Superadmin can suspend another platform administrator.");return;}
    const entered=window.prompt(`Reason to ${isActive?"suspend":"reactivate"} ${kind==="users"?String(row.email):String(row.name)} (minimum 3 characters):`);
    if(!entered || entered.trim().length<3){toast.error("A meaningful reason is required.");return;}
    if(!window.confirm(`${isActive?"Suspend":"Reactivate"} ${kind==="users"?String(row.email):String(row.name)}?`))return;
    try{await apiRequest(`/admin/platform/${kind}/${id}/status`,{method:"PATCH",body:{is_active:!isActive,reason:entered.trim()}});toast.success("Platform record updated");await refresh();}
    catch(error){toast.error(describeApiError(error));}
  }
  async function changePlatformRole(id:number,platform_role:string){
    if(me.data?.platform_role!=="root_superadmin"){toast.error("Only Root Superadmin can assign platform roles.");return;}
    if(id===Number(me.data?.id)){toast.error("You cannot change your own platform role.");return;}
    const entered=window.prompt("Reason for this platform role change (minimum 3 characters):");
    if(!entered || entered.trim().length<3){toast.error("A meaningful reason is required.");return;}
    if(!window.confirm("Change this user's platform role? Their existing sessions will be invalidated and privileged roles require MFA enrollment or verification."))return;
    try{
      await apiRequest(`/admin/platform/users/${id}/role`,{method:"PATCH",body:{platform_role,reason:entered.trim()}});
      toast.success("Platform role updated. The user must sign in again.");
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }

  async function changeUserPermission(id:number,permission:string,effect:"grant"|"revoke"|"inherit",overrideReason:string){
    try{
      await apiRequest(`/admin/platform/users/${id}/permissions`,{method:"PUT",body:{permission,effect,reason:overrideReason}});
      toast.success(effect==="inherit"?"Permission now follows the assigned role":`Permission ${effect==="grant"?"granted":"revoked"}`);
      await refresh();
      await qc.invalidateQueries({queryKey:["superadmin-user-permissions",id]});
    }catch(error){toast.error(describeApiError(error));}
  }

  async function reviewSubscriptionChange(id:number,decision:"approve"|"reject",changeType:string){
    let paymentReference:string|undefined;
    if(decision==="approve"&&changeType==="upgrade"){
      const reference=window.prompt("Enter the external settlement reference only after independently verifying the upgrade payment:");
      if(!reference||reference.trim().length<4)return;
      paymentReference=reference.trim();
    }
    const note=window.prompt("Enter the review decision note:",reason.trim());
    if(!note||note.trim().length<3)return;
    try{
      await apiRequest("/admin/platform/subscription-change-requests/"+id+"/review",{method:"POST",body:{decision,note:note.trim(),...(decision==="approve"&&changeType==="upgrade"?{payment_method:"bank_transfer",payment_reference:paymentReference}:{})}});
      toast.success(decision==="approve"?"Plan change approved and applied":"Plan change request rejected");
      await refresh();
      await qc.invalidateQueries({queryKey:["superadmin-subscription-change-requests"]});
    }catch(error){toast.error(describeApiError(error));}
  }

  async function reviewPayment(id:number,decision:"verified"|"rejected"){
    try{await apiRequest(`/admin/platform/subscription-payments/${id}/review`,{method:"POST",body:{decision,note:paymentNote}});toast.success("Payment review recorded");await refresh();}
    catch(error){toast.error(describeApiError(error));}
  }
  async function changeSubscriptionLifecycle(row:Row,action:"suspend"|"reactivate"|"cancel"){
    const lifecycleReason=subscriptionReason.trim();
    if(lifecycleReason.length<3){toast.error("Enter a reason of at least three characters");return;}
    if(!window.confirm(action[0].toUpperCase()+action.slice(1)+" subscription #"+String(row.id)+" for "+String(row.organization??"this organization")+"?"))return;
    try{
      await apiRequest("/admin/platform/subscriptions/"+Number(row.id)+"/lifecycle",{method:"POST",body:{action,reason:lifecycleReason}});
      toast.success("Subscription "+action+" recorded");
      await qc.invalidateQueries({queryKey:["superadmin-subscriptions"]});
      await qc.invalidateQueries({queryKey:["superadmin-organizations"]});
      setSubscriptionReason("");
    }catch(error){toast.error(describeApiError(error));}
  }
  async function createPlan(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    try{const entitlements=JSON.parse(plan.entitlements);await apiRequest("/admin/platform/subscription-plans",{method:"POST",body:{...plan,amount:plan.amount,currency:plan.currency,entitlements,is_active:true}});toast.success("Subscription plan created");await refresh();}
    catch(error){toast.error(error instanceof SyntaxError?"Entitlements must be valid JSON":describeApiError(error));}
  }
  async function createNotice(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    try{
      await apiRequest("/admin/notices",{method:"POST",body:{...notice,audience:{}}});
      toast.success("Notice published and delivered to its selected audience.");
      setNotice({title:"",message:"",severity:"info"});
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }
  async function publishNotice(id:number){
    try{await apiRequest(`/admin/notices/${id}/publish`,{method:"POST"});toast.success("Notice published");await refresh();}
    catch(error){toast.error(describeApiError(error));}
  }

  async function createFeatureFlag(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    try{
      const conditions=JSON.parse(featureFlag.conditions);
      await apiRequest("/admin/platform/feature-flags",{method:"POST",body:{...featureFlag,rollout_percentage:Number(featureFlag.rollout_percentage),conditions,scope_id:featureFlag.scope_type==="global"?"":featureFlag.scope_id}});
      toast.success("Feature flag saved");
      setFeatureFlag({...featureFlag,flag_key:"",name:"",description:"",scope_id:"",is_enabled:false});
      await refresh();
    }catch(error){toast.error(error instanceof SyntaxError?"Conditions must be valid JSON":describeApiError(error));}
  }
  async function toggleFeatureFlag(row:Row){
    try{
      await apiRequest(`/admin/platform/feature-flags/${Number(row.id)}`,{method:"PATCH",body:{flag_key:String(row.flag_key),name:String(row.name),description:String(row.description??""),scope_type:String(row.scope_type),scope_id:String(row.scope_id??""),is_enabled:!Boolean(row.is_enabled),rollout_percentage:Number(row.rollout_percentage??100),conditions:row.conditions??{},starts_at:row.starts_at??null,expires_at:row.expires_at??null,reason:reason.trim()||"Emergency feature flag change"}});
      toast.success("Feature flag updated");
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }

  async function completeMaintenanceWindow(id:number){
    const completionReason=window.prompt("Reason for marking this maintenance as completed:");
    if(!completionReason||completionReason.trim().length<3)return;
    try{
      await apiRequest(`/admin/platform/maintenance-windows/${id}/complete?reason=${encodeURIComponent(completionReason.trim())}`,{method:"POST"});
      toast.success("Maintenance window marked completed");
      
      
      
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }

  async function createMaintenanceWindow(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    try{
      const scope={...maintenanceScope};
      if(maintenance.services.trim())scope.services=maintenance.services.split(",").map(v=>v.trim()).filter(Boolean);
      else delete scope.services;
      const title=maintenance.title.trim();
      const reasonText=maintenance.reason.trim();
      const start=new Date(maintenance.starts_at);
      const end=new Date(maintenance.ends_at);
      if(title.length<3){toast.error("Enter a maintenance title with at least 3 characters");return;}
      if(reasonText.length<3){toast.error("Enter a reason with at least 3 characters");return;}
      if(!maintenance.starts_at||Number.isNaN(start.getTime())){toast.error("Choose a valid maintenance start date and time");return;}
      if(!maintenance.ends_at||Number.isNaN(end.getTime())){toast.error("Choose a valid maintenance end date and time");return;}
      if(end<=start){toast.error("Maintenance end time must be later than its start time");return;}
      if(maintenance.mode!=="announcement_only"&&!Object.values(scope).some(values=>Array.isArray(values)&&values.length>0)){toast.error("Restrictive maintenance requires at least one affected service, module, tenant, branch, environment or user group");return;}
      const editingId=maintenanceEditId;
      await apiRequest(editingId?`/admin/platform/maintenance-windows/${editingId}`:"/admin/platform/maintenance-windows",{method:editingId?"PATCH":"POST",body:{title,description:maintenance.description,mode:maintenance.mode,scope,timezone:Intl.DateTimeFormat().resolvedOptions().timeZone||"UTC",starts_at:start.toISOString(),ends_at:end.toISOString(),reason:reasonText}});
      setMaintenanceEditId(null);
      setMaintenanceScope({});
      setMaintenance({title:"",description:"",mode:"announcement_only",services:"",starts_at:"",ends_at:"",timezone:"Africa/Nairobi",reason:"Scheduled maintenance window"});
      toast.success(editingId?"Maintenance window updated":"Maintenance window scheduled");
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }
  async function cancelMaintenanceWindow(id:number){
    if(!window.confirm("Cancel this maintenance window?"))return;
    try{await apiRequest(`/admin/platform/maintenance-windows/${id}/cancel?reason=${encodeURIComponent(reason.trim()||"Maintenance cancelled by authorized administrator")}`,{method:"POST"});toast.success("Maintenance window cancelled");await refresh();}
    catch(error){toast.error(describeApiError(error));}
  }
  async function deleteMaintenanceWindow(id:number){
    const deletionReason=window.prompt("Reason for deleting this maintenance window:");
    if(!deletionReason||deletionReason.trim().length<3)return;
    try{
      await apiRequest(`/admin/platform/maintenance-windows/${id}?reason=${encodeURIComponent(deletionReason.trim())}`,{method:"DELETE"});
      toast.success("Maintenance window deleted");
      
      
      
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }
  async function createIncident(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    try{
      await apiRequest("/admin/platform/incidents",{method:"POST",body:{title:incident.title,summary:incident.summary,severity:incident.severity,impact:incident.impact,affected_services:incident.affected_services.split(",").map(v=>v.trim()).filter(Boolean),event_note:incident.event_note}});
      toast.success("Incident registered");
      setIncident({...incident,title:"",summary:"",impact:"",affected_services:""});
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }
  async function updateIncidentStatus(row:Row,status:"investigating"|"mitigated"|"resolved"|"closed"){
    const event_note=reason.trim()||`Incident status changed to ${status}`;
    try{await apiRequest(`/admin/platform/incidents/${Number(row.id)}`,{method:"PATCH",body:{status,event_note}});toast.success(`Incident moved to ${status}`);await refresh();}
    catch(error){toast.error(describeApiError(error));}
  }


  const securityData=securityOverview.data;
  const securityControls: Array<[string, boolean, string]> = [
    ["Privileged MFA enforcement",Boolean(securityData?.mfa_enforced_for_platform_admins),"Required for every platform administrator role"],
    ["MFA encryption key",Boolean(securityData?.mfa_encryption_key_configured),"Server-side encryption for enrolled MFA factors"],
    ["HTTPS enforcement",Boolean(securityData?.force_https),"Reject insecure production requests"],
    ["Trusted host allowlist",Boolean(securityData?.trusted_hosts_configured),String(Number(securityData?.trusted_host_count)||0)+" configured hostnames"],
    ["CORS origin allowlist",Boolean(securityData?.cors_origins_configured),String(Number(securityData?.cors_origin_count)||0)+" configured origins"],
    ["Shared login rate limiter",Boolean(securityData?.shared_login_rate_limiter),securityData?.shared_login_rate_limiter?"Redis-backed across API instances":"Process-local only; add Redis/WAF for multi-instance protection"],
    ["Account session controls",Boolean(securityData?.session_management_enabled),"Tracked sessions and server-side revocation"],
    ["Security audit trail",Boolean(securityData?.audit_log_enabled),"Platform actions recorded in the audit log"],
  ];
  return <div className="min-h-screen bg-white text-slate-900">
    <div className="flex min-h-screen">
      <aside className={`fixed inset-y-0 left-0 z-50 flex w-72 max-w-[88vw] shrink-0 flex-col border-r border-slate-200 bg-white text-slate-900 shadow-2xl transition-transform duration-200 ${sidebarOpen?"translate-x-0":"-translate-x-full"}`}>
        <div className="flex h-[76px] items-center gap-3 border-b border-slate-200 px-5">
          <div className="grid size-10 place-items-center rounded-xl bg-[#d92332] shadow-sm"><Boxes className="size-6 text-white"/></div>
          <div><p className="text-lg font-bold leading-tight text-slate-900">OneCore</p><p className="text-[11px] text-slate-500">Digital Hub</p></div>
          <button type="button" aria-label="Close navigation" onClick={()=>setSidebarOpen(false)} className="ml-auto rounded-md p-2 text-slate-500 hover:bg-slate-100">×</button>
        </div>
        <div className="border-b border-slate-200 p-3"><div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700"><ShieldCheck className="size-4 text-emerald-600"/> Restricted platform access</div></div>
        <nav aria-label="Superadmin navigation" className="min-h-0 flex-1 space-y-5 overflow-y-auto px-3 py-4">
          <div><p className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.14em] text-slate-400">Main</p>
            <button type="button" onClick={()=>{setTab("overview");setSidebarOpen(false);}} className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm transition ${tab==="overview"?"bg-[#d92332] font-semibold text-white shadow-sm":"text-slate-700 hover:bg-slate-100"}`}><LayoutDashboard className="size-4"/>Dashboard</button>
            <Link to="/admin/corporate" onClick={()=>setSidebarOpen(false)} className="mt-1 flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-semibold text-slate-700 transition hover:bg-rose-50 hover:text-[#b91c2b]"><Building2 className="size-4"/>Corporate Management Suite<span className="ml-auto rounded-full bg-rose-50 px-2 py-0.5 text-[9px] font-bold uppercase text-[#b91c2b]">New</span></Link>
          </div>
          {SUPERADMIN_SIDEBAR_GROUPS.map(group=>{
            const entries=group.items.filter(item=>visibleTabs.some(visible=>visible.id===item.id))
              .filter(item=>!sidebarSearch.trim()||item.label.toLowerCase().includes(sidebarSearch.trim().toLowerCase()));
            if(!entries.length)return null;
            return <div key={group.label}><p className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.12em] text-slate-400">{group.label}</p><div className="space-y-1">{entries.map(item=><button key={group.label+"-"+item.id} type="button" aria-current={tab===item.id?"page":undefined} onClick={()=>{setTab(item.id);setSidebarOpen(false);}} className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[13px] transition ${tab===item.id?"bg-[#d92332] font-semibold text-white shadow-sm":"text-slate-700 hover:bg-slate-100"}`}><span className="grid size-5 shrink-0 place-items-center"><Boxes className="size-4"/></span><span className="min-w-0 flex-1 truncate">{item.label}</span></button>)}</div></div>;
          })}
          {role==="root_superadmin"&&<div><p className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.12em] text-slate-400">Knowledge Base Workspace</p><a href="/superadmin-knowledge-base" className="flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] text-slate-700 hover:bg-slate-100"><FileText className="size-4"/>Manage platform knowledge</a></div>}
          {role==="root_superadmin"&&<div><p className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.12em] text-slate-400">AI & Automation</p><a href="/superadmin-ai-usage" className="flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] text-slate-700 hover:bg-slate-100"><Rocket className="size-4"/>OneCore AI Administration</a></div>}
          {(can("developers.read")||can("developers.manage"))&&<div><p className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.12em] text-slate-400">Developer & API Access</p><a href="/superadmin-developer-access" className="flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] text-slate-700 hover:bg-slate-100"><Wrench className="size-4"/>Developer Access Reviews</a><a href="/superadmin-api-management" className="flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] text-slate-700 hover:bg-slate-100"><Boxes className="size-4"/>Platform API Management</a></div>}
          {role==="root_superadmin"&&<div><p className="mb-2 px-2 text-[10px] font-bold uppercase tracking-[.12em] text-slate-400">Domains & Branding</p><a href="/superadmin-white-label" className="flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] text-slate-700 hover:bg-slate-100"><Globe2 className="size-4"/>Custom Domains & Branding</a></div>}
        </nav>
        <div className="border-t border-slate-200 p-4"><p className="text-xs font-semibold text-slate-800">OneCore Digital Hub</p><p className="mt-1 text-[10px] text-slate-500">Secure · Scalable · Reliable</p></div>
      </aside>
      {sidebarOpen&&<button type="button" aria-label="Close navigation overlay" onClick={()=>setSidebarOpen(false)} className="fixed inset-0 z-40 bg-slate-950/55"/>}
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex min-h-[76px] flex-wrap items-center gap-3 border-b border-slate-200 bg-white/95 px-4 py-3 shadow-sm backdrop-blur sm:px-6">
          <button type="button" aria-label="Open navigation" onClick={()=>setSidebarOpen(true)} className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50"><LayoutDashboard className="size-4"/></button>
          <div className="min-w-0 flex-1"><p className="text-[10px] font-semibold uppercase tracking-[.14em] text-[#d92332]">OneCore Digital Hub</p><h1 className="truncate text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">Superadmin Dashboard</h1><p className="hidden text-xs text-slate-500 sm:block">Complete platform control. Real-time insights. Enterprise-grade administration.</p></div>
          <div className="relative hidden w-56 md:block"><Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400"/><input aria-label="Search dashboard navigation" placeholder="Search sections…" value={sidebarSearch} onChange={event=>setSidebarSearch(event.target.value)} className="h-10 w-full rounded-full border border-slate-200 bg-slate-50 pl-9 pr-3 text-xs outline-none focus:border-[#d92332]"/></div>
          <span className="inline-flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700"><span className="size-2 rounded-full bg-emerald-500"/>{overview.isSuccess?"API connected":"Checking API"}</span>
          <button type="button" aria-label="Open announcements" title="Announcements" onClick={()=>setTab("notices")} className="relative grid size-10 place-items-center rounded-full border border-slate-200 bg-white text-slate-600 hover:bg-rose-50"><Bell className="size-4"/><span className="absolute right-2 top-2 size-2 rounded-full bg-[#d92332]"/></button>
          <div className="hidden items-center gap-2 rounded-full border border-slate-200 px-3 py-2 text-xs text-slate-600 sm:flex"><span className="grid size-7 place-items-center rounded-full bg-rose-50 font-bold text-[#d92332]">{String(me.data?.full_name??"S").slice(0,1).toUpperCase()}</span><span className="max-w-28 truncate">{String(me.data?.full_name??"Superadmin")}</span></div><button type="button" onClick={()=>{api.logout();window.location.assign("/");}} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#b91c2b] transition hover:bg-rose-50" aria-label="Log out"><LogOut className="size-4"/>Log out</button>
        </header>
        <main className="min-w-0 px-3 py-5 sm:px-5 lg:px-7">

    {tab!=="overview"&&<>
    <section className="relative isolate overflow-hidden rounded-2xl border border-slate-800 bg-[#0b0d10] px-5 py-8 text-white shadow-xl sm:px-8 sm:py-10">
      <div className="pointer-events-none absolute -right-16 -top-24 -z-10 size-80 rounded-full bg-[#d92332]/15 blur-3xl"/>
      <div className="pointer-events-none absolute -bottom-28 left-1/3 -z-10 size-72 rounded-full bg-[#d92332]/10 blur-3xl"/>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-[#ff9ca5]"><ShieldCheck className="size-4"/> OneCore governance</div>
        <span className="inline-flex items-center gap-2 rounded-full border border-emerald-300/25 bg-emerald-300/10 px-3 py-1.5 text-xs font-medium text-emerald-100"><span className="size-2 rounded-full bg-emerald-300"/> Restricted platform access</span>
      </div>
      <div className="mt-7 max-w-3xl">
        <p className="text-sm font-medium text-slate-300">{role==="root_superadmin"?"Root Superadmin workspace":"Platform administrator workspace"}</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl lg:text-5xl">Platform command centre</h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-300 sm:text-base">Govern identity, customer organizations, commercial operations, security and service continuity from one audited control plane.</p>
      </div>
      <div className="mt-7 flex flex-wrap items-center gap-2 text-xs text-slate-300">
        <span className="rounded-lg border border-white/10 bg-white/5 px-3 py-2">Identity: {me.data?.email??"Verifying…"}</span>
        <span className="rounded-lg border border-white/10 bg-white/5 px-3 py-2">Authority: {role||"Verifying"}</span>
        <span className="rounded-lg border border-white/10 bg-white/5 px-3 py-2">MFA protected</span>
      </div>
    </section>
    </>}
    <Section>
      {!token?<EmptyNotice title="Administrator sign-in required" body="Sign in with an authorized platform administrator account. Customer accounts cannot access this area. The administrator sign-in address is intentionally not linked from the workspace."/>:
      me.isPending?<div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Verifying your privileged account…</div>:
      isPlatformAdministrator&&access.isPending?<div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Loading your platform permissions…</div>:
      me.isError||access.isError||visibleTabs.length===0?<div role="alert" className="rounded-xl border border-destructive/30 bg-card p-6"><div className="flex items-center gap-2 font-semibold"><ShieldAlert className="size-5 text-destructive"/> Access denied</div><p className="mt-2 text-sm text-muted-foreground">{access.isError?describeApiError(access.error):"This account does not have an authorized platform operations role or permission for this area. Contact the Root Superadmin if access is required."}</p></div>:
      tab==="overview"&&overview.isPending?<div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">Loading platform analytics…</div>:
      tab==="overview"&&overview.isError?<div role="alert" className="rounded-xl border border-destructive/30 bg-card p-6"><div className="flex items-center gap-2 font-semibold"><ShieldAlert className="size-5 text-destructive"/> Access denied or API unavailable</div><p className="mt-2 text-sm text-muted-foreground">{describeApiError(overview.error)}</p><p className="mt-2 text-xs text-muted-foreground">Backend platform role and MFA requirements determine access. Hiding this URL is not a security control.</p></div>:
      <div className="space-y-6">
        {tab!=="overview"&&<div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card px-4 py-3 shadow-sm">
          <div><p className="text-sm font-semibold">Platform operations</p><p className="text-xs text-muted-foreground">Live database · changes are permission-checked and audited</p></div>
          <Button variant="outline" size="sm" onClick={refresh} disabled={busy}><RefreshCw className={busy?"mr-2 size-4 animate-spin":"mr-2 size-4"}/> Refresh data</Button>
        </div>}
        
        {tab!=="overview"&&<div className="flex items-center justify-between gap-3">
          <div><p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Workspace / {tabs.find(item=>item.id===tab)?.label??"Overview"}</p><h2 className="mt-1 text-xl font-semibold tracking-tight">{tabs.find(item=>item.id===tab)?.label}</h2></div>
          <span className="hidden rounded-full border px-3 py-1 text-xs text-muted-foreground sm:inline-flex">{visibleTabs.length} authorized sections</span>
        </div>}
        {tab==="knowledge"&&isRootSuperadmin&&<KnowledgeBasePanel audience="platform" />}
        {tab==="website"&&<><PublicWebsitePanel />{can("global_config.manage")&&<HomepageMediaPanel canManage={true}/>}</> }
        {tab==="legal"&&<LegalDocumentsPanel />}
        {tab==="access"&&<div className="rounded-xl border bg-card p-5"><h2 className="font-semibold">Your platform access</h2><p className="mt-2 text-sm text-muted-foreground">Role: <span className="font-mono">{role||"unknown"}</span>. Privileged access is protected by server-verified MFA.</p>{access.isPending?<p className="mt-3 text-sm text-muted-foreground">Loading effective permissions…</p>:access.isError?<p role="alert" className="mt-3 text-sm text-destructive">{describeApiError(access.error)}</p>:<div className="mt-4 flex flex-wrap gap-2">{grants.map(permission=><span key={permission} className="rounded-md border px-2 py-1 text-xs font-mono">{permission==="*"?"All platform permissions":permission}</span>)}</div>}</div>}
        {tab==="security"&&<section className="space-y-5">
          {securityOverview.isPending?<p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">Loading live platform security configuration…</p>:securityOverview.isError?<div role="alert" className="rounded-xl border border-destructive/30 bg-card p-5 text-sm text-destructive">{describeApiError(securityOverview.error)}</div>:<>
            <div className="rounded-xl border bg-card p-5"><div className="flex items-center gap-3"><ShieldCheck className="size-5 text-primary"/><div><h2 className="font-semibold">Platform security controls</h2><p className="text-sm text-muted-foreground">Live configuration checks from the OneCore API. Secrets are never returned to this page.</p></div></div>
              <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {securityControls.map((controls)=><article key={String(controls[0])} className="rounded-lg border p-4"><div className="flex items-center justify-between gap-2"><h3 className="text-sm font-medium">{String(controls[0])}</h3><span className={"rounded-full px-2 py-1 text-xs "+(controls[1]?"bg-emerald-500/10 text-emerald-700":"bg-amber-500/10 text-amber-700")}>{controls[1]?"Enabled":"Needs attention"}</span></div><p className="mt-2 text-xs text-muted-foreground">{String(controls[2])}</p></article>)}
              </div>
              <p className="mt-4 text-xs text-muted-foreground">Environment: {String(securityOverview.data.environment||"unknown")} · Login limit: {Number(securityOverview.data.login_rate_limit_attempts)||0} attempts per {Number(securityOverview.data.login_rate_limit_window_seconds)||0} seconds.</p>
            </div>
            <div className="rounded-xl border bg-card p-5"><h2 className="font-semibold">Security administration</h2><p className="mt-2 text-sm text-muted-foreground">Only Root Superadmin can assign or revoke subordinate platform administrator roles. Security Admin accounts receive only the security permissions granted by their role and any Root-approved overrides.</p><Button className="mt-3" variant="outline" onClick={()=>setTab("users")}>Manage administrator accounts</Button></div>
          </>}
        </section>}
        {tab==="overview"&&<div className="min-w-0">
          {overview.isPending?<div className="rounded-xl border bg-white p-8 text-sm text-slate-500">Loading live platform metrics…</div>:overview.isError?<div role="alert" className="rounded-xl border border-red-200 bg-white p-6 text-sm text-red-700">{describeApiError(overview.error)}</div>:<>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div><h2 className="text-xl font-bold tracking-tight text-slate-900">Superadmin Dashboard</h2><p className="text-xs text-slate-500">Manage the OneCore platform, organizations and system operations.</p></div>
              <label className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700">Date range<select aria-label="Dashboard date range" value={dateRange} onChange={event=>setDateRange(event.target.value)} className="bg-transparent font-semibold outline-none"><option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last 365 days</option></select></label>
              <div className="flex items-center gap-2"><span className="rounded-full bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700"><span className="mr-2 inline-block size-2 rounded-full bg-emerald-500"/>API {overview.isSuccess?"Connected":"Checking"}</span><Button variant="outline" size="sm" onClick={refresh} disabled={busy}><RefreshCw className={busy?"mr-2 size-4 animate-spin":"mr-2 size-4"}/>Refresh</Button></div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-4">
              <DashboardMetric icon={<Building2 className="size-5"/>} label="Total Organizations" value={overview.data.organizations??"—"} sub={String(overview.data.active_organizations??0)+" active organizations"} tone="blue"/>
              <DashboardMetric icon={<Boxes className="size-5"/>} label="Active Modules" value={overview.data.enabled_modules??"—"} sub="Across organizations" tone="green"/>
              <DashboardMetric icon={<Users className="size-5"/>} label="Total Users" value={overview.data.users??"—"} sub={String(overview.data.active_users??0)+" active users"} tone="purple"/>
              <DashboardMetric icon={<ShieldCheck className="size-5"/>} label="System Uptime" value={overview.data.system_uptime_percent==null?"Not reported":String(overview.data.system_uptime_percent)+"%"} sub={overview.data.system_uptime_percent==null?"Uptime telemetry is not exposed by the current API":"Verified uptime telemetry"} tone="orange"/>
            </div>
            <div className="mt-4 grid min-w-0 gap-4 2xl:grid-cols-[minmax(0,1fr)_minmax(280px,0.48fr)_220px]">
              <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm 2xl:col-span-2">
                <div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="font-bold text-slate-900">Platform Overview</h3><p className="text-xs text-slate-500">Organization and user registration trend returned by the platform API</p></div><div className="flex flex-wrap gap-3 text-xs"><span className="flex items-center gap-1.5"><i className="size-2 rounded-full bg-[#d92332]"/>Organizations</span><span className="flex items-center gap-1.5"><i className="size-2 rounded-full bg-emerald-500"/>Active users / registrations</span></div></div>
                {!dashboardTrend.length?<p className="mt-8 rounded-lg bg-slate-50 p-6 text-sm text-slate-500">Trend data is not currently available from the API.</p>:<div className="mt-4">
                  {(()=>{const values=dashboardTrend.flatMap(point=>[Number(point.organizations??0),Number(point.users??0)]);const max=Math.max(1,...values);const width=720;const height=190;const x=(i:number)=>dashboardTrend.length===1?width/2:24+i*(width-48)/(dashboardTrend.length-1);const y=(v:number)=>height-22-(v/max)*(height-42);const org=dashboardTrend.map((point,i)=>x(i)+","+y(Number(point.organizations??0))).join(" ");const users=dashboardTrend.map((point,i)=>x(i)+","+y(Number(point.users??0))).join(" ");return <div className="w-full overflow-x-auto"><svg viewBox="0 0 720 210" role="img" aria-label="Platform organization and user trend line chart" className="h-auto min-w-[520px] w-full"><defs><linearGradient id="org-area" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#2563eb" stopOpacity=".16"/><stop offset="100%" stopColor="#2563eb" stopOpacity="0"/></linearGradient></defs>{[0,1,2,3,4].map(t=><g key={t}><line x1="24" x2="696" y1={18+t*39} y2={18+t*39} stroke="#e2e8f0" strokeWidth="1"/><text x="3" y={22+t*39} fill="#64748b" fontSize="10">{Math.round(max*(4-t)/4).toLocaleString()}</text></g>)}<polygon points={"24,188 "+org+" 696,188"} fill="url(#org-area)"/><polyline points={org} fill="none" stroke="#2563eb" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/><polyline points={users} fill="none" stroke="#10b981" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round"/>{dashboardTrend.map((point,i)=><g key={String(point.date??i)}><circle cx={x(i)} cy={y(Number(point.organizations??0))} r="4" fill="white" stroke="#2563eb" strokeWidth="2"/><circle cx={x(i)} cy={y(Number(point.users??0))} r="4" fill="white" stroke="#10b981" strokeWidth="2"/><text x={x(i)} y="204" textAnchor="middle" fill="#64748b" fontSize="10">{point.date?new Date(String(point.date)+"T00:00:00").toLocaleDateString(undefined,{month:"short",day:"numeric"}):""}</text></g>)}</svg></div>})()}
                </div>}
              </section>
              <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="flex items-center justify-between gap-2"><div><h3 className="font-bold text-slate-900">Module Adoption</h3><p className="text-xs text-slate-500">Live catalogue / entitlement data</p></div><button type="button" onClick={()=>setTab("entitlements")} className="text-xs font-semibold text-[#d92332]">View Details →</button></div>
                {(()=>{const adoption=rowsFrom(overview.data.module_adoption);const colors=["#2563eb","#f59e0b","#10b981","#8b5cf6","#ef4444","#06b6d4"];const avg=adoption.length?Math.round(adoption.reduce((sum,item)=>sum+Number(item.percentage??item.adoption_percent??0),0)/adoption.length):null;let offset=0;return adoption.length?<><div className="mt-5 flex flex-wrap items-center gap-4"><div className="relative mx-auto grid size-32 shrink-0 place-items-center rounded-full" style={{background:"conic-gradient("+adoption.map((item,i)=>{const value=Math.max(0,Number(item.percentage??item.adoption_percent??0));const from=offset;offset+=value;return colors[i%colors.length]+" "+from+"% "+Math.min(100,offset)+"%"}).join(",")+")"}}><div className="grid size-20 place-items-center rounded-full bg-white text-center"><strong className="text-xl text-slate-900">{avg}%</strong><span className="text-[10px] text-slate-500">Average adoption</span></div></div><div className="min-w-0 flex-1 space-y-2">{adoption.slice(0,7).map((item,i)=><div key={String(item.module_key??item.name??i)} className="flex items-center justify-between gap-2 text-xs"><span className="flex min-w-0 items-center gap-2"><i className="size-2 shrink-0 rounded-full" style={{background:colors[i%colors.length]}}/><span className="truncate">{String(item.name??item.module_name??item.module_key??"Module")}</span></span><strong>{Number(item.percentage??item.adoption_percent??0)}%</strong></div>)}</div></div></>:<div className="mt-5 rounded-lg bg-slate-50 p-4 text-sm text-slate-500">Module adoption breakdown is not yet supplied by the API. No sample percentages are displayed.</div>})()}
              </section>
              <aside className="row-span-2 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <h3 className="rounded-lg bg-[#0b0d10] px-3 py-3 text-base font-bold text-white">Key Features at a Glance</h3>
                <div className="mt-3 divide-y divide-slate-100">{[{title:"Platform Control",desc:"Manage organizations, integrated solutions and subscriptions.",icon:<Building2 className="size-4"/> ,tab:"organizations" as Tab},{title:"Advanced Security",desc:"Roles, permissions and MFA protection.",icon:<ShieldCheck className="size-4"/>,tab:"security" as Tab},{title:"Real-Time Insights",desc:"Monitor usage, adoption and system health.",icon:<TrendingUp className="size-4"/>,tab:"operations" as Tab},{title:"Complete Audit",desc:"Track administrative activity and compliance.",icon:<ScrollText className="size-4"/>,tab:"audit" as Tab},{title:"Developer Tools",desc:"Integrations, APIs and webhooks.",icon:<Wrench className="size-4"/>,tab:"integrations" as Tab},{title:"Reliable Operations",desc:"Review API, database and incident health.",icon:<Server className="size-4"/>,tab:"operations" as Tab}].map(feature=><button key={feature.title} type="button" onClick={()=>setTab(feature.tab)} className="flex w-full items-start gap-3 py-4 text-left hover:bg-rose-50/60"><span className="grid size-9 shrink-0 place-items-center rounded-full bg-rose-50 text-[#d92332]">{feature.icon}</span><span><strong className="block text-xs text-slate-900">{feature.title}</strong><span className="mt-1 block text-[11px] leading-4 text-slate-500">{feature.desc}</span></span></button>)}</div>
              </aside>
              <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="flex items-center justify-between gap-2"><h3 className="font-bold text-slate-900">Recent Organizations</h3><button type="button" onClick={()=>setTab("organizations")} className="text-xs font-semibold text-[#d92332]">View All →</button></div>
                {dashboardOrganizations.isPending?<p className="mt-4 text-sm text-slate-500">Loading organizations…</p>:dashboardOrganizations.isError?<p className="mt-4 text-xs text-red-600">{describeApiError(dashboardOrganizations.error)}</p>:!dashboardOrganizations.data?.length?<p className="mt-4 text-sm text-slate-500">No organizations are available to display.</p>:<div className="mt-3 overflow-x-auto"><table className="w-full min-w-[440px] text-left text-xs"><thead className="bg-slate-50 text-slate-600"><tr>{["Organization","Modules","Status","Created"].map(label=><th key={label} className="px-2 py-2">{label}</th>)}</tr></thead><tbody>{dashboardOrganizations.data.slice(0,5).map((org,index)=><tr key={String(org.id??index)} className="border-b border-slate-100"><td className="px-2 py-3 font-semibold text-slate-800">{String(org.name??"Organization")}</td><td className="px-2 py-3">{Array.isArray(org.modules)?org.modules.map(String).join(", "):"—"}</td><td className="px-2 py-3"><span className={org.is_active===true?"font-semibold text-emerald-600":"font-semibold text-amber-600"}>{org.is_active===true?"Active":"Inactive"}</span></td><td className="px-2 py-3 whitespace-nowrap">{org.created_at?new Date(String(org.created_at)).toLocaleDateString():"—"}</td></tr>)}</tbody></table></div>}
              </section>
              <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="flex items-center justify-between gap-2"><h3 className="font-bold text-slate-900">System Activities</h3><button type="button" onClick={()=>setTab("audit")} className="text-xs font-semibold text-[#d92332]">View All →</button></div>
                {!dashboardActivity.length?<p className="mt-4 text-sm text-slate-500">No persisted platform activity is available.</p>:<div className="mt-3 space-y-3">{dashboardActivity.slice(0,5).map((item,index)=><div key={String(item.id??index)} className="flex gap-3 border-b border-slate-100 pb-3 last:border-0"><span className="grid size-7 shrink-0 place-items-center rounded-full bg-rose-50 text-[#d92332]"><Activity className="size-4"/></span><div className="min-w-0"><p className="text-xs font-semibold text-slate-800">{String(item.action??"Platform event").replaceAll("."," · ").replaceAll("_"," ")}</p><p className="truncate text-[11px] text-slate-500">{String(item.actor??"System")} · {String(item.resource_type??"")}</p><p className="text-[10px] text-slate-400">{item.created_at?new Date(String(item.created_at)).toLocaleString():"Time unavailable"}</p></div></div>)}</div>}
              </section>
              <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <h3 className="font-bold text-slate-900">Quick Actions</h3><div className="mt-3 grid gap-2">{[{label:"Manage Organizations",tab:"organizations" as Tab,icon:<Building2 className="size-4"/>},{label:"Manage Solutions & Catalogue",tab:"modules" as Tab,icon:<Boxes className="size-4"/>},{label:"View Audit Logs",tab:"audit" as Tab,icon:<FileText className="size-4"/>},{label:"System Settings",tab:"globalConfig" as Tab,icon:<Settings className="size-4"/>}].filter(action=>visibleTabs.some(item=>item.id===action.tab)).map((action,index)=><button key={action.tab} type="button" onClick={()=>setTab(action.tab)} className={"flex items-center gap-2 rounded-lg border px-3 py-2.5 text-left text-xs font-semibold "+(index===0?"border-rose-200 bg-rose-50 text-[#b91c2b]":"border-slate-200 bg-slate-50 text-slate-700")}>{action.icon}{action.label}<ArrowUpRight className="ml-auto size-3"/></button>)}</div>
              </section>
            </div>
            <section className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-100 bg-rose-50 px-4 py-3"><div className="flex items-center gap-3"><span className="grid size-9 place-items-center rounded-full bg-[#d92332] text-white"><ShieldCheck className="size-5"/></span><div><p className="text-sm font-bold text-[#b91c2b]">Platform Security Status: {dashboardServices.length&&dashboardServices.every(service=>String(service.status)==="healthy")?"Secure":"Review required"}</p><p className="text-xs text-slate-600">{dashboardServices.length&&dashboardServices.every(service=>String(service.status)==="healthy")?"All reported services are healthy.":"Some services are unverified or require attention. Review System Monitoring."}</p></div></div><button type="button" onClick={()=>setTab("operations")} className="rounded-full bg-emerald-500 p-2 text-white" aria-label="Review platform security status"><CheckCircle2 className="size-5"/></button></section>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <DashboardMetric icon={<LifeBuoy className="size-5"/>} label="Open Support Tickets" value={overview.data.open_support_tickets??"—"} sub="Live support queue" tone="orange"/>
              <DashboardMetric icon={<Bell className="size-5"/>} label="Unanswered Tickets" value={overview.data.unanswered_support_tickets??"—"} sub="Awaiting a support response" tone="purple"/>
              <DashboardMetric icon={<GitBranch className="size-5"/>} label="Active Branches" value={overview.data.active_branches??"—"} sub={String(overview.data.branches??0)+" total branches"} tone="blue"/>
              <DashboardMetric icon={<ShieldAlert className="size-5"/>} label="Security Events (7d)" value={overview.data.security_events_last_7_days??"—"} sub="Persisted security audit events" tone="green"/>
            </div>
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs text-slate-500"><span><Clock3 className="mr-1 inline size-3"/> Live platform metrics · activity from persisted audit records</span><span>Active memberships: <strong className="text-slate-800">{Number(overview.data.memberships??0).toLocaleString()}</strong></span></div>
          </>}
        </div>}
        {tab==="organizations"&&<div className="space-y-5">
          {can("organizations.manage")&&<form onSubmit={provisionOrganization} className="rounded-xl border bg-card p-5 space-y-3">
            <h2 className="font-semibold">Provision an organization</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-sm">Organization name<input required minLength={2} value={provision.name} onChange={e=>setProvision({...provision,name:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="text-sm">Unique URL slug<input required pattern="[a-z0-9]+(-[a-z0-9]+)*" value={provision.slug} onChange={e=>setProvision({...provision,slug:e.target.value.toLowerCase()})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="text-sm">Initial owner email<input required type="email" value={provision.owner_email} onChange={e=>setProvision({...provision,owner_email:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="text-sm">Industry<input value={provision.industry} onChange={e=>setProvision({...provision,industry:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="text-sm">Country code<input required maxLength={2} value={provision.country} onChange={e=>setProvision({...provision,country:e.target.value.toUpperCase()})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="text-sm">Currency<input required maxLength={3} value={provision.currency} onChange={e=>setProvision({...provision,currency:e.target.value.toUpperCase()})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="text-sm">Timezone<input required value={provision.timezone} onChange={e=>setProvision({...provision,timezone:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="text-sm">Initial branch code (optional)<input value={provision.initial_branch_code} onChange={e=>setProvision({...provision,initial_branch_code:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="text-sm">Initial branch name<input value={provision.initial_branch_name} onChange={e=>setProvision({...provision,initial_branch_name:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
              <label className="text-sm sm:col-span-2">Reason<input required minLength={3} value={provision.reason} onChange={e=>setProvision({...provision,reason:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
            </div>
            <Button type="submit">Create organization</Button>
          </form>}
          {lastInvitation&&<div className="rounded-lg border p-4"><p className="text-sm font-medium">One-time invitation token — copy it now</p><code className="mt-2 block break-all text-xs">{lastInvitation}</code><Button className="mt-2" size="sm" variant="outline" onClick={()=>navigator.clipboard.writeText(lastInvitation)}>Copy invitation token</Button></div>}
          <section className="rounded-xl border bg-card p-4"><h2 className="font-semibold">Search and filter organisations</h2><div className="mt-3 grid gap-3 sm:grid-cols-3"><input aria-label="Search organisations" placeholder="Name, slug, industry or ID" value={organizationSearch} onChange={event=>{setOrganizationSearch(event.target.value);setOrganizationPage(0);}} className="h-10 rounded-md border bg-background px-3 text-sm"/><select aria-label="Filter organisation status" value={organizationStatusFilter} onChange={event=>{setOrganizationStatusFilter(event.target.value);setOrganizationPage(0);}} className="h-10 rounded-md border bg-background px-3 text-sm"><option value="all">All statuses</option><option value="active">Active</option><option value="suspended">Suspended</option></select><select aria-label="Filter organisation industry" value={organizationIndustryFilter} onChange={event=>{setOrganizationIndustryFilter(event.target.value);setOrganizationPage(0);}} className="h-10 rounded-md border bg-background px-3 text-sm"><option value="all">All industries</option>{organizationIndustryOptions.map(value=><option key={value} value={value}>{value}</option>)}</select></div><p className="mt-2 text-xs text-muted-foreground">{filteredOrganizations.length} matching organisations · page {organizationPage+1} of {Math.max(1,Math.ceil(filteredOrganizations.length/organizationPageSize))}</p></section>
          <DataPanel title="Customer organisations" query={{...organizations,data:organizationPageRows}} columns={["id","name","slug","industry","currency","member_count","is_active"]} action={can("organizations.read")?(row)=><div className="flex flex-wrap gap-2">{can("organizations.manage")&&<Button size="sm" variant="outline" onClick={()=>setStatus("organizations",row)}>{row.is_active?"Suspend":"Reactivate"}</Button>}<Button size="sm" variant="outline" onClick={()=>setSelectedOrgId(String(row.id))}>Open organization profile</Button></div>:undefined}/>
          <div className="flex justify-end gap-2"><Button size="sm" variant="outline" disabled={organizationPage===0} onClick={()=>setOrganizationPage(value=>Math.max(0,value-1))}>Previous</Button><Button size="sm" variant="outline" disabled={(organizationPage+1)*organizationPageSize>=filteredOrganizations.length} onClick={()=>setOrganizationPage(value=>value+1)}>Next</Button></div>
          {selectedOrgId&&<div className="rounded-xl border bg-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="font-semibold">Tenant lifecycle · {String(organizations.data?.find(row=>String(row.id)===selectedOrgId)?.name??selectedOrgId)}</h2><Button size="sm" variant="ghost" onClick={()=>setSelectedOrgId("")}>Close</Button></div>
            <OrganizationProfileSummary query={organizationProfile} onRetry={()=>void organizationProfile.refetch()}/>

            {can("organizations.manage")&&organizationProfile.data&&<OrganizationProfileEditor profile={organizationProfile.data} onSaved={()=>{void organizationProfile.refetch();void organizations.refetch();}}/>}
            {can("organizations.manage")&&organizationProfile.data&&<OrganizationModuleActivationEditor profile={organizationProfile.data} can={can} isRoot={role==="root_superadmin"} onSaved={()=>{void organizationProfile.refetch();void organizations.refetch();}}/>}
            {can("tenant_entitlements.read")&&<section className="space-y-3 border-t pt-4"><h3 className="font-semibold">Products & modules for this organization</h3><p className="text-sm text-muted-foreground">Review the organization's effective plan and enable or disable individual licensed products and modules. Backend entitlements remain enforced on business APIs.</p><CatalogControls tab="entitlements" can={can} initialOrgId={selectedOrgId}/></section>}
            {can("organizations.manage")&&<form onSubmit={createPlatformBranch} className="grid gap-2 sm:grid-cols-4"><input required placeholder="Branch code" value={branchForm.code} onChange={e=>setBranchForm({...branchForm,code:e.target.value})} className="h-10 rounded-md border bg-background px-3"/><input required placeholder="Branch name" value={branchForm.name} onChange={e=>setBranchForm({...branchForm,name:e.target.value})} className="h-10 rounded-md border bg-background px-3"/><input placeholder="Address" value={branchForm.address} onChange={e=>setBranchForm({...branchForm,address:e.target.value})} className="h-10 rounded-md border bg-background px-3"/><Button type="submit">Add branch</Button></form>}
            {organizationBranches.isPending?<p className="text-sm text-muted-foreground">Loading branches…</p>:organizationBranches.isError?<div role="alert" className="rounded-md border border-destructive/30 p-3 text-sm text-destructive">{describeApiError(organizationBranches.error)} <Button size="sm" variant="outline" className="ml-2" onClick={()=>void organizationBranches.refetch()}>Retry</Button></div>:<div className="space-y-2"><h3 className="text-sm font-medium">Branches</h3>{rowsFrom(organizationBranches.data).map(row=><div key={String(row.id)} className="flex items-center justify-between gap-2 rounded-md border p-2 text-sm"><span>{String(row.code??"—")} · {String(row.name??"Unnamed branch")} <span className="text-muted-foreground">({row.is_active?"active":"inactive"})</span></span>{can("organizations.manage")&&<Button size="sm" variant="outline" onClick={()=>setPlatformBranchStatus(row)}>{row.is_active?"Deactivate":"Reactivate"}</Button>}</div>)}{rowsFrom(organizationBranches.data).length===0&&<p className="text-sm text-muted-foreground">No branches have been created for this organization.</p>}</div>}
            {can("organizations.manage")&&<form onSubmit={createPlatformInvitation} className="grid gap-2 sm:grid-cols-4"><input required type="email" placeholder="Invitee email" value={invitationForm.email} onChange={e=>setInvitationForm({...invitationForm,email:e.target.value})} className="h-10 rounded-md border bg-background px-3"/><select value={invitationForm.role} onChange={e=>setInvitationForm({...invitationForm,role:e.target.value})} className="h-10 rounded-md border bg-background px-3">{ORGANIZATION_INVITATION_ROLES.map(role=><option key={role} value={role}>{role}</option>)}</select><input placeholder="Branch scope (* or comma-separated IDs)" value={invitationForm.branch_scope} onChange={e=>setInvitationForm({...invitationForm,branch_scope:e.target.value})} className="h-10 rounded-md border bg-background px-3"/><Button type="submit">Create invitation</Button></form>}
            {organizationInvitations.isPending?<p className="text-sm text-muted-foreground">Loading invitations…</p>:organizationInvitations.isError?<div role="alert" className="rounded-md border border-destructive/30 p-3 text-sm text-destructive">{describeApiError(organizationInvitations.error)} <Button size="sm" variant="outline" className="ml-2" onClick={()=>void organizationInvitations.refetch()}>Retry</Button></div>:<div className="space-y-2"><h3 className="text-sm font-medium">Invitations</h3>{rowsFrom(organizationInvitations.data).map(row=><div key={String(row.id)} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-2 text-sm"><span>{String(row.email??"—")} · {String(row.role??"—")} · expires {String(row.expires_at??"—")}</span>{can("organizations.manage")&&!row.accepted_at&&!row.revoked_at&&<Button size="sm" variant="outline" onClick={()=>revokePlatformInvitation(row)}>Revoke</Button>}</div>)}{rowsFrom(organizationInvitations.data).length===0&&<p className="text-sm text-muted-foreground">No invitations have been created for this organization.</p>}</div>}
            {organizationMembers.isPending?<p className="text-sm text-muted-foreground">Loading organization members…</p>:organizationMembers.isError?<div role="alert" className="rounded-md border border-destructive/30 p-3 text-sm text-destructive">{describeApiError(organizationMembers.error)} <Button size="sm" variant="outline" className="ml-2" onClick={()=>void organizationMembers.refetch()}>Retry</Button></div>:<section className="space-y-3 border-t pt-4"><div><h3 className="font-semibold">Organization members and administrators</h3><p className="text-xs text-muted-foreground">Update tenant roles, active status and branch scope. Branch IDs must belong to this organization; the last active organization administrator is protected.</p><label className="block text-xs">Reason for member access change<input className="mt-1 h-9 w-full rounded-md border bg-background px-2 text-sm" value={reason} onChange={e=>setReason(e.target.value)} minLength={3} maxLength={500}/></label></div>{(organizationMembers.data?.items??[]).map(member=>{const id=String(member.id);const edit=organizationMemberEdits[id]??{role:String(member.role??"staff"),branch_scope:member.role==="org_admin"?"*":String(member.branch_scope??"*"),is_active:Boolean(member.is_active)};const roles=["org_admin","branch_admin","manager","accountant","staff","viewer","teacher","guardian","school_admin","hr_admin","hr_manager","payroll_manager","payroll_approver","payroll_payment","payroll_accounting","sacco_officer","sacco_manager","sacco_kyc_approver","sacco_treasurer","sacco_auditor","sacco_credit_officer","sacco_credit_approver","sacco_guarantor_verifier","developer"];return <div key={id} className="grid gap-2 rounded-lg border p-3 sm:grid-cols-[minmax(160px,1.2fr)_minmax(130px,1fr)_minmax(180px,1.3fr)_auto_auto] sm:items-end"><div className="min-w-0"><p className="truncate text-sm font-medium">{String(member.full_name??"Member")}</p><p className="truncate text-xs text-muted-foreground">{String(member.email??"")}</p></div><label className="text-xs">Role<select disabled={!can("organizations.manage")} className="mt-1 h-9 w-full rounded-md border bg-background px-2 text-sm" value={edit.role} onChange={e=>setOrganizationMemberEdits(current=>({...current,[id]:{...edit,role:e.target.value,branch_scope:e.target.value==="org_admin"?"*":edit.branch_scope}}))}>{roles.map(role=><option key={role} value={role}>{role.replaceAll("_"," ")}</option>)}</select></label><label className="text-xs">Branch scope (* or comma-separated IDs)<input className="mt-1 h-9 w-full rounded-md border bg-background px-2 text-sm" disabled={!can("organizations.manage")||edit.role==="org_admin"} value={edit.branch_scope} onChange={e=>setOrganizationMemberEdits(current=>({...current,[id]:{...edit,branch_scope:e.target.value}}))}/></label><label className="flex items-center gap-2 text-xs"><input type="checkbox" disabled={!can("organizations.manage")} checked={edit.is_active} onChange={e=>setOrganizationMemberEdits(current=>({...current,[id]:{...edit,is_active:e.target.checked}}))}/> Active</label><Button size="sm" disabled={!can("organizations.manage")} onClick={()=>void savePlatformOrganizationMember(member)}>Save</Button></div>})}{organizationMembers.data?.has_more&&<p className="text-xs text-muted-foreground">Showing the first 100 members. The API supports pagination for additional members.</p>}{(organizationMembers.data?.items??[]).length===0&&<p className="text-sm text-muted-foreground">No organization members found.</p>}</section>}
          </div>}
        </div>}
        {tab==="users"&&<><div className="rounded-lg border bg-card p-3"><label className="text-sm">Reason for status changes<input value={reason} onChange={e=>setReason(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label></div><DataPanel title="Platform user accounts" query={users} columns={["id","email","full_name","platform_role","organization_count","is_active"]} action={can("identity.users.manage")?(row)=><div className="flex flex-wrap gap-2"><UserProfileAction row={row} onSave={async(full_name,phone,profileReason)=>{await apiRequest(`/admin/platform/users/${Number(row.id)}/profile`,{method:"PATCH",body:{full_name,phone,reason:profileReason}});toast.success("User profile updated");await qc.invalidateQueries({queryKey:["superadmin-users"]});}}/><Button size="sm" variant="outline" disabled={Number(row.id)===Number(me.data?.id)||row.platform_role==="root_superadmin"||(row.platform_role==="platform_admin"&&me.data?.platform_role!=="root_superadmin")} onClick={()=>setStatus("users",row)}>{row.is_active?"Suspend":"Reactivate"}</Button>{can("security.manage")&&row.platform_role!=="root_superadmin"&&<Button size="sm" variant="outline" onClick={()=>revokeAllSessions(row)}>Revoke all sessions</Button>}</div>:undefined}/></>}
        {tab==="roles"&&<div className="space-y-5">
          <div className="rounded-xl border bg-card p-5">
            <h2 className="font-semibold">Privileged platform role catalogue</h2>
            {roles.isPending?<p className="mt-3 text-sm text-muted-foreground">Loading supported roles…</p>:roles.isError?<p role="alert" className="mt-3 text-sm text-destructive">{describeApiError(roles.error)}</p>:<div className="mt-4 grid gap-3 md:grid-cols-2">{roles.data.map(role=><div key={String(role.code)} className="rounded-lg border p-4"><p className="font-semibold">{String(role.name)}</p><p className="mt-1 text-xs font-mono text-muted-foreground">{String(role.code)}</p><p className="mt-2 text-sm text-muted-foreground">{String(role.scope)}</p><div className="mt-3 flex flex-wrap gap-1">{(Array.isArray(role.permissions)?role.permissions.map(String):[]).map(permission=><span key={permission} className="rounded border px-2 py-1 text-[10px] font-mono">{permission==="*"?"All permissions":permission}</span>)}</div><p className="mt-2 text-xs text-primary">MFA required</p><p className="mt-1 text-xs text-muted-foreground">{role.assignable===true?"Available for assignment":"Not enabled for assignment"}</p></div>)}</div>}
          </div>
          <div className="rounded-lg border bg-card p-3"><p className="text-sm">Role changes require Root Superadmin approval and a reason. Changing a role increments the account authentication version, invalidating existing access tokens.</p><label className="mt-3 block text-sm">Reason for role change<input value={reason} onChange={e=>setReason(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label></div>
          <DataPanel title="Assign platform roles" query={users} columns={["id","email","full_name","platform_role","is_active"]} action={me.data?.platform_role==="root_superadmin"?(row)=><UserRoleAction row={row} roles={roles.data??[]} onSave={(value)=>changePlatformRole(Number(row.id),value)}/>:undefined}/>
          {me.data?.platform_role==="root_superadmin"&&<UserPermissionManager users={users.data??[]} roles={roles.data??[]} onSave={changeUserPermission}/>}
          {me.data?.platform_role!=="root_superadmin"&&<p className="text-sm text-muted-foreground">Role assignment is restricted to Root Superadmin. Your current platform role is read-only here.</p>}
        </div>}
        {tab==="subscriptions"&&<section className="space-y-3 rounded-lg border bg-card p-4">
          <div><h2 className="font-semibold">Subscription upgrade and downgrade review</h2><p className="text-sm text-muted-foreground">Review requests from organisation administrators. Upgrade approval requires a settlement reference verified against provider or bank evidence.</p></div>
          {subscriptionChangeRequests.isLoading?<p>Loading plan change requests…</p>:subscriptionChangeRequests.isError?<p role="alert">Unable to load requests: {describeApiError(subscriptionChangeRequests.error)}</p>:!subscriptionChangeRequests.data?.items?.length?<p className="text-sm text-muted-foreground">No pending plan change requests.</p>:<div className="space-y-3">{subscriptionChangeRequests.data.items.map(row=><article key={String(row.id)} className="rounded-lg border p-3"><p className="font-semibold">{String(row.organization_name??"Organization #"+row.organization_id)}</p><p className="text-sm">{String(row.current_plan_name??"Current plan")} → {String(row.requested_plan_name??"Requested plan")} · {String(row.change_type)}</p><p className="mt-1 text-sm text-muted-foreground">{String(row.request_reason??"")}</p>{can("subscriptions.manage")&&<div className="mt-3 flex gap-2"><Button size="sm" onClick={()=>reviewSubscriptionChange(Number(row.id),"approve",String(row.change_type))}>Approve</Button><Button size="sm" variant="destructive" onClick={()=>reviewSubscriptionChange(Number(row.id),"reject",String(row.change_type))}>Reject</Button></div>}</article>)}</div>}
        </section>}
        {tab==="subscriptions"&&<section className="space-y-3 rounded-lg border bg-card p-4">
          <div><h2 className="font-semibold">Customer subscriptions</h2><p className="text-sm text-muted-foreground">Lifecycle changes require a reason and are recorded in the organisation audit history.</p></div>
          {can("subscriptions.manage")&&<label className="block text-sm">Reason for lifecycle action<input required minLength={3} maxLength={500} className="mt-1 w-full rounded-md border bg-background p-2" value={subscriptionReason} onChange={e=>setSubscriptionReason(e.target.value)}/></label>}
          {subscriptions.isLoading?<p>Loading subscriptions…</p>:subscriptions.isError?<p role="alert">Unable to load subscriptions: {describeApiError(subscriptions.error)}</p>:<div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr>{["ID","Organization","Plan","Status","Start","End","Actions"].map(x=><th className="p-2 text-left" key={x}>{x}</th>)}</tr></thead><tbody>{(subscriptions.data??[]).map(row=>{const status=String(row.status??"");const suspendable=["pending_payment","active","trialing","past_due"].includes(status);const cancelable=["pending_payment","active","trialing","past_due","suspended","payment_rejected"].includes(status);return <tr key={String(row.id)} className="border-t"><td className="p-2">{String(row.id)}</td><td className="p-2">{String(row.organization??row.organization_id)}</td><td className="p-2">{String(row.plan??"")}</td><td className="p-2">{status}</td><td className="p-2">{String(row.starts_at??"—")}</td><td className="p-2">{String(row.ends_at??"—")}</td><td className="p-2">{can("subscriptions.manage")?<div className="flex flex-wrap gap-1">{suspendable&&<Button size="sm" variant="outline" onClick={()=>changeSubscriptionLifecycle(row,"suspend")}>Suspend</Button>}{status==="suspended"&&<Button size="sm" variant="outline" onClick={()=>changeSubscriptionLifecycle(row,"reactivate")}>Reactivate</Button>}{cancelable&&<Button size="sm" variant="destructive" onClick={()=>changeSubscriptionLifecycle(row,"cancel")}>Cancel</Button>}{(status==="canceled"||status==="cancelled")&&<span className="text-xs text-muted-foreground">Cancelled</span>}</div>:<span className="text-xs text-muted-foreground">Read only</span>}</td></tr>;})}</tbody></table></div>}
        </section>}
        {tab==="payments"&&<><div className="rounded-lg border bg-card p-3"><label className="text-sm">Payment review note<input value={paymentNote} onChange={e=>setPaymentNote(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label></div><DataPanel title="Payments awaiting verification" query={payments} columns={["id","organization_id","subscription_id","amount","currency","method","external_reference","created_at"]} action={can("payments.review")?(row)=><div className="flex gap-2"><Button size="sm" onClick={()=>reviewPayment(Number(row.id),"verified")}><CheckCircle2 className="mr-1 size-4"/> Verify</Button><Button size="sm" variant="destructive" onClick={()=>reviewPayment(Number(row.id),"rejected")}><XCircle className="mr-1 size-4"/> Reject</Button></div>:undefined}/></>}
        {tab==="plans"&&<div className="space-y-5"><DataPanel title="Subscription plans" query={plans} columns={["id","code","name","amount","currency","interval","is_active"]}/><form onSubmit={createPlan} className="space-y-3 rounded-xl border bg-card p-5"><h2 className="font-semibold">Create subscription plan</h2><div className="grid gap-3 sm:grid-cols-2"><Field label="Plan code" value={plan.code} onChange={v=>setPlan({...plan,code:v})}/><Field label="Name" value={plan.name} onChange={v=>setPlan({...plan,name:v})}/><Field label="Amount" value={plan.amount} onChange={v=>setPlan({...plan,amount:v})} type="number"/><Field label="Currency" value={plan.currency} onChange={v=>setPlan({...plan,currency:v.toUpperCase()})}/><label className="text-sm">Billing interval<select value={plan.interval} onChange={e=>setPlan({...plan,interval:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="monthly">Monthly</option><option value="yearly">Yearly</option></select></label></div><label className="block text-sm">Description<input value={plan.description} onChange={e=>setPlan({...plan,description:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><label className="block text-sm">Entitlements JSON<textarea rows={4} value={plan.entitlements} onChange={e=>setPlan({...plan,entitlements:e.target.value})} className="mt-1 w-full rounded-md border bg-background p-3 font-mono text-xs"/></label><Button type="submit"><Package className="mr-2 size-4"/> Create plan</Button></form></div>}
        {tab==="notices"&&<div className="space-y-5"><DataPanel title="Platform notice drafts and publication history" query={notices} columns={["id","title","severity","status","created_by","approved_by","created_at"]} action={can("notices.publish")?(row)=>row.status==="draft"?(Number(row.created_by)===Number(me.data?.id)?<span className="text-xs text-muted-foreground">Awaiting a second approver</span>:<Button size="sm" onClick={()=>publishNotice(Number(row.id))}>Approve and publish</Button>):undefined:undefined}/>{can("notices.create")&&<form onSubmit={createNotice} className="space-y-3 rounded-xl border bg-card p-5"><div className="flex items-center gap-2"><Bell className="size-5 text-primary"/><h2 className="font-semibold">Create platform notice draft</h2></div><Field label="Title" value={notice.title} onChange={v=>setNotice({...notice,title:v})}/><label className="block text-sm">Message<textarea required minLength={1} maxLength={5000} rows={5} value={notice.message} onChange={e=>setNotice({...notice,message:e.target.value})} className="mt-1 w-full rounded-md border bg-background p-3"/></label><label className="block text-sm">Severity<select value={notice.severity} onChange={e=>setNotice({...notice,severity:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="info">Information</option><option value="success">Success</option><option value="warning">Warning</option><option value="critical">Critical</option></select></label><Button type="submit">Save notice draft</Button></form>}</div>}

        {tab==="integrations"&&<section className="space-y-5"><PlatformSharedCredentialsPanel/><IntegrationRegistryPanel canManage={can("integrations.manage")}/>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4">
            <div><h2 className="font-semibold">Platform integration readiness</h2><p className="mt-1 text-sm text-muted-foreground">Live configuration metadata from the platform API. Credentials and secret values are never displayed here.</p></div>
            <Button type="button" variant="outline" onClick={()=>void integrations.refetch()} disabled={integrations.isFetching}><RefreshCw className={integrations.isFetching?"mr-2 size-4 animate-spin":"mr-2 size-4"}/>{integrations.isFetching?"Refreshing…":"Refresh status"}</Button>
          </div>
          {integrations.isPending?<div className="rounded-xl border p-5 text-sm text-muted-foreground" aria-live="polite">Loading integration readiness from the platform API…</div>:integrations.isError?<div role="alert" className="rounded-xl border border-destructive/30 p-5 text-sm text-destructive">Integration status could not be loaded. {describeApiError(integrations.error)} <Button size="sm" variant="outline" className="ml-2" onClick={()=>void integrations.refetch()}>Retry</Button></div>:<>
            {(()=>{
              const providers=rowsFrom(integrations.data?.providers);
              const enabled=providers.filter(item=>item.enabled===true).length;
              const configured=providers.filter(item=>item.configured===true).length;
              const verified=providers.filter(item=>item.connection_verified===true).length;
              const statusLabel=(item:Row)=>item.status==="configured_enabled"?"Configured · enabled":item.status==="configured_disabled"?"Configured · disabled":item.status==="enabled_but_incomplete"?"Enabled · incomplete":"Not configured";
              const statusTone=(item:Row)=>item.status==="configured_enabled"?"text-emerald-700 border-emerald-500/30":item.status==="enabled_but_incomplete"?"text-amber-700 border-amber-500/30":"text-muted-foreground border-border";
              const descriptions:Record<string,string>={mpesa:"Mobile money collections, callbacks and transaction references.",etims:"KRA eTIMS tax invoicing and fiscal device connectivity.",sha:"SHA/DHA AfyaLink integration credentials.",bank:"Bank connectivity and statement/payment interfaces.",email:"Transactional email delivery through Resend or SMTP.",sms:"SMS delivery provider and sender identity.",whatsapp:"WhatsApp Business messaging and webhook verification.",ai:"Configured AI model provider access."};
              return <>
                {operationsStatus.isError?<p role="alert" className="rounded-xl border border-destructive/30 bg-card p-4 text-sm text-destructive">{describeApiError(operationsStatus.error)}</p>:operationsStatus.isPending?<p className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">Checking API and database readiness…</p>:<section className="rounded-xl border bg-card p-4"><div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="font-semibold">Live API and database health</h3><p className="mt-1 text-xs text-muted-foreground">Checked against the existing API health and readiness endpoints; refreshes every 30 seconds while this section is open.</p></div><span className="rounded-full border px-3 py-1 text-xs font-semibold capitalize">{String(operationsStatus.data?.overall??"unknown")}</span></div><div className="mt-3 grid gap-2 sm:grid-cols-2">{(operationsStatus.data?.components??[]).map(component=><div key={component.name} className="flex items-center justify-between gap-2 rounded-md border p-3 text-sm"><span>{component.name}</span><span className="font-medium capitalize">{component.status}</span></div>)}</div></section>}<div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                  <DashboardMetric icon={<Plug className="size-5"/>} label="Supported providers" value={providers.length} sub="Returned by platform API" tone="blue"/>
                  <DashboardMetric icon={<CheckCircle2 className="size-5"/>} label="Configured" value={configured} sub="Required settings present" tone="green"/>
                  <DashboardMetric icon={<Activity className="size-5"/>} label="Enabled" value={enabled} sub="Enabled in platform configuration" tone="purple"/>
                  <DashboardMetric icon={<ShieldCheck className="size-5"/>} label="Connection verified" value={verified} sub="Passed an authenticated provider probe" tone="orange"/>
                </div>
                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {providers.map(item=>{
                    const code=String(item.provider??"unknown");
                    const missing=Array.isArray(item.missing_configuration)?item.missing_configuration.map(String):[];
                    const metadata=item.metadata&&typeof item.metadata==="object"&&!Array.isArray(item.metadata)?item.metadata as Row:{};
                    return <article key={code} className="min-w-0 rounded-xl border bg-card p-4 shadow-sm">
                      <div className="flex flex-wrap items-start justify-between gap-2"><div className="flex items-center gap-2"><span className="grid size-9 place-items-center rounded-lg bg-muted"><Plug className="size-4"/></span><div><h3 className="font-semibold capitalize">{code==="etims"?"KRA eTIMS":code==="sha"?"SHA / AfyaLink":code==="mpesa"?"M-Pesa":code}</h3><p className="text-xs text-muted-foreground">{code.toUpperCase()}</p></div></div><span className={"rounded-full border px-2 py-1 text-[11px] font-medium "+statusTone(item)}>{statusLabel(item)}</span></div>
                      <p className="mt-3 min-h-10 text-sm text-muted-foreground">{descriptions[code]??"External service integration."}</p>
                      <dl className="mt-3 grid grid-cols-2 gap-2 text-xs"><div className="rounded-lg bg-muted/50 p-2"><dt className="text-muted-foreground">Enabled</dt><dd className="mt-1 font-semibold">{item.enabled===true?"Yes":"No"}</dd></div><div className="rounded-lg bg-muted/50 p-2"><dt className="text-muted-foreground">Required settings</dt><dd className="mt-1 font-semibold">{missing.length?"Incomplete":"Present"}</dd></div></dl>
                      {missing.length>0&&<div className="mt-3 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3"><p className="text-xs font-semibold text-amber-800">Missing configuration</p><ul className="mt-1 list-inside list-disc space-y-1 break-all text-xs text-muted-foreground">{missing.map(name=><li key={name}>{name}</li>)}</ul></div>}
                      {Object.keys(metadata).length>0&&<div className="mt-3 flex flex-wrap gap-1">{Object.entries(metadata).map(([key,value])=><span key={key} className="rounded-md border px-2 py-1 text-[10px] text-muted-foreground">{key.replaceAll("_"," ")}: {String(value)}</span>)}</div>}
                      <div className="mt-3 flex items-center justify-between border-t pt-3 text-xs"><span className="text-muted-foreground">Connection verification</span><span className={item.connection_verified===true?"font-semibold text-emerald-700":"font-medium text-muted-foreground"}>{item.connection_verified===true?"Verified":"Not tested"}</span></div>
                    </article>;
                  })}
                </div>
                {!providers.length&&<p className="rounded-xl border p-5 text-sm text-muted-foreground">The API returned no integration providers.</p>}
                <div className="rounded-xl border bg-muted/20 p-4 text-sm text-muted-foreground"><p className="font-medium text-foreground">Operational safety</p><p className="mt-1">{String(integrations.data?.note??"Configuration presence is not proof of a live provider connection.")}</p><p className="mt-2">Configure or rotate provider secrets in the OneCore API service environment on Render, then refresh this page. This workspace intentionally does not expose secrets, claim an untested connection is healthy, or enable live payment execution without a provider-specific verification workflow.</p></div>
              </>;
            })()}
          </>}
        </section>}
        {tab==="operations"&&<section className="space-y-5">
          <div className="rounded-xl border bg-card p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div><h2 className="font-semibold">Platform operations</h2><p className="mt-1 text-sm text-muted-foreground">Live operational records from the OneCore API. Each panel is loaded only when your effective platform permissions allow it.</p></div>
              <Button size="sm" variant="outline" onClick={()=>{void operationsStatus.refetch();void operationsMaintenance.refetch();void operationsIncidents.refetch();void operationsSecurity.refetch();void integrations.refetch();}}>Refresh operations</Button>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {can("maintenance.read")&&<article className="rounded-lg border p-3"><p className="text-xs text-muted-foreground">Maintenance windows</p><p className="mt-1 text-2xl font-semibold tabular-nums">{operationsMaintenance.data?.length??"—"}</p><p className="mt-1 text-xs text-muted-foreground">{operationsMaintenance.isError?"Could not load":operationsMaintenance.isPending?"Loading":"Live API records"}</p><Button size="sm" variant="link" className="px-0" onClick={()=>setTab("maintenance")}>Manage maintenance</Button></article>}
              {can("incidents.read")&&<article className="rounded-lg border p-3"><p className="text-xs text-muted-foreground">Incident records</p><p className="mt-1 text-2xl font-semibold tabular-nums">{operationsIncidents.data?.length??"—"}</p><p className="mt-1 text-xs text-muted-foreground">{operationsIncidents.isError?"Could not load":operationsIncidents.isPending?"Loading":"Live API records"}</p><Button size="sm" variant="link" className="px-0" onClick={()=>setTab("incidents")}>Manage incidents</Button></article>}
              {can("security.read")&&<article className="rounded-lg border p-3"><p className="text-xs text-muted-foreground">Security events</p><p className="mt-1 text-2xl font-semibold tabular-nums">{operationsSecurity.data?.total??"—"}</p><p className="mt-1 text-xs text-muted-foreground">{operationsSecurity.isError?"Could not load":operationsSecurity.isPending?"Loading":"Live API records"}</p><Button size="sm" variant="link" className="px-0" onClick={()=>setTab("security")}>Review security</Button></article>}
              {can("integrations.read")&&<article className="rounded-lg border p-3"><p className="text-xs text-muted-foreground">Configured integrations</p><p className="mt-1 text-2xl font-semibold tabular-nums">{rowsFrom(integrations.data?.providers).length||"—"}</p><p className="mt-1 text-xs text-muted-foreground">{integrations.isError?"Could not load":integrations.isPending?"Loading":"Configuration inventory; not a live health probe"}</p><Button size="sm" variant="link" className="px-0" onClick={()=>setTab("integrations")}>Review integrations</Button></article>}
            </div>
          </div>
          {can("maintenance.read")&&<section className="rounded-xl border bg-card p-4"><h3 className="font-semibold">Recent maintenance windows</h3>{operationsMaintenance.isError?<p role="alert" className="mt-2 text-sm text-destructive">{describeApiError(operationsMaintenance.error)}</p>:operationsMaintenance.isPending?<p className="mt-2 text-sm text-muted-foreground">Loading maintenance records…</p>:!operationsMaintenance.data?.length?<p className="mt-2 text-sm text-muted-foreground">No maintenance windows recorded.</p>:<div className="mt-3 space-y-2">{operationsMaintenance.data.slice(0,8).map(item=><div key={String(item.id)} className="flex flex-wrap justify-between gap-2 rounded-md border p-3 text-sm"><span className="font-medium">{String(item.title??"Maintenance window")}</span><span className="text-xs text-muted-foreground">{String(item.status??"unknown")} · {String(item.starts_at??"")}</span></div>)}</div>}</section>}
          {can("incidents.read")&&<section className="rounded-xl border bg-card p-4"><h3 className="font-semibold">Recent incidents</h3>{operationsIncidents.isError?<p role="alert" className="mt-2 text-sm text-destructive">{describeApiError(operationsIncidents.error)}</p>:operationsIncidents.isPending?<p className="mt-2 text-sm text-muted-foreground">Loading incident records…</p>:!operationsIncidents.data?.length?<p className="mt-2 text-sm text-muted-foreground">No incidents recorded.</p>:<div className="mt-3 space-y-2">{operationsIncidents.data.slice(0,8).map(item=><div key={String(item.id)} className="flex flex-wrap justify-between gap-2 rounded-md border p-3 text-sm"><span className="font-medium">{String(item.title??"Incident")}</span><span className="text-xs text-muted-foreground">{String(item.severity??"")} · {String(item.status??"unknown")}</span></div>)}</div>}</section>}
          {can("security.read")&&<section className="rounded-xl border bg-card p-4"><h3 className="font-semibold">Recent security events</h3>{operationsSecurity.isError?<p role="alert" className="mt-2 text-sm text-destructive">{describeApiError(operationsSecurity.error)}</p>:operationsSecurity.isPending?<p className="mt-2 text-sm text-muted-foreground">Loading security events…</p>:!(operationsSecurity.data?.items?.length??0)?<p className="mt-2 text-sm text-muted-foreground">No security events returned.</p>:<div className="mt-3 space-y-2">{operationsSecurity.data.items.slice(0,8).map(item=><div key={String(item.id)} className="rounded-md border p-3 text-sm"><p className="font-medium">{String(item.action??item.event_type??"Security event")}</p><p className="mt-1 text-xs text-muted-foreground">{String(item.created_at??"")} · {String(item.resource_type??"")}</p></div>)}</div>}</section>}
        </section>}
        {tab==="support"&&can("support.read")&&<SupportInbox canManage={can("support.manage")}/>}
        {(tab==="products"||tab==="modules"||tab==="globalConfig"||tab==="entitlements")&&<CatalogControls tab={tab} can={can} isRoot={role==="root_superadmin"}/>}
        {tab==="globalConfig"&&can("global_config.read")&&<HomepageMediaPanel canManage={can("global_config.manage")}/>} 
        {tab==="featureFlags"&&<div className="space-y-5">
          <DataPanel title="Global and scoped feature flags" query={featureFlags} columns={["id","flag_key","scope_type","scope_id","is_enabled","rollout_percentage","starts_at","expires_at","updated_by_user_id"]} action={can("feature_flags.manage")?(row)=><Button size="sm" variant={row.is_enabled?"destructive":"outline"} onClick={()=>toggleFeatureFlag(row)}>{row.is_enabled?"Disable":"Enable"}</Button>:undefined}/>
          {can("feature_flags.manage")&&<form onSubmit={createFeatureFlag} className="space-y-3 rounded-xl border bg-card p-5">
            <h2 className="font-semibold">Create controlled feature flag</h2>
            <p className="text-sm text-muted-foreground">Flags support global, product, module, tenant, user and developer scopes. More specific scopes override broader defaults. Rollout percentages are stable per subject.</p>
            <div className="grid gap-3 sm:grid-cols-2"><Field label="Flag key" value={featureFlag.flag_key} onChange={v=>setFeatureFlag({...featureFlag,flag_key:v.toLowerCase()})}/><Field label="Display name" value={featureFlag.name} onChange={v=>setFeatureFlag({...featureFlag,name:v})}/></div>
            <label className="block text-sm">Description<input value={featureFlag.description} onChange={e=>setFeatureFlag({...featureFlag,description:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="block text-sm">Scope<select value={featureFlag.scope_type} onChange={e=>setFeatureFlag({...featureFlag,scope_type:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{["global","product","module","tenant","user","developer"].map(v=><option key={v} value={v}>{v}</option>)}</select></label>
              {featureFlag.scope_type!=="global"&&<Field label="Scope ID" value={featureFlag.scope_id} onChange={v=>setFeatureFlag({...featureFlag,scope_id:v})}/>}
              <Field label="Rollout percentage" type="number" value={featureFlag.rollout_percentage} onChange={v=>setFeatureFlag({...featureFlag,rollout_percentage:v})}/>
            </div>
            <label className="block text-sm">Conditions JSON (optional countries/plans)<textarea rows={3} value={featureFlag.conditions} onChange={e=>setFeatureFlag({...featureFlag,conditions:e.target.value})} className="mt-1 w-full rounded-md border bg-background p-3 font-mono text-xs"/></label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={featureFlag.is_enabled} onChange={e=>setFeatureFlag({...featureFlag,is_enabled:e.target.checked})}/> Enable after save</label>
            <Button type="submit" disabled={!featureFlag.flag_key||!featureFlag.name||Number(featureFlag.rollout_percentage)<0||Number(featureFlag.rollout_percentage)>100}>Save feature flag</Button>
          </form>}
        </div>}

        {tab==="maintenance"&&<div className="space-y-5">
          <div className="flex justify-end"><Button size="sm" variant="outline" onClick={()=>{void maintenanceWindows.refetch();}}>Refresh maintenance windows</Button></div>
          <DataPanel title="Maintenance windows" query={maintenanceWindows} columns={["id","title","description","mode","status","scope","timezone","starts_at","ends_at","reason","created_by_user_id"]} action={can("maintenance.manage")?(row)=><div className="flex flex-wrap gap-2">{role==="root_superadmin"&&!["completed","cancelled"].includes(String(row.status))&&<Button size="sm" variant="outline" onClick={()=>{const scope=row.scope&&typeof row.scope==="object"?row.scope as Record<string,unknown>:{};setMaintenanceEditId(Number(row.id));setMaintenanceScope(scope);setMaintenance({title:String(row.title??""),description:String(row.description??""),mode:String(row.mode??"announcement_only"),services:Array.isArray(scope.services)?scope.services.map(String).join(", "):"",starts_at:localDateTimeValue(row.starts_at),ends_at:localDateTimeValue(row.ends_at),timezone:String(row.timezone??"Africa/Nairobi"),reason:"Root Superadmin maintenance update"});}}>Edit / Extend</Button>}{["active","scheduled"].includes(String(row.status))&&new Date(String(row.starts_at))<=new Date()&&<Button size="sm" onClick={()=>completeMaintenanceWindow(Number(row.id))}>Mark completed</Button>}{!["completed","cancelled"].includes(String(row.status))&&<Button size="sm" variant="outline" onClick={()=>cancelMaintenanceWindow(Number(row.id))}>Cancel</Button>}{<Button size="sm" variant="destructive" onClick={()=>deleteMaintenanceWindow(Number(row.id))}>Delete</Button>}</div>:undefined}/>
          {can("maintenance.manage")&&<form onSubmit={createMaintenanceWindow} className="space-y-3 rounded-xl border bg-card p-5">
            <h2 className="font-semibold">{maintenanceEditId?"Edit maintenance window":"Schedule a maintenance window"}</h2>
            <p className="text-sm text-muted-foreground">Publishing takes effect immediately without a second Superadmin approval. Notices appear automatically on the public site and in OneCore workspaces during the scheduled period. Publishing a notice does not itself disable services or stop workers.</p>
            <Field label="Title" value={maintenance.title} onChange={v=>setMaintenance({...maintenance,title:v})}/>
            <label className="block text-sm">Description<textarea value={maintenance.description} onChange={e=>setMaintenance({...maintenance,description:e.target.value})} rows={3} className="mt-1 w-full rounded-md border bg-background p-3"/></label>
            <div className="grid gap-3 sm:grid-cols-2"><label className="block text-sm">Mode<select value={maintenance.mode} onChange={e=>setMaintenance({...maintenance,mode:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{["announcement_only","partial_restriction","read_only","api_maintenance","worker_maintenance","database_maintenance","full_restriction"].map(v=><option key={v} value={v}>{v.replaceAll("_"," ")}</option>)}</select></label><Field label="Affected services (comma separated)" value={maintenance.services} onChange={v=>setMaintenance({...maintenance,services:v})}/><Field label="Starts at (local time)" type="datetime-local" value={maintenance.starts_at} onChange={v=>setMaintenance({...maintenance,starts_at:v})}/><Field label="Ends at (local time)" type="datetime-local" value={maintenance.ends_at} onChange={v=>setMaintenance({...maintenance,ends_at:v})}/></div>
            <p className="text-xs text-muted-foreground">Start and end times are interpreted in this device timezone: {Intl.DateTimeFormat().resolvedOptions().timeZone||"UTC"}.</p>
            <Field label="Reason" value={maintenance.reason} onChange={v=>setMaintenance({...maintenance,reason:v})}/>
            <div className="flex flex-wrap gap-2"><Button type="submit" disabled={!maintenance.title||!maintenance.starts_at||!maintenance.ends_at}>{maintenanceEditId?"Save notice changes":"Schedule maintenance window"}</Button>{maintenanceEditId&&<Button type="button" variant="outline" onClick={()=>{setMaintenanceEditId(null);setMaintenanceScope({});setMaintenance({title:"",description:"",mode:"announcement_only",services:"",starts_at:"",ends_at:"",timezone:"Africa/Nairobi",reason:"Scheduled maintenance window"});}}>Cancel editing</Button>}</div>
          </form>}
        </div>}
        {tab==="incidents"&&<div className="space-y-5">
          <DataPanel title="Platform incidents" query={incidents} columns={["incident_key","title","severity","status","affected_services","incident_commander_id","opened_at","resolved_at"]} action={can("incidents.manage")?(row)=><div className="flex flex-wrap gap-2">{row.status==="open"&&<Button size="sm" onClick={()=>updateIncidentStatus(row,"investigating")}>Investigate</Button>}{row.status==="investigating"&&<Button size="sm" onClick={()=>updateIncidentStatus(row,"mitigated")}>Mitigate</Button>}{["open","investigating","mitigated"].includes(String(row.status))&&<Button size="sm" variant="outline" onClick={()=>updateIncidentStatus(row,"resolved")}>Resolve</Button>}</div>:undefined}/>
          {can("incidents.manage")&&<form onSubmit={createIncident} className="space-y-3 rounded-xl border bg-card p-5">
            <h2 className="font-semibold">Register a platform incident</h2>
            <div className="grid gap-3 sm:grid-cols-2"><Field label="Incident title" value={incident.title} onChange={v=>setIncident({...incident,title:v})}/><label className="block text-sm">Severity<select value={incident.severity} onChange={e=>setIncident({...incident,severity:e.target.value})} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{["SEV-1","SEV-2","SEV-3","SEV-4"].map(v=><option key={v}>{v}</option>)}</select></label></div>
            <label className="block text-sm">Summary<textarea required minLength={3} value={incident.summary} onChange={e=>setIncident({...incident,summary:e.target.value})} rows={3} className="mt-1 w-full rounded-md border bg-background p-3"/></label>
            <label className="block text-sm">Impact<textarea value={incident.impact} onChange={e=>setIncident({...incident,impact:e.target.value})} rows={2} className="mt-1 w-full rounded-md border bg-background p-3"/></label>
            <Field label="Affected service IDs (comma separated)" value={incident.affected_services} onChange={v=>setIncident({...incident,affected_services:v})}/>
            <Field label="Initial timeline event" value={incident.event_note} onChange={v=>setIncident({...incident,event_note:v})}/>
            <Button type="submit" disabled={!incident.title||incident.summary.length<3||incident.event_note.length<3}>Create incident</Button>
          </form>}
        </div>}
        {tab==="audit"&&<DataPanel title="Platform audit log" query={audit} columns={["id","organization_id","actor_user_id","action","resource_type","resource_id","detail","created_at"]}/>}
        {tab==="partners"&&<PartnerControls />}
        <p className="text-xs text-muted-foreground">Administrative state changes, subscription-plan changes and payment reviews are written to the platform audit log. Sensitive role changes and root account suspension are intentionally excluded from these general controls.</p>
      </div>}
    </Section>
        </main>
      </div>
    </div>
  </div>;
}
function UserRoleAction({row,roles,onSave}:{row:Row;roles:Row[];onSave:(value:string)=>void}){
  const current=String(row.platform_role??"");
  const [value,setValue]=useState(current);
  const assignable=roles.filter(role=>role.assignable===true);
  if(current==="root_superadmin")return <span className="text-xs text-muted-foreground">Root role is bootstrap-managed</span>;
  return <div className="flex min-w-[220px] items-center gap-2">
    <select aria-label={`Platform role for ${String(row.email)}`} value={value} onChange={e=>setValue(e.target.value)} className="h-9 min-w-0 flex-1 rounded-md border bg-background px-2 text-xs">
      <option value="">Select role</option>
      {value&&!assignable.some(role=>String(role.code)===value)&&<option value={value}>{value}</option>}
      {assignable.map(role=><option key={String(role.code)} value={String(role.code)}>{String(role.name)}</option>)}
    </select>
    <Button size="sm" variant="outline" disabled={!value||value===current} onClick={()=>onSave(value)}>Save</Button>
  </div>;
}
function UserPermissionManager({users,roles,onSave}:{users:Row[];roles:Row[];onSave:(id:number,permission:string,effect:"grant"|"revoke"|"inherit",reason:string)=>void}){
  const eligibleUsers=users.filter(user=>String(user.platform_role??"")!=="root_superadmin"&&roles.some(role=>String(role.code)===String(user.platform_role??"")));
  const [selectedUserId,setSelectedUserId]=useState("");
  const [permission,setPermission]=useState("");
  const [effect,setEffect]=useState<"grant"|"revoke"|"inherit">("grant");
  const [why,setWhy]=useState("Approved individual access adjustment");
  useEffect(()=>{if(!eligibleUsers.some(user=>String(user.id)===selectedUserId))setSelectedUserId(String(eligibleUsers[0]?.id??""));},[users,selectedUserId]);
  const selectedUser=eligibleUsers.find(user=>String(user.id)===selectedUserId);
  const detail=useQuery({queryKey:["superadmin-user-permissions",selectedUserId],queryFn:()=>apiRequest<Row>(`/admin/platform/users/${selectedUserId}/permissions`),enabled:!!selectedUserId,retry:false});
  const permissionOptions=Array.from(new Set(roles.flatMap(role=>Array.isArray(role.permissions)?role.permissions.map(String):[]))).sort();
  const overrides=Array.isArray(detail.data?.overrides)?detail.data.overrides as Row[]:[];
  return <div className="space-y-4 rounded-xl border bg-card p-5">
    <div><h2 className="font-semibold">Individual permission overrides</h2><p className="mt-1 text-sm text-muted-foreground">Root-only controls. Grant, revoke or restore a permission to the selected administrator. Every change requires a reason, is audited and invalidates existing sessions.</p></div>
    {!eligibleUsers.length?<p className="text-sm text-muted-foreground">No non-root users are available for permission overrides.</p>:<>
      <label className="block text-sm">Administrator<select value={selectedUserId} onChange={e=>setSelectedUserId(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{eligibleUsers.map(user=><option key={String(user.id)} value={String(user.id)}>{String(user.full_name||user.email)} · {String(user.platform_role||"customer")}</option>)}</select></label>
      {detail.isPending?<p className="text-sm text-muted-foreground">Loading effective permissions…</p>:detail.isError?<p role="alert" className="text-sm text-destructive">{describeApiError(detail.error)}</p>:<div className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Current individual overrides</p>
        <div className="flex flex-wrap gap-1">{overrides.length?overrides.map(item=><span key={String(item.permission)} className="rounded border px-2 py-1 text-xs font-mono">{String(item.effect)} · {String(item.permission)}</span>):<span className="text-xs text-muted-foreground">No individual overrides; access follows the assigned role.</span>}</div>
        <p className="text-xs text-muted-foreground">Effective permissions: {Array.isArray(detail.data?.effective_permissions)?detail.data.effective_permissions.map(String).join(", "):"—"}</p>
      </div>}
      <div className="grid gap-3 md:grid-cols-2">
        <label className="block text-sm">Permission<select value={permission} onChange={e=>setPermission(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="">Select permission</option>{permissionOptions.map(item=><option key={item} value={item}>{item}</option>)}</select></label>
        <label className="block text-sm">Override<select value={effect} onChange={e=>setEffect(e.target.value as "grant"|"revoke"|"inherit")} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="grant">Grant permission</option><option value="revoke">Revoke permission</option><option value="inherit">Use role default</option></select></label>
      </div>
      <label className="block text-sm">Reason<input value={why} onChange={e=>setWhy(e.target.value)} minLength={3} maxLength={500} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
      <Button disabled={!selectedUser||!permission||why.trim().length<3||detail.isPending} onClick={()=>onSave(Number(selectedUser.id),permission,effect,why.trim())}>Apply permission change</Button>
    </>}
  </div>;
}

function UserProfileAction({row,onSave}:{row:Row;onSave:(full_name:string,phone:string,reason:string)=>Promise<void>}){
 const [open,setOpen]=useState(false);
 const [fullName,setFullName]=useState(String(row.full_name??""));
 const [phone,setPhone]=useState(String(row.phone??""));
 const [reason,setReason]=useState("Approved user profile correction");
 const [saving,setSaving]=useState(false);
 useEffect(()=>{setFullName(String(row.full_name??""));setPhone(String(row.phone??""));},[row.full_name,row.phone]);
 return <div className="relative">
  <Button size="sm" variant="outline" onClick={()=>setOpen(value=>!value)}>{open?"Close profile":"Edit profile"}</Button>
  {open&&<form className="absolute right-0 z-40 mt-2 w-[min(22rem,calc(100vw-3rem))] space-y-3 rounded-xl border bg-card p-4 text-left shadow-xl" onSubmit={async event=>{event.preventDefault();if(fullName.trim().length<2||reason.trim().length<3)return;setSaving(true);try{await onSave(fullName.trim(),phone.trim(),reason.trim());setOpen(false);}catch(error){toast.error(describeApiError(error));}finally{setSaving(false);}}}>
   <div><h3 className="font-semibold">Edit user profile</h3><p className="text-xs text-muted-foreground">{String(row.email)} · email and login credentials are not changed</p></div>
   <label className="block text-sm">Full name<input required minLength={2} maxLength={180} value={fullName} onChange={event=>setFullName(event.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
   <label className="block text-sm">Phone<input maxLength={32} value={phone} onChange={event=>setPhone(event.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
   <label className="block text-sm">Reason<input required minLength={3} maxLength={500} value={reason} onChange={event=>setReason(event.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
   <Button type="submit" size="sm" disabled={saving||fullName.trim().length<2||reason.trim().length<3}>{saving?"Saving…":"Save profile"}</Button>
  </form>}
 </div>;
}

function DashboardMetric({icon,label,value,sub,tone}:{icon:React.ReactNode;label:string;value:unknown;sub:string;tone:"blue"|"green"|"purple"|"orange"}) {
 const tones={blue:"bg-[#d92332]",green:"bg-emerald-600",purple:"bg-violet-600",orange:"bg-orange-500"};
 return <article className="flex min-w-0 items-center gap-3 rounded-xl border bg-card p-4 shadow-sm"><div className={"grid size-12 shrink-0 place-items-center rounded-xl text-white "+tones[tone]}>{icon}</div><div className="min-w-0"><p className="truncate text-xs text-muted-foreground">{label}</p><p className="mt-0.5 text-2xl font-bold tracking-tight tabular-nums">{typeof value==="number"?value.toLocaleString():String(value??"Unavailable")}</p><p className="truncate text-[11px] text-muted-foreground">{sub}</p></div></article>;
}
function Metric({icon,label,value}:{icon:React.ReactNode;label:string;value:unknown}){return <div className="group rounded-xl border bg-card p-5 shadow-sm transition-all hover:-translate-y-0.5 hover:shadow-md"><div className="flex items-center justify-between gap-3"><div className="flex items-center gap-2 text-muted-foreground">{icon}<span className="text-sm font-medium">{label}</span></div><span className="size-2 rounded-full bg-emerald-500/70"/></div><p className="mt-5 text-3xl font-semibold tracking-tight tabular-nums">{Number(value??0).toLocaleString()}</p><div className="mt-4 h-1 w-full overflow-hidden rounded-full bg-muted"><div className="h-full w-1/3 rounded-full bg-primary/60 transition-all group-hover:w-1/2"/></div></div>;}
function Field({label,value,onChange,type="text"}:{label:string;value:string;onChange:(v:string)=>void;type?:string}){return <label className="block text-sm">{label}<input type={type} required value={value} onChange={e=>onChange(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>;}
function DataPanel({title,query,columns,action}:{title:string;query:{data?:Row[];isPending:boolean;isError:boolean;error:unknown};columns:string[];action?:(row:Row)=>React.ReactNode}){
  return <div className="rounded-xl border bg-card p-5"><h2 className="font-semibold">{title}</h2>{query.isPending?<p className="mt-4 text-sm text-muted-foreground">Loading live platform records…</p>:query.isError?<p role="alert" className="mt-4 text-sm text-destructive">{describeApiError(query.error)}</p>:!query.data?.length?<p className="mt-4 text-sm text-muted-foreground">No records returned by the platform API.</p>:<div className="mt-4 overflow-x-auto"><table className="w-full min-w-[720px] text-left text-sm"><thead className="bg-muted/60"><tr>{columns.map(c=><th key={c} className="px-3 py-3 font-semibold capitalize">{c.replaceAll("_"," ")}</th>)}{action&&<th className="px-3 py-3">Action</th>}</tr></thead><tbody>{query.data.map((row,i)=><tr key={String(row.id??i)} className="border-t">{columns.map(c=><td key={c} className="max-w-[280px] truncate px-3 py-3">{row[c]==null?"—":typeof row[c]==="object"?JSON.stringify(row[c]):String(row[c])}</td>)}{action&&<td className="px-3 py-3">{action(row)}</td>}</tr>)}</tbody></table></div>}</div>;
}

type PartnerRecord = { id:number; status:string; payload:Record<string,unknown>; created_at:string; updated_at:string };
function PartnerControls(){
  const qc=useQueryClient();
  const applications=useQuery({queryKey:["superadmin-partner-applications"],queryFn:()=>apiRequest<PartnerRecord[]>("/portals/partners/records?record_type=partner_profile"),retry:false});
  const commissions=useQuery({queryKey:["superadmin-partner-commissions"],queryFn:()=>apiRequest<PartnerRecord[]>("/portals/partners/records?record_type=commission"),retry:false});
  const payouts=useQuery({queryKey:["superadmin-partner-payouts"],queryFn:()=>apiRequest<PartnerRecord[]>("/portals/partners/records?record_type=payout"),retry:false});
  const [rates,setRates]=useState<Record<number,string>>({});
  const [busy,setBusy]=useState<number|null>(null);
  const refresh=async()=>Promise.all(["superadmin-partner-applications","superadmin-partner-commissions","superadmin-partner-payouts"].map(key=>qc.invalidateQueries({queryKey:[key]})));
  const update=async(row:PartnerRecord,status?:string,payload?:Record<string,unknown>)=>{
    setBusy(row.id);
    try{
      await apiRequest(`/portals/partners/records/${row.id}`,{method:"PATCH",body:{...(status?{status}:{}),...(payload?{payload}:{})}});
      toast.success(status?`Partner record moved to ${status.replaceAll("_"," ")}`:"Partner application updated");
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
    finally{setBusy(null);}
  };
  const saveRate=(row:PartnerRecord)=>{
    const rate=Number(rates[row.id]??row.payload.commission_rate_bps??0);
    if(!Number.isInteger(rate)||rate<=0||rate>10000){toast.error("Commission rate must be between 1 and 10000 basis points");return;}
    void update(row,undefined,{commission_rate_bps:rate});
  };
  return <div className="space-y-8">
    <section className="space-y-3"><div><h2 className="text-lg font-semibold">Partner applications</h2><p className="mt-1 text-sm text-muted-foreground">Review applicant details, configure commission terms, and activate or suspend the partner tenant. Approval requires verified email and provisions an isolated partner organization.</p></div>
      {applications.isPending?<p className="text-sm text-muted-foreground">Loading partner applications…</p>:applications.isError?<p role="alert" className="text-sm text-destructive">{describeApiError(applications.error)}</p>:(applications.data??[]).map(row=><article key={row.id} className="space-y-3 rounded-xl border bg-card p-4">
        <div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="font-semibold">{String(row.payload.organization_name??"Partner application")}</h3><p className="text-xs text-muted-foreground">{String(row.payload.email??"")} · {String(row.payload.partner_type??"")}</p><p className="mt-2 max-w-3xl text-sm text-muted-foreground">{String(row.payload.overview??"")}</p><p className="mt-2 text-xs text-muted-foreground">Submitted {new Date(row.created_at).toLocaleString()}</p></div><span className="rounded-full border px-3 py-1 text-xs capitalize">{row.status.replaceAll("_"," ")}</span></div>
        <div className="flex flex-wrap items-end gap-2"><label className="block text-sm">Commission rate (basis points)<input type="number" min="1" max="10000" step="1" value={rates[row.id]??String(row.payload.commission_rate_bps??0)} onChange={e=>setRates({...rates,[row.id]:e.target.value})} className="mt-1 h-10 w-48 rounded-md border bg-background px-3"/></label><Button size="sm" variant="outline" disabled={busy===row.id} onClick={()=>saveRate(row)}>Save rate</Button>
          {row.status==="submitted"&&<Button size="sm" disabled={busy===row.id} onClick={()=>update(row,"under_review")}>Start review</Button>}
          {row.status==="under_review"&&<><Button size="sm" disabled={busy===row.id||Number(rates[row.id]??row.payload.commission_rate_bps??0)<=0} onClick={()=>update(row,"approved")}>Approve and provision</Button><Button size="sm" variant="destructive" disabled={busy===row.id} onClick={()=>update(row,"rejected")}>Reject</Button></>}
          {row.status==="approved"&&<Button size="sm" variant="outline" disabled={busy===row.id} onClick={()=>update(row,"suspended")}>Suspend</Button>}
          {row.status==="suspended"&&<Button size="sm" disabled={busy===row.id} onClick={()=>update(row,"approved")}>Reactivate</Button>}
        </div>
      </article>)}
      {!applications.isPending&&!applications.isError&&!applications.data?.length&&<p className="rounded-xl border p-4 text-sm text-muted-foreground">No partner applications have been submitted.</p>}
    </section>
    <section className="space-y-3"><div><h2 className="text-lg font-semibold">Commission approvals</h2><p className="mt-1 text-sm text-muted-foreground">Commission entries are generated only when a partner manager converts a lead using the configured rate. Partner accounts cannot create or approve commission entries.</p></div>
      {commissions.isPending?<p className="text-sm text-muted-foreground">Loading commission ledger…</p>:commissions.isError?<p role="alert" className="text-sm text-destructive">{describeApiError(commissions.error)}</p>:(commissions.data??[]).map(row=><article key={row.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4"><div><p className="font-medium">Commission #{row.id} · Lead #{String(row.payload.lead_id??"—")}</p><p className="text-sm text-muted-foreground">Deal: {String(row.payload.deal_value_minor??0)} minor units · Rate: {String(row.payload.commission_rate_bps??0)} bps · Commission: {String(row.payload.commission_amount_minor??0)} {String(row.payload.currency??"KES")}</p><p className="mt-1 text-xs capitalize text-muted-foreground">{row.status.replaceAll("_"," ")}</p></div>{row.status==="pending_approval"&&<div className="flex gap-2"><Button size="sm" disabled={busy===row.id} onClick={()=>update(row,"approved")}>Approve</Button><Button size="sm" variant="destructive" disabled={busy===row.id} onClick={()=>update(row,"rejected")}>Reject</Button></div>}</article>)}
      {!commissions.isPending&&!commissions.isError&&!commissions.data?.length&&<p className="rounded-xl border p-4 text-sm text-muted-foreground">No commissions have been generated.</p>}
    </section>
    <section className="space-y-3"><div><h2 className="text-lg font-semibold">Partner payout review</h2><p className="mt-1 text-sm text-muted-foreground">Payouts are restricted to the complete approved commission balance. Mark a request paid only after the external transfer has been independently confirmed.</p></div>
      {payouts.isPending?<p className="text-sm text-muted-foreground">Loading payout requests…</p>:payouts.isError?<p role="alert" className="text-sm text-destructive">{describeApiError(payouts.error)}</p>:(payouts.data??[]).map(row=><article key={row.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4"><div><p className="font-medium">Payout request #{row.id}</p><p className="text-sm text-muted-foreground">{String(row.payload.amount_minor??0)} minor units · {String(row.payload.currency??"KES")}</p><p className="mt-1 text-xs capitalize text-muted-foreground">{row.status.replaceAll("_"," ")}</p></div><div className="flex flex-wrap gap-2">
        {row.status==="submitted"&&<Button size="sm" disabled={busy===row.id} onClick={()=>update(row,"under_review")}>Review</Button>}
        {row.status==="under_review"&&<><Button size="sm" disabled={busy===row.id} onClick={()=>update(row,"approved")}>Approve</Button><Button size="sm" variant="destructive" disabled={busy===row.id} onClick={()=>update(row,"rejected")}>Reject</Button></>}
        {row.status==="approved"&&<Button size="sm" disabled={busy===row.id} onClick={()=>{if(window.confirm("Confirm that the external payout has been completed?"))void update(row,"paid");}}>Mark paid</Button>}
      </div></article>)}
      {!payouts.isPending&&!payouts.isError&&!payouts.data?.length&&<p className="rounded-xl border p-4 text-sm text-muted-foreground">No payout requests have been submitted.</p>}
    </section>
  </div>;
}

function rowsFrom(value:unknown):Row[] {
  if(Array.isArray(value)) return value.filter((item):item is Row=>!!item&&typeof item==="object"&&!Array.isArray(item));
  if(value&&typeof value==="object") {
    const record=value as Record<string,unknown>;
    for(const key of ["items","results","data","records"]) if(Array.isArray(record[key])) return rowsFrom(record[key]);
  }
  return [];
}

function OrganizationProfileEditor({profile,onSaved}:{profile:Row;onSaved:()=>void}) {
  const [form,setForm]=useState({
    name:String(profile.name??""), industry:String(profile.industry??"general"),
    country:String(profile.country??"KE"), currency:String(profile.currency??"KES"),
    timezone:String(profile.timezone??"Africa/Nairobi"), reason:"Approved organization profile update",
  });
  const [saving,setSaving]=useState(false);
  useEffect(()=>setForm({
    name:String(profile.name??""), industry:String(profile.industry??"general"),
    country:String(profile.country??"KE"), currency:String(profile.currency??"KES"),
    timezone:String(profile.timezone??"Africa/Nairobi"), reason:"Approved organization profile update",
  }),[profile.id,profile.name,profile.industry,profile.country,profile.currency,profile.timezone]);
  async function submit(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    const payload={name:form.name.trim(),industry:form.industry.trim(),country:form.country.trim().toUpperCase(),currency:form.currency.trim().toUpperCase(),timezone:form.timezone.trim(),reason:form.reason.trim()};
    if(!payload.name||payload.name.length<2||!payload.industry||payload.industry.length<2||! /^[A-Z]{2}$/.test(payload.country)||! /^[A-Z]{3}$/.test(payload.currency)||!payload.timezone||payload.reason.length<3){
      toast.error("Enter a valid organization name, industry, ISO country and currency codes, timezone and audit reason.");
      return;
    }
    setSaving(true);
    try{
      await apiRequest(`/admin/platform/organizations/${Number(profile.id)}`,{method:"PATCH",body:payload});
      toast.success("Organization profile updated and audited");
      onSaved();
    }catch(error){toast.error(describeApiError(error));}
    finally{setSaving(false);}
  }
  return <form onSubmit={submit} className="space-y-3 rounded-lg border bg-card p-4">
    <div><h3 className="font-semibold">Edit organization profile</h3><p className="text-xs text-muted-foreground">Changes are persisted through the platform API. The organization URL slug and subscription are not changed here.</p></div>
    <div className="grid gap-3 sm:grid-cols-2">
      {(["name","industry","country","currency","timezone"] as const).map(key=><label key={key} className="text-xs font-medium capitalize">{key.replaceAll("_"," ")}<input required minLength={key==="name"||key==="industry"?2:undefined} maxLength={key==="country"?2:key==="currency"?3:key==="name"?200:key==="industry"?100:80} pattern={key==="country"?"[A-Za-z]{2}":key==="currency"?"[A-Za-z]{3}":undefined} autoComplete="off" value={form[key]} onChange={event=>setForm(current=>({...current,[key]:key==="country"||key==="currency"?event.target.value.toUpperCase():event.target.value}))} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"/></label>)}
    </div>
    <label className="block text-xs font-medium">Reason for change<input required minLength={3} maxLength={500} value={form.reason} onChange={event=>setForm(current=>({...current,reason:event.target.value}))} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"/></label>
    <div className="flex flex-wrap items-center gap-2"><Button type="submit" disabled={saving}>{saving?"Saving…":"Save organization profile"}</Button><span className="text-xs text-muted-foreground">The URL slug and subscription are read-only here. Changes are audit logged.</span></div>
  </form>;
}

function OrganizationModuleActivationEditor({profile,can,isRoot,onSaved}:{profile:Row;can:(permission:string)=>boolean;isRoot:boolean;onSaved:()=>void}) {
  const moduleRows=rowsFrom(profile.modules);
  const entitled=moduleRows.filter(item=>item.entitled===true);
  const [enabledModules,setEnabledModules]=useState<string[]>(()=>entitled.filter(item=>item.enabled===true).map(item=>String(item.module_key)));
  const [reason,setReason]=useState("Approved organization module access change");
  const [saving,setSaving]=useState(false);
  useEffect(()=>{
    setEnabledModules(entitled.filter(item=>item.enabled===true).map(item=>String(item.module_key)));
  },[profile.id,JSON.stringify(moduleRows)]);
  async function publicationAction(item:Row,action:"publish"|"unpublish"){
    const moduleId=Number(item.module_id);
    if(!Number.isInteger(moduleId)||moduleId<=0){toast.error("Module catalogue ID is missing; refresh the organization profile.");return;}
    if(reason.trim().length<3){toast.error("Enter a reason for this catalogue change.");return;}
    setSaving(true);
    try{
      await apiRequest(`/admin/platform/modules/${moduleId}/${action}`,{
        method:"POST",
        body:{reason:reason.trim()},
      });
      toast.success(action==="publish"?"Module published directly to the platform catalogue":"Module unpublished from the platform catalogue");
      onSaved();
    }catch(error){toast.error(describeApiError(error));}
    finally{setSaving(false);}
  }
  async function submit(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(reason.trim().length<3){toast.error("Enter a reason for the module access change.");return;}
    setSaving(true);
    try{
      await apiRequest(`/admin/platform/organizations/${Number(profile.id)}/modules`,{
        method:"PUT",body:{modules:enabledModules,reason:reason.trim()},
      });
      toast.success("Organization module access updated and audit logged");
      onSaved();
    }catch(error){toast.error(describeApiError(error));}
    finally{setSaving(false);}
  }
  return <form onSubmit={submit} className="space-y-4 rounded-xl border bg-card p-4">
    <div><h3 className="font-semibold">Module activation and access</h3><p className="mt-1 text-xs text-muted-foreground">Enable or disable modules for this organization. Only modules covered by its active subscription and published in the platform catalog can be enabled. Disabling access preserves existing business records.</p></div>
    <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
      {moduleRows.map(item=>{
        const key=String(item.module_key??"");
        const eligible=item.entitled===true;
        const checked=eligible&&enabledModules.includes(key);
        return <label key={key} className={"flex items-center gap-3 rounded-lg border p-3 text-sm "+(!eligible?"opacity-60":"")}>
          <input type="checkbox" checked={checked} disabled={!eligible||saving} onChange={event=>setEnabledModules(current=>event.target.checked?[...new Set([...current,key])].sort():current.filter(value=>value!==key))} className="size-4"/>
          <span className="min-w-0 flex-1"><span className="block font-medium">{String(item.name??key)}</span><span className="block text-xs text-muted-foreground">{key} · {eligible?(checked?"Enabled":"Disabled"):"Not entitled / unavailable"} · Catalogue: {String(item.catalog_status??"unknown")}</span>
            {isRoot&&can("modules.publish")&&<span className="mt-2 flex flex-wrap gap-2">
              {["active","beta"].includes(String(item.catalog_status))
                ? <Button type="button" size="sm" variant="outline" disabled={saving} onClick={event=>{event.preventDefault();void publicationAction(item,"unpublish");}}>Unpublish</Button>
                : item.publication_status==="pending"
                  ? <span className="text-xs text-amber-700">Publication is managed directly by Superadmin</span>
                  : <Button type="button" size="sm" variant="outline" disabled={saving} onClick={event=>{event.preventDefault();void publicationAction(item,"publish");}}>Publish module</Button>}
            </span>}
          </span>
        </label>;
      })}
      {!moduleRows.length&&<p className="text-sm text-muted-foreground">No platform modules are configured in the catalog yet.</p>}
    </div>
    <label className="block text-xs font-medium">Reason for change<input required minLength={3} maxLength={500} value={reason} onChange={event=>setReason(event.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm"/></label>
    <div className="flex flex-wrap items-center justify-between gap-2"><p className="text-xs text-muted-foreground">{enabledModules.length} of {entitled.length} entitled modules enabled · Subscription entitlements are unchanged</p><Button type="submit" disabled={saving||!entitled.length}>{saving?"Saving…":"Save module access"}</Button></div>
  </form>;
}

type OrganizationProfileQuery = { data?: Row; isPending: boolean; isError: boolean; error: unknown };
function OrganizationProfileSummary({query,onRetry}:{query:OrganizationProfileQuery;onRetry:()=>void}) {
  if(query.isPending) return <div className="rounded-lg border p-4 text-sm text-muted-foreground" aria-live="polite">Loading organization profile from the platform API…</div>;
  if(query.isError) return <div role="alert" className="rounded-lg border border-destructive/30 p-4 text-sm text-destructive">The organization profile could not be loaded. {describeApiError(query.error)} <Button size="sm" variant="outline" className="ml-2" onClick={onRetry}>Retry profile</Button></div>;
  const profile=query.data;
  if(!profile) return <div role="status" className="rounded-lg border p-4 text-sm text-muted-foreground">The platform API returned no organization profile.</div>;
  const list=(key:string):Row[]=>rowsFrom(profile[key]);
  const owner=profile.owner&&typeof profile.owner==="object"&&!Array.isArray(profile.owner)?profile.owner as Row:null;
  const subscription=profile.subscription&&typeof profile.subscription==="object"&&!Array.isArray(profile.subscription)?profile.subscription as Row:null;
  const table=(title:string,rows:Row[],columns:string[]) => <section className="min-w-0 rounded-lg border p-3"><h3 className="mb-2 text-sm font-semibold">{title} <span className="font-normal text-muted-foreground">({rows.length})</span></h3>{!rows.length?<p className="text-sm text-muted-foreground">No records available.</p>:<div className="overflow-x-auto"><table className="w-full min-w-[420px] text-left text-xs"><thead><tr>{columns.map(key=><th key={key} className="px-2 py-2 capitalize">{key.replaceAll("_"," ")}</th>)}</tr></thead><tbody>{rows.map((row,index)=><tr key={String(row.id??row.user_id??row.key??index)} className="border-t">{columns.map(key=><td key={key} className="max-w-[240px] px-2 py-2 align-top">{row[key]==null?"—":typeof row[key]==="object"?JSON.stringify(row[key]):String(row[key])}</td>)}</tr>)}</tbody></table></div>}</section>;
  return <section className="space-y-4 rounded-xl border bg-muted/20 p-4">
    <div className="flex flex-wrap items-center justify-between gap-2"><div><h3 className="font-semibold">Organization profile</h3><p className="text-xs text-muted-foreground">Live profile, membership, commercial status, entitlements and audit activity</p></div><span className={"rounded-full border px-2 py-1 text-xs "+(profile.is_active?"text-emerald-700":"text-destructive")}>{profile.is_active?"Active":"Inactive"}</span></div>
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {([["Organization",profile.name],["Organization ID",profile.id],["URL slug",profile.slug],["Industry",profile.industry],["Country",profile.country],["Currency",profile.currency],["Timezone",profile.timezone],["Active members",profile.member_count]] as [string,unknown][]).map(([label,value])=><div key={label} className="rounded-lg border bg-card p-3"><p className="text-xs text-muted-foreground">{label}</p><p className="mt-1 break-words text-sm font-medium">{value==null?"—":String(value)}</p></div>)}
    </div>
    <div className="grid gap-3 md:grid-cols-2">
      <div className="rounded-lg border bg-card p-3"><h3 className="text-sm font-semibold">Organization owner</h3>{owner?<p className="mt-2 text-sm">{String(owner.full_name??"—")} · {String(owner.email??"—")} <span className="text-xs text-muted-foreground">({owner.is_active?"active":"inactive"})</span></p>:<p className="mt-2 text-sm text-muted-foreground">No owner account is assigned.</p>}</div>
      <div className="rounded-lg border bg-card p-3"><h3 className="text-sm font-semibold">Current subscription</h3>{subscription?<p className="mt-2 text-sm">{String(subscription.plan_name??"Unlabelled plan")} · {String(subscription.status)} · {String(subscription.amount)} {String(subscription.currency)} / {String(subscription.billing_interval)}<span className="mt-1 block text-xs text-muted-foreground">Ends: {String(subscription.ends_at??"No end date")} · Auto-renew: {subscription.auto_renew?"Yes":"No"}</span></p>:<p className="mt-2 text-sm text-muted-foreground">No subscription record is currently active.</p>}</div>
    </div>
    {table("Organization administrators",list("administrators"),["full_name","email","role","is_active"])}
    {table("Members",list("members"),["full_name","email","role","branch_scope","is_active"])}
    {(profile.member_count_truncated===true||Number(profile.member_count??0)>list("members").length)&&<p className="text-xs text-muted-foreground">Member list is capped at 100 records. The API reports that additional members exist.</p>}
    {table("Branches",list("branches"),["code","name","address","is_active","created_at"])}
    {table("Subscription payments",list("payments"),["amount","currency","method","reference","status","created_at"])}
    {table("Enabled and available modules",list("modules"),["name","module_key","product_name","catalog_status","enabled","source"])}
    {table("Effective entitlements",list("effective_entitlements"),["key","enabled","limit","source"])}
    {table("Manual entitlement overrides",list("entitlements"),["key","enabled","limit","source","reason","expires_at"])}
    {table("Recent organization audit activity",list("activity"),["created_at","actor_user_id","action","resource_type","resource_id","detail"])}
  </section>;
}
