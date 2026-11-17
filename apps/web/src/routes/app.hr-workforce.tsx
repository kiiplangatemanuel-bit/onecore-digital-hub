import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { apiRequest, describeApiError } from "@/lib/api";
import { pageHead } from "@/lib/site";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

export const Route = createFileRoute("/app/hr-workforce")({
  head: () => pageHead("HR Workforce | OneCore", "Guided HR lifecycle and employee self-service."),
  component: HRWorkforcePage,
});
const workflows = [
 {id:"candidates",label:"Recruitment & applicants",fields:["Position applied for","Candidate email","Phone","Application source","CV/document URL","Screening notes"]},
 {id:"contracts",label:"Contracts",fields:["Contract type","Start date","End date","Agreed salary","Currency","Signed contract URL"]},
 {id:"onboarding",label:"Onboarding",fields:["Start date","Onboarding checklist","Documents required","Equipment to issue","Induction owner"]},
 {id:"shifts",label:"Shifts & workforce",fields:["Shift date","Start time","End time","Work location","Required roles","Break minutes"]},
 {id:"reviews",label:"Performance reviews",fields:["Review period","Objectives","Self-assessment","Manager feedback","Rating","Development plan"]},
 {id:"training",label:"Training & development",fields:["Course","Provider","Start date","Completion date","Training cost","Certificate URL"]},
 {id:"disciplinary",label:"Disciplinary management",fields:["Case reference","Allegation","Incident date","Investigator","Hearing date","Evidence summary","Outcome"]},
 {id:"statutory-filings",label:"Statutory filings",fields:["Authority (KRA/NSSF/SHA)","Filing period","Return type","Amount due","Due date","Provider reference","Receipt URL"]},
 {id:"payment-instructions",label:"External payment instructions",fields:["Provider/bank","Beneficiary","Amount","Currency","Destination reference","Payment reference","Approval reference"]},
];
const statuses:Record<string,string[]>={candidates:["screening","shortlisted","interview","offered","hired","rejected","withdrawn"],contracts:["pending_signature","active","renewal_due","expired","terminated"],onboarding:["in_progress","awaiting_documents","ready_for_work","completed","cancelled"],shifts:["published","assigned","completed","cancelled"],reviews:["self_assessment","manager_review","calibration","acknowledged","closed"],training:["enrolled","in_progress","completed","failed","cancelled"],disciplinary:["investigation","hearing_scheduled","decision_pending","warning_issued","appealed","closed"],"statutory-filings":["review","approved","ready_to_submit","submitted","accepted","rejected","payment_pending","paid","reconciled"],"payment-instructions":["approved","queued","sent","confirmed","failed","reversed"]};
function HRWorkforcePage(){
 const [kind,setKind]=useState("candidates"),[title,setTitle]=useState(""),[employeeId,setEmployeeId]=useState(""),[branchId,setBranchId]=useState(""),[values,setValues]=useState<Record<string,string>>({});
 const [requestTitle,setRequestTitle]=useState(""),[requestDetails,setRequestDetails]=useState("");
 const [leaveType,setLeaveType]=useState("annual"),[leaveStart,setLeaveStart]=useState(""),[leaveEnd,setLeaveEnd]=useState(""),[leaveDays,setLeaveDays]=useState("1"),[leaveReason,setLeaveReason]=useState("");
 const [payrollRunId,setPayrollRunId]=useState(""),[authority,setAuthority]=useState("KRA");
 const qc=useQueryClient(), selected=workflows.find(w=>w.id===kind)!;
 const records=useQuery({queryKey:["hr-workforce",kind],queryFn:()=>apiRequest<any[]>("/api/v1/hr/workforce/"+kind)});
 const create=useMutation({mutationFn:()=>apiRequest("/api/v1/hr/workforce/"+kind,{method:"POST",body:JSON.stringify({title,employee_id:employeeId?Number(employeeId):null,branch_id:branchId||null,payload:values,employee_visible:false})}),onSuccess:()=>{toast.success("HR record created");setTitle("");setEmployeeId("");setBranchId("");setValues({});qc.invalidateQueries({queryKey:["hr-workforce",kind]});},onError:e=>toast.error(describeApiError(e))});
 const transition=useMutation({mutationFn:(v:{id:number,status:string})=>apiRequest("/api/v1/hr/workforce/"+kind+"/"+v.id+"/transition",{method:"POST",body:JSON.stringify({status:v.status,reason:"Status updated in HR workspace"})}),onSuccess:()=>qc.invalidateQueries({queryKey:["hr-workforce",kind]}),onError:e=>toast.error(describeApiError(e))});
 const profile=useQuery({queryKey:["hr-self-service"],queryFn:()=>apiRequest<any>("/api/v1/hr/self-service/me")});
 const slips=useQuery({queryKey:["hr-self-payslips"],queryFn:()=>apiRequest<any[]>("/api/v1/hr/self-service/payslips")});
 const leaveRows=useQuery({queryKey:["hr-self-leave"],queryFn:()=>apiRequest<any[]>("/api/v1/hr/self-service/leave")});
 const leave=useMutation({mutationFn:()=>apiRequest("/api/v1/hr/self-service/leave",{method:"POST",body:JSON.stringify({leave_type:leaveType,start_date:leaveStart,end_date:leaveEnd,days:leaveDays,reason:leaveReason})}),onSuccess:()=>{toast.success("Leave request submitted");setLeaveReason("");qc.invalidateQueries({queryKey:["hr-self-leave"]});},onError:e=>toast.error(describeApiError(e))});
 const packageReturn=useMutation({mutationFn:()=>apiRequest("/api/v1/hr/statutory-filings/from-payroll/"+payrollRunId,{method:"POST",body:JSON.stringify({authority})}),onSuccess:()=>{toast.success("Statutory return package generated");qc.invalidateQueries({queryKey:["hr-workforce","statutory-filings"]});setKind("statutory-filings");},onError:e=>toast.error(describeApiError(e))});
 const request=useMutation({mutationFn:()=>apiRequest("/api/v1/hr/self-service/requests",{method:"POST",body:JSON.stringify({request_type:"other",title:requestTitle,details:requestDetails})}),onSuccess:()=>{toast.success("Request submitted");setRequestTitle("");setRequestDetails("");},onError:e=>toast.error(describeApiError(e))});
 return <SiteLayout><main className="mx-auto max-w-7xl space-y-6 px-4 py-8">
  <PageHero eyebrow="Customer workspace" title="HR & Workforce" intro="Guided recruitment, contracts, onboarding, shifts, performance, training, discipline, statutory workflows and employee self-service."/>
  <div className="grid gap-4 lg:grid-cols-2">
   <Section title="Create HR workflow" intro="Choose a process and complete its fields. All records are scoped to the active organisation and branch.">
    <div className="grid gap-3 sm:grid-cols-2">
     <label className="text-sm">Workflow<select className="mt-1 w-full rounded-md border bg-background p-2" value={kind} onChange={e=>{setKind(e.target.value);setValues({});}}>{workflows.map(w=><option key={w.id} value={w.id}>{w.label}</option>)}</select></label>
     <label className="text-sm">Title<input className="mt-1 w-full rounded-md border bg-background p-2" value={title} onChange={e=>setTitle(e.target.value)}/></label>
     <label className="text-sm">Employee ID (optional)<input className="mt-1 w-full rounded-md border bg-background p-2" value={employeeId} onChange={e=>setEmployeeId(e.target.value)}/></label>
     <label className="text-sm">Branch ID (optional)<input className="mt-1 w-full rounded-md border bg-background p-2" value={branchId} onChange={e=>setBranchId(e.target.value)}/></label>
     {selected.fields.map((field,i)=><label key={field} className="text-sm">{field}<textarea rows={i===selected.fields.length-1?2:1} className="mt-1 w-full rounded-md border bg-background p-2" value={values[field]||""} onChange={e=>setValues(v=>({...v,[field]:e.target.value}))}/></label>)}
    </div><Button className="mt-4" disabled={!title.trim()||create.isPending} onClick={()=>create.mutate()}>{create.isPending?"Saving…":"Create record"}</Button>
   </Section>
   <Section title="Employee self-service" intro="The employee is resolved from the signed-in account email; the client cannot select another employee.">
    {profile.data?.employee?<div className="space-y-2 text-sm"><p className="font-semibold">{profile.data.employee.first_name} {profile.data.employee.last_name}</p><p>{profile.data.employee.employee_number} · {profile.data.employee.job_title}</p><p>{profile.data.employee.department} · {profile.data.employee.employment_status}</p><h3 className="border-t pt-3 font-semibold">Submit an HR request</h3><input className="w-full rounded-md border bg-background p-2" placeholder="Request title" value={requestTitle} onChange={e=>setRequestTitle(e.target.value)}/><textarea className="w-full rounded-md border bg-background p-2" rows={3} placeholder="Request details" value={requestDetails} onChange={e=>setRequestDetails(e.target.value)}/><Button disabled={!requestTitle.trim()||requestDetails.trim().length<3||request.isPending} onClick={()=>request.mutate()}>Submit request</Button><h3 className="border-t pt-3 font-semibold">Request leave</h3><select className="w-full rounded-md border bg-background p-2" value={leaveType} onChange={e=>setLeaveType(e.target.value)}><option value="annual">Annual</option><option value="sick">Sick</option><option value="maternity">Maternity</option><option value="paternity">Paternity</option><option value="compassionate">Compassionate</option><option value="unpaid">Unpaid</option></select><div className="grid grid-cols-2 gap-2"><input type="date" className="rounded-md border bg-background p-2" value={leaveStart} onChange={e=>setLeaveStart(e.target.value)}/><input type="date" className="rounded-md border bg-background p-2" value={leaveEnd} onChange={e=>setLeaveEnd(e.target.value)}/></div><input className="w-full rounded-md border bg-background p-2" placeholder="Leave days" value={leaveDays} onChange={e=>setLeaveDays(e.target.value)}/><textarea className="w-full rounded-md border bg-background p-2" placeholder="Reason" value={leaveReason} onChange={e=>setLeaveReason(e.target.value)}/><Button disabled={!leaveStart||!leaveEnd||!leaveReason.trim()||leave.isPending} onClick={()=>leave.mutate()}>Submit leave request</Button><p className="text-xs font-semibold">My leave requests</p>{leaveRows.data?.map((r:any)=><p key={r.id}>{r.leave_type} · {r.start_date} · {r.status}</p>)}<h3 className="border-t pt-3 font-semibold">Recent payslips</h3>{slips.data?.map((p:any)=><p key={p.id}>{p.created_at.slice(0,10)} · {p.currency} {p.net_pay}</p>)}</div>:<p className="text-sm text-muted-foreground">{profile.isLoading?"Loading employee profile…":"Link this account email to an active employee profile to enable self-service."}</p>}
   </Section>
  </div>
  <Section title={selected.label} intro="Live tenant-scoped records and controlled lifecycle transitions.">
   {kind==="statutory-filings"&&<div className="mb-4 flex flex-wrap items-end gap-3 rounded-lg border p-3"><label className="text-sm">Approved payroll run ID<input className="mt-1 block rounded-md border bg-background p-2" value={payrollRunId} onChange={e=>setPayrollRunId(e.target.value)}/></label><label className="text-sm">Authority<select className="mt-1 block rounded-md border bg-background p-2" value={authority} onChange={e=>setAuthority(e.target.value)}><option>KRA</option><option>NSSF</option><option>SHA</option></select></label><Button disabled={!payrollRunId||packageReturn.isPending} onClick={()=>packageReturn.mutate()}>Generate return from payroll</Button></div>}
   {records.isLoading?<p>Loading…</p>:records.isError?<p>{describeApiError(records.error)}</p>:records.data?.length?<div className="space-y-3">{records.data.map((r:any)=><article key={r.id} className="rounded-lg border p-4"><div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="font-semibold">{r.title}</h3><p className="text-xs text-muted-foreground">#{r.id} · {r.status} · Employee {r.employee_id||"unassigned"}</p></div><select className="rounded-md border bg-background p-2 text-sm" defaultValue="" onChange={e=>{if(e.target.value)transition.mutate({id:r.id,status:e.target.value});e.target.value="";}}><option value="">Change status…</option>{(statuses[kind]||[]).map(s=><option key={s} value={s}>{s.replaceAll("_"," ")}</option>)}</select></div><div className="mt-3 grid gap-2 sm:grid-cols-2">{Object.entries(r.payload||{}).map(([k,v])=><p key={k} className="break-words text-sm"><span className="text-muted-foreground">{k}: </span>{String(v)}</p>)}</div></article>)}</div>:<p className="text-sm text-muted-foreground">No records yet.</p>}
  </Section>
 </main></SiteLayout>;
}
