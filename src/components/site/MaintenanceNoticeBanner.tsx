import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CalendarClock } from "lucide-react";
import { api } from "@/lib/api";
export function MaintenanceNoticeBanner(){
 const query=useQuery({queryKey:["public-maintenance-notices"],queryFn:({signal})=>api.listPublicMaintenanceNotices(signal),staleTime:30000,refetchInterval:60000,retry:1});
 if(!query.data?.length)return null;
 return <aside aria-label="Platform maintenance notices" className="border-b border-amber-500/30 bg-amber-500/10">
  <div className="container-page space-y-2 py-3">{query.data.map(item=><div key={item.id} className="flex items-start gap-3 text-sm">
   <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700"/>
   <div className="min-w-0"><p className="font-semibold text-foreground">{item.title} <span className="ml-1 rounded-full bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium">{item.status==="active"?"Maintenance in progress":"Scheduled maintenance"}</span></p>
    {item.description&&<p className="mt-0.5 text-muted-foreground">{item.description}</p>}
    <p className="mt-1 flex flex-wrap items-center gap-1 text-xs text-muted-foreground"><CalendarClock className="size-3"/> {new Date(item.starts_at).toLocaleString()} – {new Date(item.ends_at).toLocaleString()} ({item.timezone}){item.services.length?" · Services: "+item.services.join(", "):""}</p>
   </div>
  </div>)}</div>
 </aside>;
}