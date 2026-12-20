import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImagePlus, UploadCloud, Save, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, apiUpload, describeApiError, getApiBaseUrl } from "@/lib/api";
import { toast } from "sonner";

const slots = [
  ["hero", "Homepage hero"],
  ["platform", "Platform architecture"],
  ["products", "Products & platforms"],
  ["solutions", "Industry solutions"],
  ["services", "Technology services"],
  ["sectors", "Who we serve"],
  ["testimonials", "Testimonials"],
  ["cta", "Call to action"],
  ["about", "About OneCore"],
  ["careers", "Careers"],
  ["trust", "Trust & Security"],
] as const;
type Slot = typeof slots[number][0];
type Theme = { font_family: string; heading_font: string; body_size: number; heading_scale: number; primary: string; secondary: string; accent: string; background: string; surface: string; text: string; muted_text: string; header_background: string; footer_background: string; border: string };
const defaultTheme: Theme = { font_family:"IBM Plex Sans", heading_font:"Space Grotesk", body_size:16, heading_scale:1, primary:"#ed7628", secondary:"#172b4d", accent:"#f28c28", background:"#fbfaf8", surface:"#ffffff", text:"#0f172a", muted_text:"#475569", header_background:"#ffffff", footer_background:"#1b2d3b", border:"#e2e8f0" };
type Positioning = { position: string; fit: "cover" | "contain" | "fill"; overlay: number; scale: number };
const defaultPositioning: Positioning = { position: "center", fit: "cover", overlay: 0, scale: 100 };
type Appearance = { stamp_media_id?: string | null; stamp_preview_url?: string | null; auth_background_settings?: Positioning; section_background_settings?: Record<string, Positioning>; theme: Theme; logo_media_id: string | null; logo_url: string | null; auth_background_media_id?: string | null; auth_background_url?: string | null; auth_background_content_type?: string | null; section_backgrounds: Record<string, string>; version: number };
type Uploaded = { media_id: string; filename: string; content_type: string };
type AppearanceVersion = { version: number; created_at: string; created_by_user_id: number | null; is_current: boolean; logo_media_id: string | null; stamp_media_id: string | null; auth_background_media_id: string | null; background_slots: string[]; reason: string };

export function PublicAppearancePanel({ canManage }: { canManage: boolean }) {
  const qc = useQueryClient();
  const [logoFile, setLogoFile] = useState<File | null>(null);
  const [stampFile, setStampFile] = useState<File | null>(null);
  const [authBackgroundFile, setAuthBackgroundFile] = useState<File | null>(null);
  const [files, setFiles] = useState<Partial<Record<Slot, File>>>({});
  const [theme, setTheme] = useState<Theme>(defaultTheme);
  const [authPositioning, setAuthPositioning] = useState<Positioning>(defaultPositioning);
  const [sectionPositioning, setSectionPositioning] = useState<Record<string, Positioning>>({});
  const appearance = useQuery({
    queryKey: ["public-site-appearance-admin"],
    queryFn: () => apiRequest<Appearance>("/admin/public-site/appearance"),
    retry: false,
  });
  const versions = useQuery({
    queryKey: ["public-site-appearance-versions"],
    queryFn: () => apiRequest<AppearanceVersion[]>("/admin/public-site/appearance/versions"),
    enabled: canManage,
    retry: false,
  });
  const mediaBase = getApiBaseUrl();
  useEffect(() => { if (appearance.data?.theme) setTheme({ ...defaultTheme, ...appearance.data.theme }); }, [appearance.data?.theme]);
  useEffect(() => { if (appearance.data) { setAuthPositioning({ ...defaultPositioning, ...appearance.data.auth_background_settings }); setSectionPositioning(Object.fromEntries(slots.map(([key]) => [key, { ...defaultPositioning, ...appearance.data?.section_background_settings?.[key] }]))); } }, [appearance.data?.version]);
  const save = useMutation({
    mutationFn: async () => {
      const current = appearance.data;
      if (!current) throw new Error("Current appearance settings are not available");
      let logoId = current.logo_media_id;
      let stampId = current.stamp_media_id ?? null;
      let authBackgroundId = current.auth_background_media_id ?? null;
      if (authBackgroundFile) authBackgroundId = (await apiUpload<Uploaded>("/admin/public-site/media", authBackgroundFile)).media_id;
      if (logoFile) logoId = (await apiUpload<Uploaded>("/admin/public-site/media", logoFile)).media_id;
      if (stampFile) stampId = (await apiUpload<Uploaded>("/admin/public-site/media", stampFile)).media_id;
      const backgrounds: Record<string, string> = {};
      for (const [key, value] of Object.entries(current.section_backgrounds ?? {})) {
        const match = value.match(/\/media\/([a-f0-9]+)$/i);
        if (match) backgrounds[key] = match[1];
      }
      for (const [key, file] of Object.entries(files)) {
        if (file) backgrounds[key] = (await apiUpload<Uploaded>("/admin/public-site/media", file)).media_id;
      }
      return apiRequest<Appearance>("/admin/public-site/appearance", {
        method: "PUT",
        body: { logo_media_id: logoId, stamp_media_id: stampId, auth_background_media_id: authBackgroundId, section_backgrounds: backgrounds, auth_background_settings: authPositioning, section_background_settings: sectionPositioning, theme, reason: "Updated public brand logo and section background images" },
      });
    },
    onSuccess: async () => {
      toast.success("Public website branding published");
      setLogoFile(null);
      setStampFile(null);
      setAuthBackgroundFile(null);
      setFiles({});
      await qc.invalidateQueries({ queryKey: ["public-site-appearance-admin"] });
      await qc.invalidateQueries({ queryKey: ["public-site-appearance-versions"] });
      await qc.invalidateQueries({ queryKey: ["public-site-appearance"] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const [previewLogo, setPreviewLogo] = useState<string | null>(null);
  const [previewStamp, setPreviewStamp] = useState<string | null>(null);
  const [previewImages, setPreviewImages] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!logoFile) { setPreviewLogo(null); return; }
    const url = URL.createObjectURL(logoFile);
    setPreviewLogo(url);
    return () => URL.revokeObjectURL(url);
  }, [logoFile]);
  useEffect(() => {
    if (!stampFile) { setPreviewStamp(null); return; }
    const url = URL.createObjectURL(stampFile);
    setPreviewStamp(url);
    return () => URL.revokeObjectURL(url);
  }, [stampFile]);
  useEffect(() => {
    const urls = Object.fromEntries(Object.entries(files).map(([key, file]) => [key, URL.createObjectURL(file)]));
    setPreviewImages(urls);
    return () => Object.values(urls).forEach((url) => URL.revokeObjectURL(url));
  }, [files]);
  const imageUrl = (path?: string | null) => path && mediaBase ? mediaBase + path : null;
  const canSave = !!logoFile || !!stampFile || !!authBackgroundFile || Object.keys(files).length > 0 || JSON.stringify(theme) !== JSON.stringify({ ...defaultTheme, ...(appearance.data?.theme ?? {}) }) || JSON.stringify(authPositioning) !== JSON.stringify({ ...defaultPositioning, ...(appearance.data?.auth_background_settings ?? {}) }) || JSON.stringify(sectionPositioning) !== JSON.stringify(appearance.data?.section_background_settings ?? {});
  return (
    <section className="space-y-5 rounded-xl border bg-card p-5">
      <header className="flex items-start gap-3">
        <span className="rounded-lg bg-primary/10 p-2 text-primary"><ImagePlus className="size-5" /></span>
        <div>
          <h2 className="font-semibold">Public Website Branding & Media Centre</h2>
          <p className="mt-1 text-sm text-muted-foreground">Manage the global OneCore logo and image backgrounds for public website sections. Changes apply to OneCore public pages only; client portal branding remains separate.</p>
        </div>
      </header>
      {appearance.isPending ? <p className="text-sm text-muted-foreground">Loading published appearance…</p> : appearance.isError ? <p role="alert" className="text-sm text-destructive">{describeApiError(appearance.error)}</p> : (
        <>
          <div className="space-y-3 rounded-lg border p-4">
            <div>
              <h3 className="font-medium">OneCore logo · upper-right header position</h3>
              <p className="text-xs text-muted-foreground">Upload a transparent PNG or WebP logo for the public company website. Check the preview against the site header before publishing.</p>
            </div>
            {(previewLogo || imageUrl(appearance.data?.logo_url)) && <img src={previewLogo || imageUrl(appearance.data?.logo_url) || ""} alt="OneCore logo preview" className="max-h-20 max-w-64 rounded bg-muted p-2 object-contain" />}
            {canManage && <input aria-label="Upload OneCore public logo" type="file" accept="image/png,image/webp,image/jpeg" onChange={(event) => setLogoFile(event.target.files?.[0] ?? null)} className="block w-full text-sm" />}
          </div>
          <div className="space-y-3 rounded-lg border p-4">
            <div><h3 className="font-medium">Official company stamp</h3><p className="text-xs text-muted-foreground">Upload the approved transparent PNG or WebP stamp used on official company documents. The file is scanned, privately stored and versioned; use the preview to check transparency and legibility before publishing. It remains private and is available only to authorised administrators and document workflows.</p></div>
            {appearance.data.stamp_preview_url && <img src={mediaBase + appearance.data.stamp_preview_url} alt="Current official company stamp" className="max-h-32 max-w-64 rounded border bg-white p-2 object-contain" />}
            {previewStamp && <img src={previewStamp} alt="New official company stamp preview" className="max-h-32 max-w-64 rounded border bg-white p-2 object-contain" />}
            {canManage && <input aria-label="Upload official company stamp" type="file" accept="image/png,image/webp" onChange={(event) => setStampFile(event.target.files?.[0] ?? null)} className="block w-full text-sm" />}
            <p className="text-xs text-muted-foreground">Saving creates a new appearance version and audit record. The stamp is not published through the public media URL.</p>
          </div>
          <div className="space-y-3 rounded-lg border p-4">
            <h3 className="font-medium">Sign-in page background</h3>
            <p className="text-xs text-muted-foreground">Upload a static image or a short MP4/WebM video. It appears behind the Superadmin, admin and staff sign-in panels without covering the forms.</p>
            {appearance.data.auth_background_url && !authBackgroundFile && (appearance.data.auth_background_content_type?.startsWith("video/") ? <video src={imageUrl(appearance.data.auth_background_url) || ""} controls muted className="max-h-52 w-full rounded-lg object-cover" /> : <img src={imageUrl(appearance.data.auth_background_url) || ""} alt="Sign-in background preview" className="max-h-52 w-full rounded-lg object-cover" />)}
            {authBackgroundFile && (authBackgroundFile.type.startsWith("video/") ? <video src={URL.createObjectURL(authBackgroundFile)} controls muted className="max-h-52 w-full rounded-lg object-cover" /> : <img src={URL.createObjectURL(authBackgroundFile)} alt="New sign-in background preview" className="max-h-52 w-full rounded-lg object-cover" />)}
            <div className="grid gap-2 sm:grid-cols-2">
              <label className="text-xs">Sign-in image position<select disabled={!canManage} value={authPositioning.position} onChange={e=>setAuthPositioning(v=>({...v,position:e.target.value}))} className="mt-1 h-9 w-full rounded-md border bg-background px-2">{["center","top","bottom","left","right","top left","top right","bottom left","bottom right"].map(v=><option key={v}>{v}</option>)}</select></label>
              <label className="text-xs">Sign-in image fit<select disabled={!canManage} value={authPositioning.fit} onChange={e=>setAuthPositioning(v=>({...v,fit:e.target.value as Positioning["fit"]}))} className="mt-1 h-9 w-full rounded-md border bg-background px-2">{["cover","contain","fill"].map(v=><option key={v}>{v}</option>)}</select></label>
              <label className="text-xs">Overlay darkness: {authPositioning.overlay}%<input disabled={!canManage} type="range" min="0" max="90" value={authPositioning.overlay} onChange={e=>setAuthPositioning(v=>({...v,overlay:Number(e.target.value)}))} className="w-full"/></label>
              <label className="text-xs">Image scale: {authPositioning.scale}%<input disabled={!canManage} type="range" min="50" max="200" value={authPositioning.scale} onChange={e=>setAuthPositioning(v=>({...v,scale:Number(e.target.value)}))} className="w-full"/></label>
            </div>
            {canManage && <input aria-label="Upload sign-in background image or video" type="file" accept="image/jpeg,image/png,image/webp,image/gif,video/mp4,video/webm" onChange={(event) => setAuthBackgroundFile(event.target.files?.[0] ?? null)} className="block w-full text-sm" />}
            <p className="text-xs text-muted-foreground">Images: up to 12 MB. Videos: MP4/WebM, up to 50 MB.</p>
          </div>
          <div className="space-y-4 rounded-lg border p-4"><div><h3 className="font-semibold">Public website typography & colour system</h3><p className="text-xs text-muted-foreground">Controls apply across OneCore public pages; client portals keep their own branding.</p></div><div className="grid gap-3 sm:grid-cols-2"><label className="text-sm">Body font<select className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={theme.font_family} onChange={e=>setTheme(t=>({...t,font_family:e.target.value}))}>{["IBM Plex Sans","Inter","Arial","Georgia","system-ui"].map(v=><option key={v}>{v}</option>)}</select></label><label className="text-sm">Heading font<select className="mt-1 h-10 w-full rounded-md border bg-background px-3" value={theme.heading_font} onChange={e=>setTheme(t=>({...t,heading_font:e.target.value}))}>{["Space Grotesk","IBM Plex Sans","Inter","Arial","Georgia","system-ui"].map(v=><option key={v}>{v}</option>)}</select></label><label className="text-sm">Body size: {theme.body_size}px<input type="range" min="13" max="22" value={theme.body_size} onChange={e=>setTheme(t=>({...t,body_size:Number(e.target.value)}))} className="mt-2 w-full" /></label><label className="text-sm">Heading scale: {theme.heading_scale.toFixed(2)}×<input type="range" min="0.75" max="1.35" step="0.05" value={theme.heading_scale} onChange={e=>setTheme(t=>({...t,heading_scale:Number(e.target.value)}))} className="mt-2 w-full" /></label><label className="flex items-center justify-between gap-3 rounded-md border p-2 text-sm">primary<input aria-label="primary colour" type="color" value={theme.primary} onChange={e=>setTheme(t=>({...t,primary:e.target.value}))} className="h-9 w-12 cursor-pointer" /></label>
<label className="flex items-center justify-between gap-3 rounded-md border p-2 text-sm">secondary<input aria-label="secondary colour" type="color" value={theme.secondary} onChange={e=>setTheme(t=>({...t,secondary:e.target.value}))} className="h-9 w-12 cursor-pointer" /></label>
<label className="flex items-center justify-between gap-3 rounded-md border p-2 text-sm">accent<input aria-label="accent colour" type="color" value={theme.accent} onChange={e=>setTheme(t=>({...t,accent:e.target.value}))} className="h-9 w-12 cursor-pointer" /></label>
<label className="flex items-center justify-between gap-3 rounded-md border p-2 text-sm">background<input aria-label="background colour" type="color" value={theme.background} onChange={e=>setTheme(t=>({...t,background:e.target.value}))} className="h-9 w-12 cursor-pointer" /></label>
<label className="flex items-center justify-between gap-3 rounded-md border p-2 text-sm">surface<input aria-label="surface colour" type="color" value={theme.surface} onChange={e=>setTheme(t=>({...t,surface:e.target.value}))} className="h-9 w-12 cursor-pointer" /></label>
<label className="flex items-center justify-between gap-3 rounded-md border p-2 text-sm">text<input aria-label="text colour" type="color" value={theme.text} onChange={e=>setTheme(t=>({...t,text:e.target.value}))} className="h-9 w-12 cursor-pointer" /></label>
<label className="flex items-center justify-between gap-3 rounded-md border p-2 text-sm">muted text<input aria-label="muted_text colour" type="color" value={theme.muted_text} onChange={e=>setTheme(t=>({...t,muted_text:e.target.value}))} className="h-9 w-12 cursor-pointer" /></label>
<label className="flex items-center justify-between gap-3 rounded-md border p-2 text-sm">header background<input aria-label="header_background colour" type="color" value={theme.header_background} onChange={e=>setTheme(t=>({...t,header_background:e.target.value}))} className="h-9 w-12 cursor-pointer" /></label>
<label className="flex items-center justify-between gap-3 rounded-md border p-2 text-sm">footer background<input aria-label="footer_background colour" type="color" value={theme.footer_background} onChange={e=>setTheme(t=>({...t,footer_background:e.target.value}))} className="h-9 w-12 cursor-pointer" /></label>
<label className="flex items-center justify-between gap-3 rounded-md border p-2 text-sm">border<input aria-label="border colour" type="color" value={theme.border} onChange={e=>setTheme(t=>({...t,border:e.target.value}))} className="h-9 w-12 cursor-pointer" /></label></div><div className="rounded-lg p-4" style={{backgroundColor:theme.background,color:theme.text,fontFamily:theme.font_family}}><h4 style={{fontFamily:theme.heading_font,color:theme.secondary,fontSize:(24*theme.heading_scale)+"px"}}>Live brand preview</h4><p style={{fontSize:theme.body_size+"px"}}>OneCore public website content preview.</p><button type="button" className="mt-3 rounded-md px-4 py-2 text-white" style={{backgroundColor:theme.primary}}>Primary action</button></div></div>
          <div className="grid gap-4 md:grid-cols-2">
            {slots.map(([key, label]) => {
              const existing = appearance.data?.section_backgrounds?.[key];
              const preview = previewImages[key];
              return <div key={key} className="space-y-2 rounded-lg border p-3">
                <div className="flex items-center justify-between gap-2"><h3 className="text-sm font-semibold">{label}</h3><span className="text-[10px] text-muted-foreground">{files[key] ? "New image selected" : existing ? "Published" : "Not configured"}</span></div>
                {(preview || imageUrl(existing)) && <img src={preview || imageUrl(existing) || ""} alt={label + " background preview"} className="h-28 w-full rounded-md object-cover" />}
                <div className="grid grid-cols-2 gap-2">
                  <label className="text-xs">Position<select disabled={!canManage} value={(sectionPositioning[key]??defaultPositioning).position} onChange={e=>setSectionPositioning(v=>({...v,[key]:{...defaultPositioning,...v[key],position:e.target.value}}))} className="mt-1 h-9 w-full rounded-md border bg-background px-2">{["center","top","bottom","left","right","top left","top right","bottom left","bottom right"].map(v=><option key={v}>{v}</option>)}</select></label>
                  <label className="text-xs">Fit<select disabled={!canManage} value={(sectionPositioning[key]??defaultPositioning).fit} onChange={e=>setSectionPositioning(v=>({...v,[key]:{...defaultPositioning,...v[key],fit:e.target.value as Positioning["fit"]}}))} className="mt-1 h-9 w-full rounded-md border bg-background px-2">{["cover","contain","fill"].map(v=><option key={v}>{v}</option>)}</select></label>
                  <label className="col-span-2 text-xs">Overlay: {(sectionPositioning[key]??defaultPositioning).overlay}%<input disabled={!canManage} type="range" min="0" max="90" value={(sectionPositioning[key]??defaultPositioning).overlay} onChange={e=>setSectionPositioning(v=>({...v,[key]:{...defaultPositioning,...v[key],overlay:Number(e.target.value)}}))} className="w-full"/></label>
                </div>
                {canManage && <input aria-label={"Upload " + label + " background"} type="file" accept="image/jpeg,image/png,image/webp,image/gif" onChange={(event) => setFiles((old) => ({ ...old, [key]: event.target.files?.[0] ?? undefined }))} className="block w-full text-xs" />}
              </div>;
            })}
          </div>
          {canManage ? <div className="flex flex-wrap items-center gap-3 border-t pt-4">
            <Button disabled={!canSave || save.isPending} onClick={() => save.mutate()}><UploadCloud className="mr-2 size-4" />{save.isPending ? "Uploading & publishing…" : "Publish branding & images"}</Button>
            <Button variant="outline" onClick={() => void appearance.refetch()} disabled={appearance.isFetching}><RefreshCw className="mr-2 size-4" />Refresh</Button>
            <span className="text-xs text-muted-foreground">Version {appearance.data.version}. Images are scanned and stored in managed object storage.</span>
          </div> : <p className="text-sm text-muted-foreground">Read-only. Global configuration management permission is required to publish branding.</p>}
          {canManage && <div className="space-y-2 border-t pt-4">
            <div><h3 className="font-semibold">Branding version history</h3><p className="text-xs text-muted-foreground">Previous approved appearance configurations are retained for audit and historical reference. Published legal documents keep their own immutable logo and stamp snapshots.</p></div>
            {versions.isPending ? <p className="text-sm text-muted-foreground">Loading version history…</p> : versions.isError ? <p className="text-sm text-destructive">{describeApiError(versions.error)}</p> : <div className="space-y-2">{(versions.data ?? []).map((version) => <article key={version.version} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-sm"><div><p className="font-medium">Version {version.version} {version.is_current ? "· Current" : ""}</p><p className="text-xs text-muted-foreground">{new Date(version.created_at).toLocaleString()} · {version.background_slots.length} background slots · Logo {version.logo_media_id ? "set" : "not set"} · Stamp {version.stamp_media_id ? "set" : "not set"}</p><p className="text-xs text-muted-foreground">{version.reason}</p></div>{!version.is_current && <Button size="sm" variant="outline" disabled={save.isPending} onClick={async () => { if (!window.confirm("Restore branding version " + version.version + "? This will create a new current version and keep the existing history.")) return; try { await apiRequest("/admin/public-site/appearance/restore/" + version.version + "?reason=" + encodeURIComponent("Superadmin restored previous brand configuration")); toast.success("Branding version restored"); await Promise.all([qc.invalidateQueries({ queryKey: ["public-site-appearance-admin"] }), qc.invalidateQueries({ queryKey: ["public-site-appearance"] }), qc.invalidateQueries({ queryKey: ["public-site-appearance-versions"] })]); } catch (error) { toast.error(describeApiError(error)); } }}>Restore</Button>}</article>)}{!versions.data?.length && <p className="text-sm text-muted-foreground">No previous branding versions.</p>}</div>}
          </div>}
        </>
      )}
    </section>
  );
}
