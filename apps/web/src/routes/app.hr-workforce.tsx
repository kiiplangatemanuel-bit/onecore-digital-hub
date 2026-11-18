import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import { apiDownload, apiRequest, describeApiError, getActiveOrganizationId, getActiveBranchId } from "@/lib/api";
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
export const HR_WORKFLOW_STATUSES:Record<string,string[]>={candidates:["draft","applied","screening","shortlisted","interview","offered","hired","rejected","withdrawn"],contracts:["draft","pending_signature","active","renewal_due","expired","terminated"],onboarding:["not_started","in_progress","awaiting_documents","ready_for_work","completed","cancelled"],shifts:["draft","published","assigned","completed","cancelled"],reviews:["draft","self_assessment","manager_review","calibration","acknowledged","closed"],training:["planned","enrolled","in_progress","completed","failed","cancelled"],disciplinary:["open","investigation","hearing_scheduled","decision_pending","warning_issued","appealed","closed"],"statutory-filings":["draft","review","approved","ready_to_submit","submitted","accepted","rejected","payment_pending","paid","reconciled"],"payment-instructions":["draft","approved","queued","sent","confirmed","failed","reversed"]};
function HRWorkforcePage(){
 const [kind,setKind]=useState("candidates"),[title,setTitle]=useState(""),[employeeId,setEmployeeId]=useState(""),[branchId,setBranchId]=useState(""),[values,setValues]=useState<Record<string,string>>({});
 const [requestTitle,setRequestTitle]=useState(""),[requestDetails,setRequestDetails]=useState("");
 const [leaveType,setLeaveType]=useState("annual"),[leaveStart,setLeaveStart]=useState(""),[leaveEnd,setLeaveEnd]=useState(""),[leaveDays,setLeaveDays]=useState("1"),[leaveReason,setLeaveReason]=useState("");
 const [payrollRunId,setPayrollRunId]=useState(""),[authority,setAuthority]=useState("KRA");
 const [hireForm,setHireForm]=useState({employee_number:"",first_name:"",last_name:"",email:"",phone:"",department:"",job_title:"",employment_type:"permanent",hire_date:"",base_salary:"",currency:"KES",branch_id:""});
 const [interviewForm,setInterviewForm]=useState({scheduled_at:"",interviewer_user_ids:[] as number[],interview_type:"panel",location:"",meeting_url:"",notes:""});
 const [interviewOutcome,setInterviewOutcome]=useState<Record<string,{outcome:string;feedback:string}>>({});
 const [candidateSearch,setCandidateSearch]=useState("");
 const [candidateStatus,setCandidateStatus]=useState("");
 const [checklistDraft,setChecklistDraft]=useState({title:"",assigned_user_id:"",due_date:""});
 const [contractSignature,setContractSignature]=useState({signed_contract_url:"",signed_at:"",signed_by:""});


 const activeOrgId=getActiveOrganizationId()??"";
 const activeBranchId=getActiveBranchId()??"";
 const qc=useQueryClient(), selected=workflows.find(w=>w.id===kind)!;
 const records=useQuery({
  queryKey:["hr-workforce",activeOrgId,activeBranchId,kind,kind==="candidates"?candidateSearch:"",kind==="candidates"?candidateStatus:""],
  queryFn:()=>{
   const params=new URLSearchParams();
   if(kind==="candidates"&&candidateSearch.trim())params.set("search",candidateSearch.trim());
   if(kind==="candidates"&&candidateStatus)params.set("status",candidateStatus);
   if(activeBranchId)params.set("branch_id",activeBranchId);
   const suffix=params.toString();
   return apiRequest<any[]>("/api/v1/hr/workforce/"+kind+(suffix?"?"+suffix:""));
  },
 });
 const interviewers=useQuery({queryKey:["hr-workforce-interviewers",activeOrgId,activeBranchId],queryFn:()=>apiRequest<Array<{user_id:number;name:string;role:string}>>("/api/v1/hr/workforce/interviewers"),enabled:kind==="candidates",retry:false});
 const assignees=useQuery({queryKey:["hr-workforce-assignees",activeOrgId,activeBranchId],queryFn:()=>apiRequest<Array<{user_id:number;name:string;role:string;branch_scope:string}>>("/api/v1/hr/workforce/assignees"),enabled:kind==="onboarding",retry:false});
 const create=useMutation({mutationFn:()=>apiRequest("/api/v1/hr/workforce/"+kind,{method:"POST",body:JSON.stringify({title,employee_id:employeeId?Number(employeeId):null,branch_id:branchId||null,payload:values,employee_visible:false})}),onSuccess:()=>{toast.success("HR record created");setTitle("");setEmployeeId("");setBranchId("");setValues({});qc.invalidateQueries({queryKey:["hr-workforce",activeOrgId,activeBranchId,kind]});},onError:e=>toast.error(describeApiError(e))});
 const transition=useMutation({mutationFn:(v:{id:number,status:string})=>apiRequest("/api/v1/hr/workforce/"+kind+"/"+v.id+"/transition",{method:"POST",body:JSON.stringify({status:v.status,reason:"Status updated in HR workspace"})}),onSuccess:()=>qc.invalidateQueries({queryKey:["hr-workforce",activeOrgId,activeBranchId,kind]}),onError:e=>toast.error(describeApiError(e))});
 const scheduleInterview=useMutation({
  mutationFn:(v:{id:number})=>{
   const ids=interviewForm.interviewer_user_ids;
   if(!interviewForm.scheduled_at||!ids.length||ids.some(id=>!Number.isInteger(id)||id<1))throw new Error("Choose a future interview date/time and at least one eligible interviewer.");
   const scheduledAt=new Date(interviewForm.scheduled_at);
   if(Number.isNaN(scheduledAt.getTime())||scheduledAt.getTime()<=Date.now())throw new Error("Interview date and time must be in the future.");
   return apiRequest("/api/v1/hr/workforce/candidates/"+v.id+"/interviews",{method:"POST",body:JSON.stringify({
    scheduled_at:scheduledAt.toISOString(),interviewer_user_ids:[...new Set(ids)],interview_type:interviewForm.interview_type,
    location:interviewForm.location,meeting_url:interviewForm.meeting_url||null,notes:interviewForm.notes,
   })});
  },
  onSuccess:()=>{toast.success("Interview scheduled and interviewers notified");setInterviewForm(v=>({...v,scheduled_at:"",notes:""}));qc.invalidateQueries({queryKey:["hr-workforce",activeOrgId,activeBranchId,"candidates"]});},
  onError:e=>toast.error(describeApiError(e)),
 });
 const recordInterviewOutcome=useMutation({
  mutationFn:(v:{id:number;interviewId:string})=>{
   const form=interviewOutcome[v.interviewId]||{outcome:"passed",feedback:""};
   return apiRequest("/api/v1/hr/workforce/candidates/"+v.id+"/interviews/"+encodeURIComponent(v.interviewId)+"/outcome",{method:"POST",body:JSON.stringify(form)});
  },
  onSuccess:()=>{toast.success("Interview outcome saved");qc.invalidateQueries({queryKey:["hr-workforce",activeOrgId,activeBranchId,"candidates"]});},
  onError:e=>toast.error(describeApiError(e)),
 });
 const addChecklistItem=useMutation({
  mutationFn:(recordId:number)=>apiRequest<any>("/api/v1/hr/workforce/onboarding/"+recordId+"/checklist",{method:"POST",body:JSON.stringify({
   title:checklistDraft.title,assigned_user_id:checklistDraft.assigned_user_id?Number(checklistDraft.assigned_user_id):null,
   due_date:checklistDraft.due_date||null,
  })}),
  onSuccess:()=>{toast.success("Onboarding task assigned");setChecklistDraft({title:"",assigned_user_id:"",due_date:""});qc.invalidateQueries({queryKey:["hr-workforce",activeOrgId,activeBranchId,"onboarding"]});},
  onError:e=>toast.error(describeApiError(e)),
 });
 const updateChecklistItem=useMutation({
  mutationFn:(v:{recordId:number;itemId:string;completed:boolean})=>apiRequest<any>("/api/v1/hr/workforce/onboarding/"+v.recordId+"/checklist/"+encodeURIComponent(v.itemId),{method:"PATCH",body:JSON.stringify({completed:v.completed,notes:v.completed?"Task completed and verified":""})}),
  onSuccess:()=>{toast.success("Onboarding checklist updated");qc.invalidateQueries({queryKey:["hr-workforce",activeOrgId,activeBranchId,"onboarding"]});},
  onError:e=>toast.error(describeApiError(e)),
 });
 const recordContractSignature=useMutation({
  mutationFn:(recordId:number)=>{
   const signedAt=new Date(contractSignature.signed_at);
   if(!contractSignature.signed_contract_url.trim().startsWith("https://"))throw new Error("Provide a secure HTTPS signed-contract reference.");
   if(!contractSignature.signed_by.trim()||contractSignature.signed_by.trim().length<2)throw new Error("Enter the signer's full name.");
   if(!contractSignature.signed_at||Number.isNaN(signedAt.getTime())||signedAt.getTime()>Date.now())throw new Error("Enter a valid past signature date and time.");
   return apiRequest<any>("/api/v1/hr/workforce/contracts/"+recordId+"/signature",{method:"POST",body:JSON.stringify({
    signed_contract_url:contractSignature.signed_contract_url.trim(),signed_at:signedAt.toISOString(),signed_by:contractSignature.signed_by.trim(),
   })});
  },
  onSuccess:()=>{toast.success("Signed contract evidence recorded");setContractSignature({signed_contract_url:"",signed_at:"",signed_by:""});qc.invalidateQueries({queryKey:["hr-workforce",activeOrgId,activeBranchId,"contracts"]});},
  onError:e=>toast.error(describeApiError(e)),
 });
 const profile=useQuery({queryKey:["hr-self-service",activeOrgId,activeBranchId],queryFn:()=>apiRequest<any>("/api/v1/hr/self-service/me")});
 const slips=useQuery({queryKey:["hr-self-payslips",activeOrgId,activeBranchId],queryFn:()=>apiRequest<any[]>("/api/v1/hr/self-service/payslips")});
 const downloadSlip=useMutation({mutationFn:async(id:number)=>{const blob=await apiDownload("/api/v1/hr/self-service/payslips/"+id+".pdf");const url=URL.createObjectURL(blob);const link=document.createElement("a");link.href=url;link.download="onecore-payslip-"+id+".pdf";document.body.appendChild(link);link.click();link.remove();window.setTimeout(() => URL.revokeObjectURL(url), 1000);},onError:e=>toast.error(describeApiError(e))});
 const leaveRows=useQuery({queryKey:["hr-self-leave",activeOrgId,activeBranchId],queryFn:()=>apiRequest<any[]>("/api/v1/hr/self-service/leave")});
 const leave=useMutation({mutationFn:()=>apiRequest("/api/v1/hr/self-service/leave",{method:"POST",body:JSON.stringify({leave_type:leaveType,start_date:leaveStart,end_date:leaveEnd,days:leaveDays,reason:leaveReason})}),onSuccess:()=>{toast.success("Leave request submitted");setLeaveReason("");qc.invalidateQueries({queryKey:["hr-self-leave"]});},onError:e=>toast.error(describeApiError(e))});
 const packageReturn=useMutation({mutationFn:()=>apiRequest("/api/v1/hr/statutory-filings/from-payroll/"+payrollRunId,{method:"POST",body:JSON.stringify({authority})}),onSuccess:()=>{toast.success("Statutory return package generated");qc.invalidateQueries({queryKey:["hr-workforce","statutory-filings"]});setKind("statutory-filings");},onError:e=>toast.error(describeApiError(e))});
 const hire=useMutation({mutationFn:(id:number)=>apiRequest("/api/v1/hr/workforce/candidates/"+id+"/hire",{method:"POST",body:JSON.stringify({...hireForm,branch_id:hireForm.branch_id||null,recurring_allowances:{},recurring_benefits:{},pension_contribution:"0",scheduled_minutes_per_day:480})}),onSuccess:()=>{toast.success("Candidate hired; employee and onboarding records created");qc.invalidateQueries({queryKey:["hr-workforce",activeOrgId,activeBranchId,"candidates"]});qc.invalidateQueries({queryKey:["hr-workforce",activeOrgId,activeBranchId,"onboarding"]});setHireForm({employee_number:"",first_name:"",last_name:"",email:"",phone:"",department:"",job_title:"",employment_type:"permanent",hire_date:"",base_salary:"",currency:"KES",branch_id:""});},onError:e=>toast.error(describeApiError(e))});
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
    {profile.data?.employee?<div className="space-y-2 text-sm"><p className="font-semibold">{profile.data.employee.first_name} {profile.data.employee.last_name}</p><p>{profile.data.employee.employee_number} · {profile.data.employee.job_title}</p><p>{profile.data.employee.department} · {profile.data.employee.employment_status}</p><h3 className="border-t pt-3 font-semibold">Submit an HR request</h3><input className="w-full rounded-md border bg-background p-2" placeholder="Request title" value={requestTitle} onChange={e=>setRequestTitle(e.target.value)}/><textarea className="w-full rounded-md border bg-background p-2" rows={3} placeholder="Request details" value={requestDetails} onChange={e=>setRequestDetails(e.target.value)}/><Button disabled={!requestTitle.trim()||requestDetails.trim().length<3||request.isPending} onClick={()=>request.mutate()}>Submit request</Button><h3 className="border-t pt-3 font-semibold">Request leave</h3><select className="w-full rounded-md border bg-background p-2" value={leaveType} onChange={e=>setLeaveType(e.target.value)}><option value="annual">Annual</option><option value="sick">Sick</option><option value="maternity">Maternity</option><option value="paternity">Paternity</option><option value="compassionate">Compassionate</option><option value="unpaid">Unpaid</option></select><div className="grid grid-cols-2 gap-2"><input type="date" className="rounded-md border bg-background p-2" value={leaveStart} onChange={e=>setLeaveStart(e.target.value)}/><input type="date" className="rounded-md border bg-background p-2" value={leaveEnd} onChange={e=>setLeaveEnd(e.target.value)}/></div><input className="w-full rounded-md border bg-background p-2" placeholder="Leave days" value={leaveDays} onChange={e=>setLeaveDays(e.target.value)}/><textarea className="w-full rounded-md border bg-background p-2" placeholder="Reason" value={leaveReason} onChange={e=>setLeaveReason(e.target.value)}/><Button disabled={!leaveStart||!leaveEnd||!leaveReason.trim()||leave.isPending} onClick={()=>leave.mutate()}>Submit leave request</Button><p className="text-xs font-semibold">My leave requests</p>{leaveRows.data?.map((r:any)=><p key={r.id}>{r.leave_type} · {r.start_date} · {r.status}</p>)}<h3 className="border-t pt-3 font-semibold">Recent payslips</h3>{slips.data?.map((p:any)=><div key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-2"><p>{p.created_at.slice(0,10)} · {p.currency} {p.net_pay}</p><Button size="sm" variant="outline" disabled={downloadSlip.isPending} onClick={()=>downloadSlip.mutate(p.id)}>Download PDF</Button></div>)}</div>:<p className="text-sm text-muted-foreground">{profile.isLoading?"Loading employee profile…":"Link this account email to an active employee profile to enable self-service."}</p>}
   </Section>
  </div>
  <Section title={selected.label} intro="Live tenant-scoped records and controlled lifecycle transitions.">
   {kind==="statutory-filings"&&<div className="mb-4 flex flex-wrap items-end gap-3 rounded-lg border p-3"><label className="text-sm">Approved payroll run ID<input className="mt-1 block rounded-md border bg-background p-2" value={payrollRunId} onChange={e=>setPayrollRunId(e.target.value)}/></label><label className="text-sm">Authority<select className="mt-1 block rounded-md border bg-background p-2" value={authority} onChange={e=>setAuthority(e.target.value)}><option>KRA</option><option>NSSF</option><option>SHA</option></select></label><Button disabled={!payrollRunId||packageReturn.isPending} onClick={()=>packageReturn.mutate()}>Generate return from payroll</Button></div>}
   {kind==="candidates"&&<div className="grid gap-2 rounded-lg border bg-muted/20 p-3 sm:grid-cols-[1fr_220px]">
    <label className="text-sm">Search applicants<input className="mt-1 w-full rounded-md border bg-background p-2" value={candidateSearch} onChange={e=>setCandidateSearch(e.target.value)} placeholder="Search candidate name, email or position"/></label>
    <label className="text-sm">Lifecycle status<select className="mt-1 w-full rounded-md border bg-background p-2" value={candidateStatus} onChange={e=>setCandidateStatus(e.target.value)}><option value="">All statuses</option>{statuses.candidates.map(value=><option key={value} value={value}>{value.replaceAll("_"," ")}</option>)}</select></label>
   </div>}
   {records.isLoading?<p>Loading…</p>:records.isError?<p>{describeApiError(records.error)}</p>:records.data?.length?<div className="space-y-3">{records.data.map((r:any)=><article key={r.id} className="rounded-lg border p-4"><div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="font-semibold">{r.title}</h3><p className="text-xs text-muted-foreground">#{r.id} · {r.status} · Employee {r.employee_id||"unassigned"}</p></div><select className="rounded-md border bg-background p-2 text-sm" defaultValue="" onChange={e=>{if(e.target.value)transition.mutate({id:r.id,status:e.target.value});e.target.value="";}}><option value="">Change status…</option>{(HR_WORKFLOW_STATUSES[kind]||[]).map(s=><option key={s} value={s}>{s.replaceAll("_"," ")}</option>)}</select></div><div className="mt-3 grid gap-2 sm:grid-cols-2">{Object.entries(r.payload||{}).map(([k,v])=><p key={k} className="break-words text-sm"><span className="text-muted-foreground">{k}: </span>{String(v)}</p>)}</div>
    {kind==="onboarding"&&<div className="mt-4 space-y-3 rounded-lg border p-3">
     <h4 className="font-semibold">Onboarding checklist</h4>
     {(Array.isArray(r.payload?.checklist)?r.payload.checklist:[]).map((item:any)=><div key={item.id} className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-muted/30 p-3 text-sm">
      <div><p className={item.completed?"line-through text-muted-foreground":"font-medium"}>{item.title}</p><p className="text-xs text-muted-foreground">{item.due_date?"Due "+item.due_date:"No due date"}{item.assigned_user_id?" · Assigned to "+(assignees.data?.find(person=>person.user_id===item.assigned_user_id)?.name||"Member #"+item.assigned_user_id):" · Unassigned"}</p>{item.notes&&<p className="mt-1">{item.notes}</p>}</div>
      <Button size="sm" variant={item.completed?"outline":"default"} disabled={updateChecklistItem.isPending||r.status==="completed"||r.status==="cancelled"} onClick={()=>updateChecklistItem.mutate({recordId:r.id,itemId:item.id,completed:!item.completed})}>{item.completed?"Reopen task":"Mark complete"}</Button>
     </div>)}
     {r.status!=="completed"&&r.status!=="cancelled"&&<div className="grid gap-2 sm:grid-cols-2">
      <label className="text-xs sm:col-span-2">Checklist task<input className="mt-1 w-full rounded-md border bg-background p-2 text-sm" value={checklistDraft.title} onChange={e=>setChecklistDraft(v=>({...v,title:e.target.value}))} placeholder="Verify identity and employment documents"/></label>
      <label className="text-xs">Assign to<select disabled={assignees.isLoading||assignees.isError} className="mt-1 w-full rounded-md border bg-background p-2 text-sm" value={checklistDraft.assigned_user_id} onChange={e=>setChecklistDraft(v=>({...v,assigned_user_id:e.target.value}))}><option value="">Unassigned</option>{assignees.data?.map(person=><option key={person.user_id} value={person.user_id}>{person.name} · {person.role.replaceAll("_"," ")}</option>)}</select></label>
      {assignees.isLoading&&<p className="text-xs text-muted-foreground">Loading active members…</p>}
      {assignees.isError&&<p role="alert" className="text-xs text-destructive">{describeApiError(assignees.error)}</p>}
      <label className="text-xs">Due date<input type="date" className="mt-1 w-full rounded-md border bg-background p-2 text-sm" value={checklistDraft.due_date} onChange={e=>setChecklistDraft(v=>({...v,due_date:e.target.value}))}/></label>
      <Button className="sm:col-span-2" disabled={checklistDraft.title.trim().length<3||addChecklistItem.isPending} onClick={()=>addChecklistItem.mutate(r.id)}>Add onboarding task</Button>
     </div>}
    </div>}
    {kind==="contracts"&&r.status==="pending_signature"&&!r.payload?.signed_contract_url&&<div className="mt-4 grid gap-2 rounded-lg border p-3 sm:grid-cols-2">
     <h4 className="font-semibold sm:col-span-2">Record externally signed contract evidence</h4>
     <label className="text-xs sm:col-span-2">Secure signed contract URL<input type="url" className="mt-1 w-full rounded-md border bg-background p-2 text-sm" placeholder="https://..." value={contractSignature.signed_contract_url} onChange={e=>setContractSignature(v=>({...v,signed_contract_url:e.target.value}))}/></label>
     <label className="text-xs">Signature date and time<input type="datetime-local" className="mt-1 w-full rounded-md border bg-background p-2 text-sm" value={contractSignature.signed_at} onChange={e=>setContractSignature(v=>({...v,signed_at:e.target.value}))}/></label>
     <label className="text-xs">Signer full name<input className="mt-1 w-full rounded-md border bg-background p-2 text-sm" value={contractSignature.signed_by} onChange={e=>setContractSignature(v=>({...v,signed_by:e.target.value}))}/></label>
     <Button className="sm:col-span-2" disabled={recordContractSignature.isPending||!contractSignature.signed_contract_url.trim()||!contractSignature.signed_at||contractSignature.signed_by.trim().length<2} onClick={()=>recordContractSignature.mutate(r.id)}>Record signature evidence</Button>
     <p className="text-xs text-muted-foreground sm:col-span-2">This records externally signed evidence and the authenticated OneCore user who captured it. Contract activation remains a separate approval decision.</p>
    </div>}
    {kind==="candidates"&&Array.isArray(r.payload?.interviews)&&r.payload.interviews.length>0&&<div className="mt-4 space-y-3 rounded-lg border p-3">
     <h4 className="font-semibold">Interview history</h4>
     {r.payload.interviews.map((interview:any)=><div key={interview.id} className="rounded-md bg-muted/30 p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2"><strong>{interview.interview_type?.replaceAll("_"," ")} · {interview.status}</strong><span>{new Date(interview.scheduled_at).toLocaleString()}</span></div>
      {interview.location&&<p className="mt-1">Location: {interview.location}</p>}
      {interview.meeting_url&&<p className="mt-1"><a className="text-primary underline" href={interview.meeting_url} target="_blank" rel="noreferrer">Open meeting link</a></p>}
      <p className="mt-1">Interview panel: {(interview.interviewer_user_ids||[]).map((id:number)=>{const person=interviewers.data?.find(item=>item.user_id===id);return person?person.name+" ("+person.role.replaceAll("_"," ")+")":"Member #"+id;}).join(", ")}</p>
      {interview.outcome&&<p className="mt-1">Outcome: {interview.outcome} · {interview.feedback}</p>}
      {interview.status==="scheduled"&&<div className="mt-3 grid gap-2 sm:grid-cols-[180px_1fr_auto]">
       <select className="rounded-md border bg-background p-2" value={(interviewOutcome[interview.id]||{outcome:"passed"}).outcome} onChange={e=>setInterviewOutcome(v=>({...v,[interview.id]:{...(v[interview.id]||{feedback:""}),outcome:e.target.value}}))}><option value="passed">Passed</option><option value="failed">Failed</option><option value="follow_up">Follow-up</option></select>
       <input className="rounded-md border bg-background p-2" placeholder="Interview feedback (required)" value={(interviewOutcome[interview.id]||{feedback:""}).feedback} onChange={e=>setInterviewOutcome(v=>({...v,[interview.id]:{...(v[interview.id]||{outcome:"passed"}),feedback:e.target.value}}))}/>
       <Button disabled={(interviewOutcome[interview.id]?.feedback||"").trim().length<3||recordInterviewOutcome.isPending} onClick={()=>recordInterviewOutcome.mutate({id:r.id,interviewId:interview.id})}>Save outcome</Button>
      </div>}
     </div>)}
    </div>}
    {kind==="candidates"&&(r.status==="shortlisted"||r.status==="interview")&&<div className="mt-4 rounded-lg border p-3">
     <h4 className="mb-2 font-semibold">Schedule interview</h4>
     <div className="grid gap-2 sm:grid-cols-2">
      <label className="text-xs">Date and time<input type="datetime-local" className="mt-1 w-full rounded-md border bg-background p-2 text-sm" value={interviewForm.scheduled_at} onChange={e=>setInterviewForm(v=>({...v,scheduled_at:e.target.value}))}/></label>
      <label className="text-xs">Interview panel
       <select multiple className="mt-1 min-h-24 w-full rounded-md border bg-background p-2 text-sm" value={interviewForm.interviewer_user_ids.map(String)} onChange={e=>setInterviewForm(v=>({...v,interviewer_user_ids:Array.from(e.target.selectedOptions).map(option=>Number(option.value))}))} disabled={interviewers.isPending||interviewers.isError}>
        {interviewers.data?.map(person=><option key={person.user_id} value={person.user_id}>{person.name} · {person.role.replaceAll("_"," ")}</option>)}
       </select>
       {interviewers.isError?<span className="mt-1 block text-destructive">{describeApiError(interviewers.error)}</span>:<span className="mt-1 block text-muted-foreground">Select active HR/management members in this organization. Branch access is validated when saving.</span>}
      </label>
      <label className="text-xs">Interview type<select className="mt-1 w-full rounded-md border bg-background p-2 text-sm" value={interviewForm.interview_type} onChange={e=>setInterviewForm(v=>({...v,interview_type:e.target.value}))}><option value="phone">Phone</option><option value="video">Video</option><option value="onsite">On-site</option><option value="technical">Technical</option><option value="panel">Panel</option></select></label>
      <label className="text-xs">Location<input className="mt-1 w-full rounded-md border bg-background p-2 text-sm" value={interviewForm.location} onChange={e=>setInterviewForm(v=>({...v,location:e.target.value}))}/></label>
      <label className="text-xs sm:col-span-2">Meeting URL (HTTPS)<input type="url" className="mt-1 w-full rounded-md border bg-background p-2 text-sm" placeholder="https://" value={interviewForm.meeting_url} onChange={e=>setInterviewForm(v=>({...v,meeting_url:e.target.value}))}/></label>
      <label className="text-xs sm:col-span-2">Interview notes<textarea rows={2} className="mt-1 w-full rounded-md border bg-background p-2 text-sm" value={interviewForm.notes} onChange={e=>setInterviewForm(v=>({...v,notes:e.target.value}))}/></label>
     </div>
     <Button className="mt-3" disabled={!interviewForm.scheduled_at||!interviewForm.interviewer_user_ids.length||scheduleInterview.isPending} onClick={()=>scheduleInterview.mutate({id:r.id})}>Schedule interview</Button>
    </div>}
    {kind==="candidates"&&r.status==="offered"&&<div className="mt-4 rounded-lg border p-3"><h4 className="mb-2 font-semibold">Hire applicant and create employee profile</h4><div className="grid gap-2 sm:grid-cols-2">{(["employee_number","first_name","last_name","email","phone","department","job_title","hire_date","base_salary","branch_id"] as const).map(k=><label key={k} className="text-xs capitalize">{k.replaceAll("_"," ")}<input type={k==="hire_date"?"date":"text"} className="mt-1 w-full rounded-md border bg-background p-2 text-sm" value={hireForm[k]} onChange={e=>setHireForm(v=>({...v,[k]:e.target.value}))}/></label>)}</div><Button className="mt-3" disabled={!hireForm.employee_number||!hireForm.first_name||!hireForm.last_name||!hireForm.email||!hireForm.hire_date||!hireForm.base_salary||hire.isPending} onClick={()=>hire.mutate(r.id)}>Hire and start onboarding</Button></div>}
   </article>)}</div>:<p className="text-sm text-muted-foreground">No records yet.</p>}
  </Section>
 </main></SiteLayout>;
}
