import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

type Row = Record<string, any>;
type Source = "organization" | "authenticated" | "public";
const sources: {id:Source;label:string}[] = [
  {id:"organization",label:"Organization users"},
  {id:"authenticated",label:"Signed-in users"},
  {id:"public",label:"Public visitors"},
];
const statuses = ["open","in_progress","waiting_on_customer","resolved","closed"];

export function SupportInbox() {
  const qc = useQueryClient();
  const [source,setSource] = useState<Source>("organization");
  const [selected,setSelected] = useState("");
  const [reply,setReply] = useState("");
  const [internalNote,setInternalNote] = useState("");
  const queue = useQuery({
    queryKey:["superadmin-support-tickets",source],
    queryFn:()=>apiRequest<Row[]>(`/support/admin/tickets?source=${source}&limit=250`),
    retry:false,
  });
  const ticket = useQuery({
    queryKey:["superadmin-support-ticket",selected],
    queryFn:()=>apiRequest<Row>(`/support/admin/tickets/${encodeURIComponent(selected)}`),
    enabled:!!selected,
    retry:false,
  });
  async function refresh(){
    await qc.invalidateQueries({queryKey:["superadmin-support-tickets"]});
    if(selected) await qc.invalidateQueries({queryKey:["superadmin-support-ticket",selected]});
  }
  async function sendReply(e:React.FormEvent){
    e.preventDefault();
    if(reply.trim().length<2)return;
    try{
      await apiRequest(`/support/admin/tickets/${encodeURIComponent(selected)}/messages`,{method:"POST",body:{body:reply.trim()}});
      setReply("");
      toast.success("Support reply sent");
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }
  async function addInternalNote(e:React.FormEvent){
    e.preventDefault();
    if(internalNote.trim().length<2)return;
    try{
      await apiRequest(`/support/admin/tickets/${encodeURIComponent(selected)}/notes`,{method:"POST",body:{body:internalNote.trim()}});
      setInternalNote("");
      toast.success("Internal note added");
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }
  async function changeStatus(status:string){
    if(!selected)return;
    try{
      await apiRequest(`/support/admin/tickets/${encodeURIComponent(selected)}`,{method:"PATCH",body:{status}});
      toast.success("Ticket status updated");
      await refresh();
    }catch(error){toast.error(describeApiError(error));}
  }
  return <div className="grid gap-5 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
    <section className="rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-semibold">Support inbox</h2>
        <Button size="sm" variant="outline" onClick={refresh} disabled={queue.isFetching}>Refresh</Button>
      </div>
      <div className="mt-4 flex flex-wrap gap-2" role="tablist" aria-label="Support ticket source">
        {sources.map(item=><button key={item.id} role="tab" aria-selected={source===item.id} onClick={()=>{setSource(item.id);setSelected("");}} className={"rounded-md border px-3 py-2 text-xs "+(source===item.id?"border-primary bg-primary text-primary-foreground":"bg-background")}>{item.label}</button>)}
      </div>
      {queue.isPending?<p className="py-6 text-sm text-muted-foreground">Loading tickets…</p>:queue.isError?<p role="alert" className="py-6 text-sm text-destructive">{describeApiError(queue.error)}</p>:!queue.data?.length?<p className="py-6 text-sm text-muted-foreground">No tickets in this queue.</p>:
        <div className="mt-3 max-h-[680px] space-y-2 overflow-y-auto">
          {queue.data.map(row=><button key={row.ticket_number} onClick={()=>setSelected(String(row.ticket_number))} className={"w-full rounded-lg border p-3 text-left "+(selected===row.ticket_number?"border-primary bg-primary/5":"hover:bg-muted/50")}>
            <div className="flex items-start justify-between gap-2"><span className="font-mono text-xs">{row.ticket_number}</span><span className="text-[11px] capitalize text-muted-foreground">{String(row.status).replaceAll("_"," ")}</span></div>
            <p className="mt-1 text-sm font-semibold">{row.subject}</p>
            <p className="mt-1 text-xs text-muted-foreground">{row.contact_name} · {row.contact_email}</p>
            {row.organization_id&&<p className="mt-1 text-xs text-muted-foreground">Organization ID: {row.organization_id}</p>}
          </button>)}
        </div>}
    </section>
    <section className="rounded-xl border bg-card p-4">
      {!selected?<p className="py-10 text-center text-sm text-muted-foreground">Select a ticket to review its conversation and respond.</p>:
      ticket.isPending?<p className="py-10 text-sm text-muted-foreground">Loading ticket conversation…</p>:
      ticket.isError?<p role="alert" className="py-10 text-sm text-destructive">{describeApiError(ticket.error)}</p>:
      <div className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="font-mono text-xs text-muted-foreground">{ticket.data.ticket_number}</p><h2 className="mt-1 text-lg font-semibold">{ticket.data.subject}</h2><p className="mt-1 text-xs text-muted-foreground">{ticket.data.contact_name} · {ticket.data.contact_email}</p></div><span className="rounded-full border px-2 py-1 text-xs capitalize">{ticket.data.source}</span></div>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm">Status<select value={ticket.data.status} onChange={e=>changeStatus(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3">{statuses.map(value=><option key={value} value={value}>{value.replaceAll("_"," ")}</option>)}</select></label>
          <div className="text-sm"><span className="block">Category / priority</span><p className="mt-1 rounded-md border px-3 py-2">{ticket.data.category} · {ticket.data.priority}</p></div>
        </div>
        <div className="max-h-[430px] space-y-3 overflow-y-auto rounded-lg border p-3">
          {(ticket.data.messages??[]).map((message:Row)=><article key={message.id} className="rounded-md bg-muted/50 p-3"><div className="flex justify-between gap-2 text-xs text-muted-foreground"><span>{message.author_name}{message.is_internal?" · INTERNAL NOTE":message.is_staff?" · OneCore Support":""}</span><time>{new Date(message.created_at).toLocaleString()}</time></div><p className="mt-2 whitespace-pre-wrap text-sm">{message.body}</p></article>)}
        </div>
        <form onSubmit={sendReply} className="space-y-2"><label className="block text-sm font-medium" htmlFor="support-admin-reply">Reply to requester</label><textarea id="support-admin-reply" required minLength={2} rows={4} value={reply} onChange={e=>setReply(e.target.value)} className="w-full rounded-md border bg-background p-3 text-sm"/><Button type="submit" disabled={!reply.trim()||ticket.isFetching}>Send reply</Button></form>
        <form onSubmit={addInternalNote} className="space-y-2 rounded-lg border border-dashed p-3"><label className="block text-sm font-medium" htmlFor="support-admin-note">Internal note (visible only to authorised support staff)</label><textarea id="support-admin-note" minLength={2} rows={3} value={internalNote} onChange={e=>setInternalNote(e.target.value)} className="w-full rounded-md border bg-background p-3 text-sm"/><Button type="submit" variant="outline" disabled={!internalNote.trim()||ticket.isFetching}>Add internal note</Button></form>
      </div>}
    </section>
  </div>;
}
