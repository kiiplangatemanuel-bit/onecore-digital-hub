import { useCallback, useEffect, useState } from "react";
import { CalendarClock, Plus, RefreshCw, Save, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError } from "@/lib/api";

type Vacancy = { id:number; status:string; payload:Record<string,unknown>; created_at:string };
type StaffUser = {id:number;name:string;email:string;platform_role:string};
type Application = {
  id:number; status:string; payload:Record<string,unknown>; created_at:string;
  applicant:{user_id:number;name:string;email:string};
  vacancy:{id:number;title:string};
};
const nextApplicationStages: Record<string,string[]> = {
  submitted:["screening","rejected","withdrawn"],
  screening:["interview","rejected","withdrawn"],
  interview:["offer","rejected","withdrawn"],
  offer:["withdrawn"],
  rejected:[],withdrawn:[],
};
const humanLabel = (value: unknown) => String(value ?? "—").replace(/[._-]+/g," ").replace(/\s+/g," ").trim().replace(/\b\w/g, x => x.toUpperCase()) || "—";

export function RecruitmentPanel({canManage}:{canManage:boolean}) {
  const [vacancies,setVacancies]=useState<Vacancy[]>([]);
  const [applications,setApplications]=useState<Application[]>([]);
  const [interviewers,setInterviewers]=useState<StaffUser[]>([]);
  const [selected,setSelected]=useState<Application|null>(null);
  const [title,setTitle]=useState("");
  const [description,setDescription]=useState("");
  const [location,setLocation]=useState("");
  const [closingDate,setClosingDate]=useState("");
  const [editingVacancyId,setEditingVacancyId]=useState<number|null>(null);
  const [interviewAt,setInterviewAt]=useState("");
  const [interviewerId,setInterviewerId]=useState("");
  const [interviewNotes,setInterviewNotes]=useState("");
  const [interviewOutcome,setInterviewOutcome]=useState("pending");
  const [loading,setLoading]=useState(false);
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const load=useCallback(async()=>{
    setLoading(true);setError("");
    try{
      const [v,a,people]=await Promise.all([
        apiRequest<Vacancy[]>("/portals/admin/careers/vacancies"),
        apiRequest<Application[]>("/portals/admin/careers/applications"),
        apiRequest<StaffUser[]>("/portals/admin/careers/interviewers"),
      ]);
      setVacancies(v);setApplications(a);setInterviewers(people);
    }catch(e){setError(describeApiError(e));}
    finally{setLoading(false);}
  },[]);
  useEffect(()=>{void load();},[load]);
  function chooseApplication(item:Application){
    setSelected(item);
    setInterviewAt(String(item.payload.interview_at??""));
    setInterviewerId(String(item.payload.interviewer_user_id??""));
    setInterviewNotes(String(item.payload.interview_notes??""));
    setInterviewOutcome(String(item.payload.interview_outcome??"pending"));
    setNotice("");
  }
  async function publishVacancy(){
    setSaving(true);setError("");setNotice("");
    try{
      await apiRequest("/portals/admin/careers/vacancies",{method:"POST",body:{payload:{
        title:title.trim(),description:description.trim(),location:location.trim(),
        ...(closingDate?{closing_date:closingDate}:{})
      }}});
      setTitle("");setDescription("");setLocation("");setClosingDate("");
      setNotice("Vacancy saved as a private draft. Review it and publish when ready.");
      await load();
    }catch(e){setError(describeApiError(e));}
    finally{setSaving(false);}
  }
  function editVacancy(item:Vacancy){
    setEditingVacancyId(item.id);
    setTitle(String(item.payload.title??""));
    setDescription(String(item.payload.description??""));
    setLocation(String(item.payload.location??""));
    setClosingDate(String(item.payload.closing_date??""));
    setNotice("");
  }
  async function saveVacancyDraft(){
    if(!editingVacancyId)return;
    setSaving(true);setError("");setNotice("");
    try{
      await apiRequest(`/portals/admin/careers/vacancies/${editingVacancyId}`,{method:"PATCH",body:{payload:{
        title:title.trim(),description:description.trim(),location:location.trim(),
        ...(closingDate?{closing_date:closingDate}:{})
      }}});
      setEditingVacancyId(null);setTitle("");setDescription("");setLocation("");setClosingDate("");
      setNotice("Vacancy draft updated.");await load();
    }catch(e){setError(describeApiError(e));}
    finally{setSaving(false);}
  }
  async function changeVacancyStatus(item:Vacancy,status:string){
    setSaving(true);setError("");setNotice("");
    try{
      await apiRequest(`/portals/admin/careers/vacancies/${item.id}`,{method:"PATCH",body:{status}});
      setNotice(`Vacancy ${humanLabel(status)} successfully.`);await load();
    }catch(e){setError(describeApiError(e));}
    finally{setSaving(false);}
  }
  async function updateStatus(status:string){
    if(!selected)return;
    setSaving(true);setError("");setNotice("");
    try{
      const updated=await apiRequest<Application>(`/portals/careers/records/${selected.id}`,{method:"PATCH",body:{status}});
      setSelected({...selected,...updated});
      setNotice("Application status updated and audited.");
      await load();
    }catch(e){setError(describeApiError(e));}
    finally{setSaving(false);}
  }
  async function saveInterview(){
    if(!selected)return;
    setSaving(true);setError("");setNotice("");
    try{
      const updated=await apiRequest<Application>(`/portals/careers/records/${selected.id}`,{method:"PATCH",body:{payload:{
        interview_at:interviewAt,
        interviewer_user_id:interviewerId?Number(interviewerId):null,
        interview_notes:interviewNotes,
        interview_outcome:interviewOutcome
      }}});
      setSelected({...selected,...updated});
      setNotice("Interview details saved to the private application record.");
      await load();
    }catch(e){setError(describeApiError(e));}
    finally{setSaving(false);}
  }
  return <div className="space-y-5">
    <header className="rounded-xl border bg-card p-5">
      <p className="text-xs font-semibold uppercase tracking-wider text-primary">OneCore people operations</p>
      <h3 className="mt-1 text-xl font-semibold">Recruitment &amp; vacancies</h3>
      <p className="mt-1 text-sm text-muted-foreground">Publish vacancies and review private candidate applications. Applicant information is visible only to authorized recruitment staff and platform administrators.</p>
    </header>
    {error&&<div role="alert" className="rounded-lg border border-destructive/40 p-3 text-sm text-destructive">{error}</div>}
    {notice&&<div role="status" className="rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}
    {canManage&&<section className="space-y-3 rounded-xl border bg-card p-4">
      <div className="flex items-center gap-2"><Plus className="size-4 text-primary"/><h4 className="font-semibold">{editingVacancyId?`Edit vacancy draft #${editingVacancyId}`:"Create a vacancy draft"}</h4></div>
      <label className="block space-y-1 text-sm"><span className="font-medium">Job title</span><input value={title} onChange={e=>setTitle(e.target.value)} className="min-h-11 w-full rounded-lg border bg-background px-3"/></label>
      <label className="block space-y-1 text-sm"><span className="font-medium">Description and requirements</span><textarea value={description} onChange={e=>setDescription(e.target.value)} rows={4} className="w-full rounded-lg border bg-background px-3 py-2"/></label>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block space-y-1 text-sm"><span className="font-medium">Location / work arrangement</span><input value={location} onChange={e=>setLocation(e.target.value)} className="min-h-11 w-full rounded-lg border bg-background px-3"/></label>
        <label className="block space-y-1 text-sm"><span className="font-medium">Closing date</span><input type="date" value={closingDate} onChange={e=>setClosingDate(e.target.value)} className="min-h-11 w-full rounded-lg border bg-background px-3"/></label>
      </div>
      <div className="flex flex-wrap gap-2"><Button type="button" disabled={saving||!title.trim()||!description.trim()||!location.trim()} onClick={()=>void(editingVacancyId?saveVacancyDraft():publishVacancy())}><Save className="mr-2 size-4"/>{saving?"Saving…":editingVacancyId?"Save draft":"Create draft"}</Button>{editingVacancyId&&<Button type="button" variant="outline" disabled={saving} onClick={()=>{setEditingVacancyId(null);setTitle("");setDescription("");setLocation("");setClosingDate("");}}>Cancel edit</Button>}</div>
    </section>}
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="space-y-2 rounded-xl border bg-card p-4">
        <div className="flex items-center justify-between"><h4 className="font-semibold">Vacancy management ({vacancies.length})</h4><Button variant="outline" size="sm" onClick={()=>void load()} disabled={loading}><RefreshCw className="mr-2 size-3.5"/>Refresh</Button></div>
        {vacancies.length===0?<p className="text-sm text-muted-foreground">No published vacancies.</p>:vacancies.map(v=><article key={v.id} className="rounded-lg border p-3"><div className="flex items-start justify-between gap-2"><p className="font-medium">{String(v.payload.title??"Untitled vacancy")}</p><span className="rounded-full bg-muted px-2 py-1 text-xs capitalize">{humanLabel(v.status)}</span></div><p className="mt-1 text-xs text-muted-foreground">{String(v.payload.location??"")} · {String(v.payload.closing_date??"No closing date")}</p><p className="mt-2 line-clamp-3 text-sm text-muted-foreground">{String(v.payload.description??"")}</p><div className="mt-3 flex flex-wrap gap-2">{v.status==="draft"&&<><Button type="button" size="sm" variant="outline" disabled={saving} onClick={()=>editVacancy(v)}>Edit draft</Button><Button type="button" size="sm" disabled={saving} onClick={()=>void changeVacancyStatus(v,"published")}>Publish</Button></>}{v.status==="published"&&<Button type="button" size="sm" variant="outline" disabled={saving} onClick={()=>void changeVacancyStatus(v,"closed")}>Close applications</Button>}{v.status==="closed"&&<><Button type="button" size="sm" variant="outline" disabled={saving} onClick={()=>void changeVacancyStatus(v,"published")}>Reopen</Button><Button type="button" size="sm" variant="outline" disabled={saving} onClick={()=>void changeVacancyStatus(v,"archived")}>Archive</Button></>}</div></article>)}
      </section>
      <section className="space-y-2 rounded-xl border bg-card p-4">
        <div className="flex items-center gap-2"><Users className="size-4 text-primary"/><h4 className="font-semibold">Candidate applications ({applications.length})</h4></div>
        {applications.length===0?<p className="text-sm text-muted-foreground">No applications received.</p>:applications.map(a=><button key={a.id} type="button" onClick={()=>chooseApplication(a)} className={`block min-h-14 w-full rounded-lg border p-3 text-left ${selected?.id===a.id?"border-primary bg-primary/5":"hover:bg-muted/40"}`}><span className="block text-sm font-semibold">{a.applicant.name||a.applicant.email}</span><span className="mt-1 block text-xs text-muted-foreground">{a.vacancy.title} · {humanLabel(a.status)}</span></button>)}
      </section>
    </div>
    {selected&&<section className="space-y-4 rounded-xl border bg-card p-4">
      <div><h4 className="font-semibold">{selected.applicant.name}</h4><p className="text-sm text-muted-foreground">{selected.applicant.email} · {selected.vacancy.title}</p></div>
      <div className="rounded-lg bg-muted/40 p-3"><p className="text-xs font-semibold uppercase text-muted-foreground">Cover letter</p><p className="mt-2 whitespace-pre-wrap text-sm">{String(selected.payload.cover_letter??"No cover letter supplied.")}</p></div>
      {canManage&&<>
        <label className="block space-y-1 text-sm"><span className="font-medium">Application stage</span><select value={selected.status} disabled={saving} onChange={e=>void updateStatus(e.target.value)} className="min-h-11 w-full rounded-lg border bg-background px-3">{[selected.status,...(nextApplicationStages[selected.status]??[])].map(s=><option key={s} value={s}>{humanLabel(s)}</option>)}</select></label>
        <div className="space-y-3 border-t pt-3">
          <div className="flex items-center gap-2"><CalendarClock className="size-4 text-primary"/><h5 className="font-semibold">Interview scheduling</h5></div>
          <label className="block space-y-1 text-sm"><span className="font-medium">Interview date and time</span><input type="datetime-local" value={interviewAt} onChange={e=>setInterviewAt(e.target.value)} className="min-h-11 w-full rounded-lg border bg-background px-3"/></label>
          <label className="block space-y-1 text-sm"><span className="font-medium">Interviewer</span><select value={interviewerId} onChange={e=>setInterviewerId(e.target.value)} className="min-h-11 w-full rounded-lg border bg-background px-3"><option value="">Select OneCore staff interviewer</option>{interviewers.map(person=><option key={person.id} value={person.id}>{person.name||person.email} · {humanLabel(person.platform_role)}</option>)}</select></label>
          <label className="block space-y-1 text-sm"><span className="font-medium">Interview outcome</span><select value={interviewOutcome} onChange={e=>setInterviewOutcome(e.target.value)} className="min-h-11 w-full rounded-lg border bg-background px-3">{["pending","passed","failed","rescheduled","no_show"].map(value=><option key={value} value={value}>{humanLabel(value)}</option>)}</select></label><label className="block space-y-1 text-sm"><span className="font-medium">Interview notes</span><textarea rows={3} maxLength={12000} value={interviewNotes} onChange={e=>setInterviewNotes(e.target.value)} className="w-full rounded-lg border bg-background px-3 py-2"/></label>
          <Button type="button" disabled={saving||!interviewAt||!interviewerId} onClick={()=>void saveInterview()}><Save className="mr-2 size-4"/>Save interview details</Button>
        </div>
      </>}
      <p className="text-xs text-muted-foreground">Interview details are internal records. Confirm the interviewer is a current OneCore staff member before saving.</p>
    </section>}
    <p className="text-xs text-muted-foreground">Recruitment records are private and all application status and interview updates are written to the audit trail.</p>
  </div>;
}
