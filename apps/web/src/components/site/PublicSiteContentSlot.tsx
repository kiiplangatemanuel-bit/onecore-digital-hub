import { useQuery } from "@tanstack/react-query";
import { useRouterState } from "@tanstack/react-router";
import { apiRequest, isApiConfigured } from "@/lib/api";

type Item={id:number;title:string;summary:string;body:string;image_url?:string|null;published_at?:string|null};
function sectionFor(path:string):string|null{
 if(path==="/")return "homepage";
 if(path==="/community")return "community";
 if(path==="/events")return "events";
 if(path==="/careers")return "careers";
 if(path==="/docs"||path.startsWith("/docs/"))return "docs";
 if(path==="/partners"||path.startsWith("/partners/"))return "partners";
 if(path==="/developers"||path.startsWith("/developers/"))return "developers";
 if(path==="/trust"||path.startsWith("/trust/"))return "trust";
 if(path==="/status"||path.startsWith("/status/"))return "status";
 if(path==="/news"||path.startsWith("/news/"))return "news";
 if(path.startsWith("/solutions/")||path.startsWith("/products/"))return "pages";
 if(path==="/maintenance")return "maintenance";
 return null;
}
export function PublicSiteContentSlot(){
 const path=useRouterState({select:s=>s.location.pathname});
 const section=sectionFor(path);
 const query=useQuery({queryKey:["public-site-content-slot",section],queryFn:()=>apiRequest<Item[]>("/public-site/"+section),enabled:!!section&&isApiConfigured(),staleTime:30_000,retry:1});
 if(!section||!query.data?.length)return null;
 return <section aria-label="Published OneCore updates" className="mx-auto w-full max-w-7xl space-y-4 px-4 py-6 sm:px-6 lg:px-8">
  {query.data.map(item=><article key={item.id} className="overflow-hidden rounded-xl border bg-card p-5 shadow-sm">
   {item.image_url&&<img src={item.image_url} alt="" loading="lazy" className="mb-4 max-h-72 w-full rounded-lg object-cover"/>}
   <h2 className="text-lg font-semibold">{item.title}</h2>
   {item.summary&&<p className="mt-2 text-sm text-muted-foreground">{item.summary}</p>}
   <p className="mt-3 whitespace-pre-wrap text-sm leading-6">{item.body}</p>
  </article>)}
 </section>;
}
