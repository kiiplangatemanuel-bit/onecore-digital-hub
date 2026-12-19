import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { apiRequest } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { MessageCircle, Send, Users, Bell, Plus, Search, AtSign, RefreshCw } from "lucide-react";

type Staff = { id: number; full_name: string; email: string; platform_role: string };
type Member = { id: number; full_name: string; platform_role: string };
type LastMessage = { body: string; sender_user_id: number; created_at: string } | null;
type Conversation = { id: number; title: string; is_group: boolean; members: Member[]; last_message: LastMessage; unread_count: number; updated_at: string };
type Message = { id: number; sender_user_id: number; body: string; mention_user_ids: number[]; created_at: string };
type Notice = { unread_count: number; mentions: Array<{ message_id: number; conversation_id: number; body: string; sender_user_id: number; created_at: string }> };

function initials(name: string) { return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join("").toUpperCase(); }
function stamp(value: string) { return new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", month: "short", day: "numeric" }).format(new Date(value)); }

export function StaffMessagesWorkspace() {
  const qc = useQueryClient();
  const profile = useQuery({ queryKey: ["staff-message-profile"], queryFn: api.me, retry: false });
  const role = profile.data?.platform_role ?? "";
  const allowedRole = !!role && role !== "root_superadmin" && role !== "customer";
  const staff = useQuery({ queryKey: ["staff-message-directory"], queryFn: () => apiRequest<Staff[]>("/platform/messages/staff"), enabled: allowedRole, retry: false });
  const conversations = useQuery({ queryKey: ["staff-message-conversations"], queryFn: () => apiRequest<Conversation[]>("/platform/messages/conversations"), enabled: allowedRole, refetchInterval: 5000, retry: false });
  const notifications = useQuery({ queryKey: ["staff-message-notifications"], queryFn: () => apiRequest<Notice>("/platform/messages/notifications"), enabled: allowedRole, refetchInterval: 5000, retry: false });
  const [activeId, setActiveId] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [composer, setComposer] = useState("");
  const [mentionIds, setMentionIds] = useState<number[]>([]);
  const [showNew, setShowNew] = useState(false);
  const [selectedRecipients, setSelectedRecipients] = useState<number[]>([]);
  const [groupTitle, setGroupTitle] = useState("");
  const active = conversations.data?.find((item) => item.id === activeId) ?? null;
  const messages = useQuery({ queryKey: ["staff-message-history", activeId], queryFn: () => apiRequest<Message[]>(`/platform/messages/conversations/${activeId}/messages`), enabled: !!activeId, refetchInterval: 3000, retry: false });
  const filtered = useMemo(() => (conversations.data ?? []).filter((item) => {
    const text = [item.title, item.members.map((member) => member.full_name).join(" "), item.last_message?.body ?? ""].join(" ").toLowerCase();
    return text.includes(search.toLowerCase());
  }), [conversations.data, search]);
  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["staff-message-conversations"] }),
      qc.invalidateQueries({ queryKey: ["staff-message-history", activeId] }),
      qc.invalidateQueries({ queryKey: ["staff-message-notifications"] }),
    ]);
  };
  const createConversation = useMutation({
    mutationFn: () => apiRequest<Conversation>("/platform/messages/conversations", { method: "POST", body: { recipient_user_ids: selectedRecipients, title: groupTitle.trim() } }),
    onSuccess: async (row) => { setShowNew(false); setSelectedRecipients([]); setGroupTitle(""); setActiveId(row.id); await refresh(); toast.success("Conversation created"); },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Could not create conversation"),
  });
  const sendMessage = useMutation({
    mutationFn: () => apiRequest<Message>(`/platform/messages/conversations/${activeId}/messages`, { method: "POST", body: { body: composer, mention_user_ids: mentionIds } }),
    onSuccess: async () => { setComposer(""); setMentionIds([]); await refresh(); },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Message could not be sent"),
  });
  const markRead = useMutation({
    mutationFn: (id: number) => apiRequest(`/platform/messages/conversations/${id}/read`, { method: "POST" }),
    onSuccess: refresh,
  });
  const toggleRecipient = (id: number) => setSelectedRecipients((current) => current.includes(id) ? current.filter((value) => value !== id) : [...current, id]);
  const toggleMention = (id: number) => setMentionIds((current) => current.includes(id) ? current.filter((value) => value !== id) : [...current, id]);

  if (profile.isPending) return <main className="grid min-h-[60vh] place-items-center text-sm text-muted-foreground">Checking OneCore staff access…</main>;
  if (profile.isError || !allowedRole) return <main className="mx-auto max-w-xl p-8"><h1 className="text-xl font-semibold">Staff access required</h1><p className="mt-2 text-sm text-muted-foreground">Sign in with an authorized OneCore staff account. Superadmin accounts use the separate administration portal.</p><a className="mt-4 inline-block text-primary underline" href="/staffs/login">Go to staff sign in</a></main>;

  return <main className="mx-auto max-w-[1500px] px-3 py-5 sm:px-6 lg:px-8">
    <header className="mb-5 flex flex-wrap items-center justify-between gap-3">
      <div><p className="text-xs font-semibold uppercase tracking-[.2em] text-primary">OneCore Staff Workspace</p><h1 className="mt-1 text-2xl font-bold tracking-tight">Messages</h1><p className="mt-1 text-sm text-muted-foreground">Private conversations with your OneCore colleagues.</p></div>
      <div className="flex items-center gap-2"><span className="inline-flex items-center gap-2 rounded-full border px-3 py-2 text-sm"><Bell className="size-4" />{notifications.data?.unread_count ?? 0} unread</span><Button variant="outline" size="icon" onClick={() => void refresh()} aria-label="Refresh messages"><RefreshCw className="size-4" /></Button><Button onClick={() => setShowNew(true)}><Plus className="mr-2 size-4" /> New message</Button></div>
    </header>
    <section className="grid min-h-[68vh] overflow-hidden rounded-2xl border bg-card shadow-sm lg:grid-cols-[340px_minmax(0,1fr)]">
      <aside className="border-b lg:border-b-0 lg:border-r">
        <div className="border-b p-4"><label className="relative block"><Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search conversations" aria-label="Search conversations" className="h-10 w-full rounded-lg border bg-background pl-9 pr-3 text-sm outline-none focus:ring-2 focus:ring-primary" /></label></div>
        <div className="max-h-[62vh] overflow-y-auto p-2">
          {filtered.map((item) => <button key={item.id} onClick={() => { setActiveId(item.id); markRead.mutate(item.id); }} className={`mb-1 flex w-full items-start gap-3 rounded-xl p-3 text-left transition hover:bg-muted ${activeId === item.id ? "bg-muted" : ""}`}>
            <span className="grid size-10 shrink-0 place-items-center rounded-full bg-primary/10 text-sm font-semibold text-primary">{item.is_group ? <Users className="size-4" /> : initials(item.title || "OneCore")}</span>
            <span className="min-w-0 flex-1"><span className="flex items-center justify-between gap-2"><strong className="truncate text-sm">{item.title || (item.is_group ? "Group conversation" : "Direct message")}</strong>{item.unread_count > 0 && <span className="rounded-full bg-primary px-2 py-0.5 text-[10px] font-bold text-primary-foreground">{item.unread_count}</span>}</span><span className="mt-1 block truncate text-xs text-muted-foreground">{item.last_message?.body ?? (item.is_group ? "Group conversation" : "No messages yet")}</span><span className="mt-1 block text-[10px] text-muted-foreground">{item.members.length} participants · {stamp(item.updated_at)}</span></span>
          </button>)}
          {!filtered.length && <p className="p-5 text-center text-sm text-muted-foreground">No conversations yet. Start a new message.</p>}
        </div>
        {!!notifications.data?.mentions.length && <div className="border-t p-3"><p className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground"><AtSign className="size-3" /> Recent mentions</p>{notifications.data.mentions.slice(0,3).map((item) => <button key={item.message_id} onClick={() => setActiveId(item.conversation_id)} className="mb-2 block w-full truncate rounded-lg bg-primary/5 p-2 text-left text-xs hover:bg-primary/10">{item.body}</button>)}</div>}
      </aside>
      <div className="flex min-h-[68vh] min-w-0 flex-col">
        {active ? <>
          <div className="flex items-center justify-between border-b px-5 py-4"><div><h2 className="font-semibold">{active.title || "Conversation"}</h2><p className="text-xs text-muted-foreground">{active.is_group ? "Group" : "Direct"} · {active.members.map((member) => member.full_name).join(", ")}</p></div><span className="rounded-full bg-muted px-3 py-1 text-xs">{active.members.length} members</span></div>
          <div className="flex-1 space-y-3 overflow-y-auto bg-muted/20 p-4 sm:p-6">
            {(messages.data ?? []).map((message) => { const own = message.sender_user_id === profile.data?.id; const sender = active.members.find((member) => member.id === message.sender_user_id); return <div key={message.id} className={`flex ${own ? "justify-end" : "justify-start"}`}><article className={`max-w-[85%] rounded-2xl px-4 py-3 shadow-sm ${own ? "bg-primary text-primary-foreground" : "border bg-card"}`}><p className="mb-1 text-[11px] font-semibold opacity-75">{own ? "You" : sender?.full_name ?? "OneCore staff"} · {stamp(message.created_at)}</p><p className="whitespace-pre-wrap break-words text-sm">{message.body}</p>{!!message.mention_user_ids.length && <p className="mt-2 text-[10px] opacity-75">Tagged: {message.mention_user_ids.map((id) => active.members.find((member) => member.id === id)?.full_name ?? "Staff").join(", ")}</p>}</article></div>; })}
            {!messages.data?.length && <p className="pt-16 text-center text-sm text-muted-foreground">This conversation is ready. Send the first message.</p>}
          </div>
          <div className="border-t bg-card p-4">
            {active.members.length > 1 && <div className="mb-3 flex flex-wrap items-center gap-2"><span className="text-xs text-muted-foreground">Tag staff:</span>{active.members.filter((member) => member.id !== profile.data?.id).map((member) => <button key={member.id} type="button" onClick={() => toggleMention(member.id)} className={`rounded-full border px-3 py-1 text-xs ${mentionIds.includes(member.id) ? "border-primary bg-primary/10 text-primary" : "hover:bg-muted"}`}>@{member.full_name}{mentionIds.includes(member.id) ? " ✓" : ""}</button>)}</div>}
            <form className="flex items-end gap-2" onSubmit={(event) => { event.preventDefault(); if (composer.trim() && !sendMessage.isPending) sendMessage.mutate(); }}>
              <textarea value={composer} onChange={(event) => setComposer(event.target.value)} rows={2} maxLength={10000} placeholder="Write a message…" aria-label="Write a message" className="min-h-12 flex-1 resize-y rounded-xl border bg-background p-3 text-sm outline-none focus:ring-2 focus:ring-primary" />
              <Button type="submit" disabled={!composer.trim() || sendMessage.isPending}><Send className="mr-2 size-4" />Send</Button>
            </form><p className="mt-2 text-[10px] text-muted-foreground">Messages are visible only to conversation participants. Staff tags notify the selected participants.</p>
          </div>
        </> : <div className="grid flex-1 place-items-center p-8 text-center"><div><span className="mx-auto grid size-14 place-items-center rounded-2xl bg-primary/10 text-primary"><MessageCircle className="size-7" /></span><h2 className="mt-4 text-lg font-semibold">Your OneCore inbox</h2><p className="mt-1 max-w-sm text-sm text-muted-foreground">Choose a conversation or start a new direct or group message with your colleagues.</p><Button className="mt-4" onClick={() => setShowNew(true)}><Plus className="mr-2 size-4" />Start a conversation</Button></div></div>}
      </div>
    </section>
    {showNew && <div className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-labelledby="new-message-title"><div className="max-h-[85vh] w-full max-w-lg overflow-hidden rounded-2xl border bg-card shadow-2xl"><div className="flex items-center justify-between border-b p-5"><div><h2 id="new-message-title" className="font-semibold">New conversation</h2><p className="text-xs text-muted-foreground">Select one colleague for a direct message or several for a group.</p></div><button onClick={() => setShowNew(false)} className="rounded-lg px-3 py-2 text-sm hover:bg-muted">Close</button></div><div className="space-y-3 p-5"><label className="block text-sm font-medium">Group name (optional)<input value={groupTitle} onChange={(event) => setGroupTitle(event.target.value)} maxLength={180} placeholder="e.g. Project delivery team" className="mt-1 h-10 w-full rounded-lg border bg-background px-3 text-sm" /></label><div className="max-h-72 space-y-1 overflow-y-auto rounded-xl border p-2">{(staff.data ?? []).filter((person) => person.id !== profile.data?.id).map((person) => <label key={person.id} className="flex cursor-pointer items-center gap-3 rounded-lg p-2 hover:bg-muted"><input type="checkbox" checked={selectedRecipients.includes(person.id)} onChange={() => toggleRecipient(person.id)} className="size-4 accent-primary" /><span className="grid size-9 place-items-center rounded-full bg-muted text-xs font-semibold">{initials(person.full_name)}</span><span className="min-w-0 flex-1"><span className="block text-sm font-medium">{person.full_name}</span><span className="block text-xs text-muted-foreground">{person.platform_role} · {person.email}</span></span></label>)}</div><p className="text-xs text-muted-foreground">{selectedRecipients.length} recipient(s) selected. The server independently validates every recipient.</p><Button className="w-full" disabled={!selectedRecipients.length || createConversation.isPending} onClick={() => createConversation.mutate()}>{createConversation.isPending ? "Creating…" : selectedRecipients.length > 1 ? "Create group conversation" : "Start direct message"}</Button></div></div></div>}
  </main>;
}
