import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { toast } from "sonner";
import { SiteLayout } from "@/components/site/SiteLayout";
import { Button } from "@/components/ui/button";
import { api, describeApiError } from "@/lib/api";

export const Route = createFileRoute("/support/track")({ component: TrackSupportTicket });

type Ticket = { ticket_number:string; subject:string; status:string; messages?:Array<{id:number;author_name:string;body:string;is_staff:boolean;created_at:string}> };

function TrackSupportTicket() {
  const [reference,setReference]=useState("");
  const [accessKey,setAccessKey]=useState("");
  const [ticket,setTicket]=useState<Ticket|null>(null);
  const [reply,setReply]=useState("");
  const [busy,setBusy]=useState(false);
  async function load(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();setBusy(true);
    try { const data=await api.readPublicSupportTicket(reference.trim().toUpperCase(),accessKey.trim()) as Ticket;setTicket(data); }
    catch(error){setTicket(null);toast.error(describeApiError(error));}
    finally{setBusy(false);}
  }
  async function sendReply(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();if(!ticket||!reply.trim())return;setBusy(true);
    try { const data=await api.replyPublicSupportTicket(ticket.ticket_number,accessKey.trim(),reply.trim()) as Ticket;setTicket(data);setReply("");toast.success("Reply added to your support ticket."); }
    catch(error){toast.error(describeApiError(error));}
    finally{setBusy(false);}
  }
  return <SiteLayout><main className="container-page max-w-3xl py-14">
    <section className="rounded-xl border bg-card p-6">
      <h1 className="text-2xl font-semibold">Track a support ticket</h1>
      <p className="mt-2 text-sm text-muted-foreground">Enter the reference and private access key returned after email verification. The key grants access to this ticket only.</p>
      <form onSubmit={load} className="mt-5 grid gap-3 sm:grid-cols-2">
        <label className="text-sm">Ticket reference<input required value={reference} onChange={e=>setReference(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3 font-mono"/></label>
        <label className="text-sm">Private access key<input required value={accessKey} onChange={e=>setAccessKey(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3 font-mono"/></label>
        <Button type="submit" disabled={busy||!reference.trim()||!accessKey.trim()} className="sm:col-span-2">{busy?"Checking…":"View ticket"}</Button>
      </form>
      {ticket&&<div className="mt-8 space-y-4">
        <div className="rounded-lg bg-muted/40 p-4"><h2 className="font-semibold">{ticket.subject}</h2><p className="mt-1 text-xs text-muted-foreground">{ticket.ticket_number} · {ticket.status.replaceAll("_"," ")}</p></div>
        <div className="space-y-3">{(ticket.messages??[]).map(message=><article key={message.id} className="rounded-lg border p-3"><p className="text-xs font-medium text-muted-foreground">{message.author_name}{message.is_staff?" · OneCore Support":" · You"}</p><p className="mt-2 whitespace-pre-wrap text-sm">{message.body}</p></article>)}</div>
        {!["resolved","closed","rejected"].includes(ticket.status)&&<form onSubmit={sendReply} className="space-y-2"><label className="block text-sm font-medium">Your reply<textarea required minLength={2} maxLength={10000} rows={4} value={reply} onChange={e=>setReply(e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3"/></label><Button type="submit" disabled={busy||!reply.trim()}>Send reply</Button></form>}
      </div>}
    </section>
  </main></SiteLayout>;
}
