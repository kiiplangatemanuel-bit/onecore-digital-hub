import { useEffect, useMemo, useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Row = Record<string, unknown>;
type Tab = "leads"|"customers"|"contracts"|"projects"|"staff"|"followups"|"documents"|"support"|"reports";
const tabs: {id:Tab;label:string;path:string}[] = [
 {id:"leads",label:"Sales pipeline",path:"/corporate/leads"},
 {id:"customers",label:"Customers",path:"/corporate/customers"},
 {id:"contracts",label:"Contracts",path:"/corporate/contracts"},
 {id:"projects",label:"Projects",path:"/corporate/projects"},
 {id:"staff",label:"Staff directory",path:"/corporate/staff"},
 {id:"followups",label:"Follow-ups",path:"/corporate/followups"},
 {id:"documents",label:"Documents",path:"/corporate/documents"},
 {id:"support",label:"Support",path:"/corporate/support-tickets"},
 {id:"reports",label:"Reports",path:"/corporate/reports"},
];
const columns: Record<Tab,string[]> = {
 leads:["company_name","contact_name","email","service_interest","stage","estimated_value","assigned_to","next_follow_up_at"],
 customers:["legal_name","email","phone","country","status","account_owner_id"],
 contracts:["contract_number","title","customer_id","status","value","currency","end_date"],
 projects:["name","customer_id","status","project_manager_id","due_date","budget","currency"],
 staff:["name","email","platform_role","team","job_title","is_active"],
 followups:["subject","lead_id","assigned_to","due_at","channel","status"],
 documents:["name","category","customer_id","project_id","contract_id","content_type","created_at"],
 support:["ticket_number","subject","category","status","priority","contact_name","contact_email","assigned_to_user_id"],
 reports:["won_sales_value","active_and_sent_contract_value","active_project_budget","overdue_followups"],
};
function pretty(value:unknown) { if(value===null||value===undefined||value==="")return "—"; if(typeof value==="object")return JSON.stringify(value); return String(value); }
export const Route = createFileRoute("/admin/corporate")({
 head: () => pageHead({title:"Corporate Management Suite",description:"OneCore internal sales, customer, contract, delivery and support operations.",path:"/admin/corporate",noindex:true}),
 component: CorporateManagement,
});
function CorporateManagement() {
 const [tab,setTab]=useState<Tab>("leads");
 const [leadForm,setLeadForm]=useState({company_name:"",contact_name:"",email:"",phone:"",service_interest:"",source:"website",estimated_value:"0",currency:"KES",next_follow_up_at:"",notes:""});
 const [staffForm,setStaffForm]=useState({user_id:"",team:"sales",job_title:""});
 const [customerForm,setCustomerForm]=useState({legal_name:"",contact_name:"",email:"",phone:"",country:"KE",notes:""});
 const [contractForm,setContractForm]=useState({customer_id:"",contract_number:"",title:"",value:"0",currency:"KES",document_key:"",terms_summary:""});
 const [projectForm,setProjectForm]=useState({customer_id:"",contract_id:"",name:"",description:"",budget:"0",currency:"KES"});
 const qc=useQueryClient();
 useEffect(()=>{if(!getAccessToken())window.location.replace("/admin/login?next=%2Fadmin%2Fcorporate");},[]);
 const active=tabs.find(x=>x.id===tab)!;
 const query=useQuery({queryKey:["corporate-suite",tab],queryFn:()=>apiRequest<unknown>(active.path),enabled:!!getAccessToken(),retry:false});
 const dashboard=useQuery({queryKey:["corporate-suite","dashboard"],queryFn:()=>apiRequest<Row>("/corporate/dashboard"),enabled:!!getAccessToken(),retry:false});
 const create=async(path:string,body:unknown)=>{await apiRequest(path,{method:"POST",body});await qc.invalidateQueries({queryKey:["corporate-suite"]});toast.success("Record saved");};
 const submitLead=(e:FormEvent)=>{e.preventDefault();void create("/corporate/leads",{...leadForm,estimated_value:Number(leadForm.estimated_value),next_follow_up_at:leadForm.next_follow_up_at?new Date(leadForm.next_follow_up_at).toISOString():null});};
 const submitStaff=(e:FormEvent)=>{e.preventDefault();void create("/corporate/staff",{...staffForm,user_id:Number(staffForm.user_id)});};
 const submitCustomer=(e:FormEvent)=>{e.preventDefault();void create("/corporate/customers",customerForm);};
 const submitContract=(e:FormEvent)=>{e.preventDefault();void create("/corporate/contracts",{...contractForm,customer_id:Number(contractForm.customer_id),value:Number(contractForm.value)});};
 const submitProject=(e:FormEvent)=>{e.preventDefault();void create("/corporate/projects",{...projectForm,customer_id:Number(projectForm.customer_id),contract_id:projectForm.contract_id?Number(projectForm.contract_id):null,budget:Number(projectForm.budget)});};
 const rows=useMemo(()=>Array.isArray(query.data)?query.data:[],[query.data]);
 const displayRows=useMemo(()=>tab==="reports"&&query.data&&typeof query.data==="object"?Object.entries(query.data as Row).map(([name,value])=>({name,value})):rows,[tab,query.data,rows]);
 const displayColumns=tab==="reports"?["name","value"]:columns[tab];
 const stages=(dashboard.data?.stage_counts??{}) as Record<string,unknown>;
 const metric=(key:string)=>pretty(dashboard.data?.[key]);
 const convertTicket=async(id:unknown)=>{try{await apiRequest(`/corporate/support-tickets/${id}/convert-to-lead`,{method:"POST"});await qc.invalidateQueries({queryKey:["corporate-suite"]});toast.success("Enquiry assigned and added to the sales pipeline");}catch(e){toast.error(e instanceof Error?e.message:"Could not convert enquiry");}};
 const updateStage=async(id:unknown,stage:string)=>{try{await apiRequest(`/corporate/leads/${id}`,{method:"PATCH",body:{stage}});await qc.invalidateQueries({queryKey:["corporate-suite"]});toast.success("Lead stage updated");}catch(e){toast.error(e instanceof Error?e.message:"Could not update lead");}};
 const convertLead=async(id:unknown)=>{try{await apiRequest(`/corporate/leads/${id}/convert-to-customer`,{method:"POST"});await qc.invalidateQueries({queryKey:["corporate-suite"]});toast.success("Won lead converted to customer");}catch(e){toast.error(e instanceof Error?e.message:"Could not convert lead");}};
 const completeFollowup=async(id:unknown)=>{try{await apiRequest(`/corporate/followups/${id}/complete`,{method:"POST"});await qc.invalidateQueries({queryKey:["corporate-suite"]});toast.success("Follow-up completed");}catch(e){toast.error(e instanceof Error?e.message:"Could not complete follow-up");}};
 const errorText=query.error instanceof Error?query.error.message:dashboard.error instanceof Error?dashboard.error.message:"";
 const field=(label:string,value:string,onChange:(v:string)=>void,type="text",required=true)=><label className="grid gap-1 text-sm"><span className="font-medium text-slate-700">{label}</span><input className="min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900" type={type} value={value} required={required} onChange={e=>onChange(e.target.value)}/></label>;
 return <main className="min-h-screen bg-slate-50 px-4 py-6 text-slate-900 md:px-8">
  <div className="mx-auto max-w-7xl space-y-6">
   <header className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-slate-950 p-6 text-white"><div><p className="text-xs font-bold uppercase tracking-[.2em] text-rose-400">OneCore · Internal Operations</p><h1 className="mt-2 text-2xl font-bold md:text-3xl">Corporate Management Suite</h1><p className="mt-1 text-sm text-slate-300">Global sales, customer accounts, contracts, delivery and support.</p></div><a className="rounded-lg border border-white/30 px-4 py-2 text-sm font-semibold hover:bg-white/10" href="/superadmin">Back to Superadmin</a></header>
   {errorText&&<div role="alert" className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">{errorText} — this workspace requires a platform administrator account with verified MFA.</div>}
   <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
    {[["Total leads",metric("leads_total")],["Customers",metric("customers")],["Active contracts",metric("active_contracts")],["Active projects",metric("active_projects")],["Open pipeline",metric("open_pipeline_value")],["Won sales value",metric("won_pipeline_value")],["Active staff",metric("active_staff")],["Open support tickets",metric("open_support_tickets")]].map(([label,value])=><div key={label} className="rounded-xl border bg-white p-4 shadow-sm"><p className="text-xs text-slate-500">{label}</p><p className="mt-2 text-2xl font-bold tabular-nums">{value}</p></div>)}
   </section>
   <section className="rounded-xl border bg-white p-4 shadow-sm"><h2 className="font-semibold">Sales pipeline</h2><div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">{Object.entries(stages).map(([s,n])=><div key={s} className="rounded-lg bg-slate-50 p-3"><p className="text-xs capitalize text-slate-500">{s}</p><p className="text-xl font-bold">{pretty(n)}</p></div>)}</div></section>
   <nav className="flex gap-2 overflow-x-auto pb-1">{tabs.map(t=><button key={t.id} onClick={()=>setTab(t.id)} className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm font-semibold ${tab===t.id?"bg-rose-700 text-white":"border bg-white text-slate-700 hover:bg-slate-100"}`}>{t.label}</button>)}</nav>
   {tab==="leads"&&<form onSubmit={submitLead} className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-4"><h2 className="sm:col-span-2 lg:col-span-4 font-semibold">Add sales lead · automatically assigned to the least-loaded sales team member</h2>{field("Company",leadForm.company_name,v=>setLeadForm({...leadForm,company_name:v}))}{field("Contact name",leadForm.contact_name,v=>setLeadForm({...leadForm,contact_name:v}))}{field("Email",leadForm.email,v=>setLeadForm({...leadForm,email:v}),"email")}{field("Phone",leadForm.phone,v=>setLeadForm({...leadForm,phone:v}))}{field("Service interest",leadForm.service_interest,v=>setLeadForm({...leadForm,service_interest:v}))}{field("Estimated value",leadForm.estimated_value,v=>setLeadForm({...leadForm,estimated_value:v}),"number")}{field("Currency",leadForm.currency,v=>setLeadForm({...leadForm,currency:v}))}{field("Next follow-up",leadForm.next_follow_up_at,v=>setLeadForm({...leadForm,next_follow_up_at:v}),"datetime-local",false)}<label className="grid gap-1 text-sm sm:col-span-2"><span className="font-medium">Notes</span><textarea className="rounded-lg border p-2" value={leadForm.notes} onChange={e=>setLeadForm({...leadForm,notes:e.target.value})}/></label><button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white">Create lead</button></form>}
   {tab==="staff"&&<form onSubmit={submitStaff} className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-3"><h2 className="sm:col-span-3 font-semibold">Add an existing OneCore user to the corporate staff directory</h2>{field("Existing user ID",staffForm.user_id,v=>setStaffForm({...staffForm,user_id:v}),"number")}{field("Team",staffForm.team,v=>setStaffForm({...staffForm,team:v}))}{field("Job title",staffForm.job_title,v=>setStaffForm({...staffForm,job_title:v}))}<button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white sm:col-span-3">Add staff member</button></form>}
   {tab==="customers"&&<form onSubmit={submitCustomer} className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-3"><h2 className="sm:col-span-3 font-semibold">Register customer account</h2>{field("Legal name",customerForm.legal_name,v=>setCustomerForm({...customerForm,legal_name:v}))}{field("Contact name",customerForm.contact_name,v=>setCustomerForm({...customerForm,contact_name:v}))}{field("Email",customerForm.email,v=>setCustomerForm({...customerForm,email:v}),"email",false)}{field("Phone",customerForm.phone,v=>setCustomerForm({...customerForm,phone:v}),"text",false)}{field("Country code",customerForm.country,v=>setCustomerForm({...customerForm,country:v}))}<button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white">Create customer</button></form>}
   {tab==="contracts"&&<form onSubmit={submitContract} className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-3"><h2 className="sm:col-span-3 font-semibold">Create customer contract</h2>{field("Customer ID",contractForm.customer_id,v=>setContractForm({...contractForm,customer_id:v}),"number")}{field("Contract number",contractForm.contract_number,v=>setContractForm({...contractForm,contract_number:v}))}{field("Title",contractForm.title,v=>setContractForm({...contractForm,title:v}))}{field("Value",contractForm.value,v=>setContractForm({...contractForm,value:v}),"number")}{field("Currency",contractForm.currency,v=>setContractForm({...contractForm,currency:v}))}{field("Private document storage key",contractForm.document_key,v=>setContractForm({...contractForm,document_key:v}),"text",false)}<button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white">Create contract</button></form>}
   {tab==="projects"&&<form onSubmit={submitProject} className="grid gap-3 rounded-xl border bg-white p-4 shadow-sm sm:grid-cols-3"><h2 className="sm:col-span-3 font-semibold">Create service delivery project</h2>{field("Customer ID",projectForm.customer_id,v=>setProjectForm({...projectForm,customer_id:v}),"number")}{field("Contract ID",projectForm.contract_id,v=>setProjectForm({...projectForm,contract_id:v}),"number",false)}{field("Project name",projectForm.name,v=>setProjectForm({...projectForm,name:v}))}{field("Budget",projectForm.budget,v=>setProjectForm({...projectForm,budget:v}),"number")}{field("Currency",projectForm.currency,v=>setProjectForm({...projectForm,currency:v}))}<button className="rounded-lg bg-rose-700 px-4 py-2 font-semibold text-white">Create project</button></form>}
   <section className="overflow-hidden rounded-xl border bg-white shadow-sm"><div className="flex flex-wrap items-center justify-between gap-2 border-b p-4"><div><h2 className="font-semibold">{tabs.find(t=>t.id===tab)?.label}</h2><p className="text-xs text-slate-500">{displayRows.length} records shown · data from OneCore API</p></div><button onClick={()=>{void query.refetch();void dashboard.refetch();}} className="rounded-lg border px-3 py-2 text-sm">Refresh</button></div>
    {query.isLoading?<p className="p-6 text-sm text-slate-500">Loading records…</p>:displayRows.length===0?<p className="p-6 text-sm text-slate-500">No records found.</p>:<div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr>{displayColumns.map(col=><th key={col} className="px-3 py-3">{col.replaceAll("_"," ")}</th>)}{(tab==="leads"||tab==="support"||tab==="followups")&&<th className="px-3 py-3">Action</th>}</tr></thead><tbody className="divide-y">{displayRows.map((row,index)=><tr key={String(row.id??index)} className="hover:bg-slate-50">{displayColumns.map(col=><td key={col} className="max-w-[220px] truncate px-3 py-3">{tab==="leads"&&col==="stage"?<select className="rounded border p-1" value={String(row.stage)} onChange={e=>void updateStage(row.id,e.target.value)}>{["new","qualified","proposal","negotiation","won","lost"].map(s=><option key={s}>{s}</option>)}</select>:pretty(row[col])}</td>)}{tab==="support"&&<td className="px-3 py-3"><button onClick={()=>void convertTicket(row.id)} className="rounded bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white">Convert to lead</button></td>}{tab==="leads"&&row.stage==="won"&&<td className="px-3 py-3"><button onClick={()=>void convertLead(row.id)} className="rounded bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white">Convert to customer</button></td>}{tab==="followups"&&<td className="px-3 py-3"><button onClick={()=>void completeFollowup(row.id)} className="rounded border px-3 py-1.5 text-xs">Complete</button></td>}</tr>)}</tbody></table></div>}
   </section>
   <p className="text-xs text-slate-500">Corporate records are restricted to platform administrators and are separate from each customer's tenant CRM. Document entries store private object references; this screen does not create public file links.</p>
  </div>
 </main>;
}
