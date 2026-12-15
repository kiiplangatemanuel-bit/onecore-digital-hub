import { useEffect } from "react";
import { useQueries } from "@tanstack/react-query";
import { useRouterState } from "@tanstack/react-router";
import { publicApiRequest, getApiBaseUrl, isApiConfigured } from "@/lib/api";

type Item={id:number;section:string;title:string;summary:string;body:string;image_url?:string|null;seo_title?:string;seo_description?:string;published_at?:string|null};
export function routeTarget(path:string):{section:string;slug?:string}|null{
 if(path==="/")return {section:"homepage"};
 if(path==="/about")return {section:"pages",slug:"about"};
 if(path==="/community")return {section:"community"};
 if(path==="/events")return {section:"events"};
 if(path==="/careers")return {section:"careers"};
 if(path==="/docs"||path.startsWith("/docs/"))return {section:"docs"};
 if(path==="/partners"||path.startsWith("/partners/"))return {section:"partners"};
 if(path==="/developers"||path.startsWith("/developers/"))return {section:"developers"};
 if(path==="/trust"||path.startsWith("/trust/"))return {section:"trust"};
 if(path==="/status"||path.startsWith("/status/"))return {section:"status"};
 if(path==="/news"||path.startsWith("/news/"))return {section:"news"};
 if(path==="/pricing")return {section:"pages",slug:"pricing"};
 if(path==="/products")return {section:"products"};
 if(path.startsWith("/products/"))return {section:"products",slug:path.split("/")[2]};
 if(path==="/solutions")return {section:"solutions"};
 if(path.startsWith("/solutions/"))return {section:"solutions",slug:path.split("/")[2]};
 if(path==="/search")return {section:"pages",slug:"search"};
 if(path==="/support")return {section:"pages",slug:"support"};
 return null;
}
export function PublicSiteContentSlot(){
 const path=useRouterState({select:s=>s.location.pathname});
 const target=routeTarget(path);
 const sections=target?.section==="homepage"?["homepage","testimonials","awards"]:[target?.section];
 const queries=useQueries({queries:sections.map(section=>({
  queryKey:["public-site-content-slot",section,target?.slug],
  queryFn:()=>publicApiRequest<Item[]>("/public-site/"+section+(target?.slug?"?slug="+encodeURIComponent(target.slug):"")),
  enabled:!!target&&isApiConfigured(),staleTime:30_000,retry:1,
 }))});
 const items=queries.flatMap(query=>query.data??[]);
 const item=items[0];
 useEffect(()=>{
  if(!item)return;
  const previousTitle=document.title;
  const description=document.querySelector('meta[name="description"]') as HTMLMetaElement|null;
  const previousDescription=description?.content??null;
  if(item.seo_title)document.title=item.seo_title;
  if(item.seo_description){
   const meta=description??document.createElement("meta");
   meta.name="description";meta.content=item.seo_description;
   if(!description)document.head.appendChild(meta);
  }
  const ogTitle=document.querySelector('meta[property="og:title"]') as HTMLMetaElement|null;
  const ogDescription=document.querySelector('meta[property="og:description"]') as HTMLMetaElement|null;
  const previousOgTitle=ogTitle?.content??null;const previousOgDescription=ogDescription?.content??null;
  if(item.seo_title&&ogTitle)ogTitle.content=item.seo_title;
  if(item.seo_description&&ogDescription)ogDescription.content=item.seo_description;
  return ()=>{
   document.title=previousTitle;
   if(description&&previousDescription!==null)description.content=previousDescription;
   if(ogTitle&&previousOgTitle!==null)ogTitle.content=previousOgTitle;
   if(ogDescription&&previousOgDescription!==null)ogDescription.content=previousOgDescription;
  };
 },[item]);
 if(!target||!items.length)return null;
 return <section aria-label="Published OneCore website content" className="mx-auto w-full max-w-7xl space-y-4 px-4 py-6 sm:px-6 lg:px-8">
  {items.map(entry=><article key={entry.id} className="overflow-hidden rounded-xl border bg-card p-5 shadow-sm">
   {entry.image_url&&<img src={entry.image_url.startsWith("/api/v1/")&&getApiBaseUrl()?getApiBaseUrl()+entry.image_url:entry.image_url} alt="" loading="lazy" className="mb-4 max-h-72 w-full rounded-lg object-cover"/>}
   <h2 className="text-lg font-semibold">{entry.title}</h2>
   {entry.summary&&<p className="mt-2 text-sm text-muted-foreground">{entry.summary}</p>}
   <p className="mt-3 whitespace-pre-wrap text-sm leading-6">{entry.body}</p>
  </article>)}
 </section>;
}
