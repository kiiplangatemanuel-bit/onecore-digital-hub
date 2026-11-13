import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Download, FileText, Folder, FolderPlus, History, RefreshCw, Share2, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, PageHero, Section } from "@/components/site/blocks";
import { apiRequest, apiUpload, describeApiError, getAccessToken, getApiBaseUrl } from "@/lib/api";
import { pageHead } from "@/lib/site";

type ManagedFile = { id: number; parent_id: number | null; name: string; is_folder: boolean; content_type: string; size_bytes: number; sha256: string; classification: string; scan_status: string; created_at: string };
type FileVersion = { id: number; version_number: number; content_type: string; size_bytes: number; sha256: string; scan_status: string; created_at: string };
type FileShare = { id: number; file_id: number; expires_at: string; max_downloads: number; downloads: number; revoked_at?: string | null };
type ShareCreated = { id: number; token: string; download_path: string; expires_at: string; max_downloads: number };

export const Route = createFileRoute("/app/files")({
  head: () => pageHead({ title: "Files & documents", description: "Private organization file storage with malware scanning, versions and controlled sharing.", path: "/app/files", noindex: true }),
  component: FilesWorkspace,
});

function FilesWorkspace() {
  const token = getAccessToken();
  const qc = useQueryClient();
  const [parentId, setParentId] = useState<number | null>(null);
  const [folderName, setFolderName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [classification, setClassification] = useState("internal");
  const [selectedFile, setSelectedFile] = useState<number | null>(null);
  const [share, setShare] = useState<ShareCreated | null>(null);
  const [busy, setBusy] = useState(false);
  const files = useQuery({ queryKey: ["managed-files", parentId], queryFn: () => apiRequest<ManagedFile[]>(`/files${parentId ? `?parent_id=${parentId}` : ""}`), enabled: !!token, retry: false });
  const versions = useQuery({ queryKey: ["managed-file-versions", selectedFile], queryFn: () => apiRequest<FileVersion[]>(`/files/${selectedFile}/versions`), enabled: !!token && selectedFile !== null, retry: false });
  const shares = useQuery({ queryKey: ["managed-file-shares"], queryFn: () => apiRequest<FileShare[]>("/files/shares"), enabled: !!token, retry: false });

  async function refresh() {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["managed-files"] }),
      qc.invalidateQueries({ queryKey: ["managed-file-versions"] }),
      qc.invalidateQueries({ queryKey: ["managed-file-shares"] }),
    ]);
  }
  async function createFolder(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true);
    try {
      await apiRequest("/files/folders", { method: "POST", body: { name: folderName.trim(), parent_id: parentId } });
      setFolderName(""); toast.success("Folder created"); await refresh();
    } catch(error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  }
  async function uploadFile() {
    if (!file) return;
    setBusy(true);
    try {
      const form = new FormData(); form.append("file", file); form.append("classification", classification);
      const query = parentId ? `?parent_id=${parentId}` : "";
      await apiUpload(`/files/upload${query}`, form);
      setFile(null); toast.success("File uploaded and scanned"); await refresh();
    } catch(error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  }
  async function removeFile(item: ManagedFile) {
    setBusy(true);
    try { await apiRequest(`/files/${item.id}`, { method: "DELETE" }); toast.success("File removed"); if(selectedFile===item.id)setSelectedFile(null); await refresh(); }
    catch(error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  }
  async function downloadFile(item: ManagedFile) {
    try {
      const result = await apiRequest<{url:string}>(`/files/${item.id}/download`);
      const anchor = document.createElement("a"); anchor.href=result.url; anchor.target="_blank"; anchor.rel="noopener noreferrer"; anchor.download=item.name; anchor.click();
    } catch(error) { toast.error(describeApiError(error)); }
  }
  async function uploadVersion() {
    if (!file || selectedFile === null) return;
    setBusy(true);
    try {
      const form=new FormData(); form.append("file",file);
      await apiUpload(`/files/${selectedFile}/versions`,form);
      setFile(null); toast.success("New file version uploaded"); await refresh();
    } catch(error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  }
  async function downloadVersion(version: FileVersion) {
    if(selectedFile===null)return;
    try {
      const result=await apiRequest<{url:string}>(`/files/${selectedFile}/versions/${version.id}/download`);
      const anchor=document.createElement("a"); anchor.href=result.url; anchor.target="_blank"; anchor.rel="noopener noreferrer"; anchor.click();
    } catch(error) { toast.error(describeApiError(error)); }
  }
  async function createShare(item: ManagedFile) {
    setBusy(true);
    try {
      const result=await apiRequest<ShareCreated>(`/files/${item.id}/shares`,{method:"POST",body:{expires_in_hours:24,max_downloads:1}});
      setShare(result); toast.success("Time-limited share created"); await refresh();
    } catch(error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  }
  async function revokeShare(id:number) {
    setBusy(true);
    try { await apiRequest(`/files/shares/${id}/revoke`,{method:"POST"}); toast.success("Share revoked"); await refresh(); }
    catch(error) { toast.error(describeApiError(error)); }
    finally { setBusy(false); }
  }

  if(!token)return <SiteLayout><Section><EmptyNotice title="Sign in required" body="Private organization file storage is available to authenticated members." action={<Link to="/login" className="text-primary underline">Sign in</Link>}/></Section></SiteLayout>;
  const base=getApiBaseUrl();
  return <SiteLayout>
    <PageHero eyebrow="Secure files centre" title="Files & documents" intro="Private organization storage with tenant-scoped access, malware scanning, immutable file versions and expiring download shares.">
      <Link to="/app" className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"><ArrowLeft className="size-4"/> Back to workspace</Link>
    </PageHero>
    <Section>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><p className="text-sm text-muted-foreground">Files are stored in a private bucket. Uploads fail closed unless object storage and malware scanning are configured.</p><Button variant="outline" onClick={()=>void refresh()}><RefreshCw className="mr-2 size-4"/> Refresh</Button></div>
        <div className="grid gap-4 lg:grid-cols-2">
          <form onSubmit={createFolder} className="rounded-xl border bg-card p-4"><h2 className="font-semibold">Create folder</h2><div className="mt-3 flex gap-2"><input required minLength={1} maxLength={255} value={folderName} onChange={e=>setFolderName(e.target.value)} placeholder="Folder name" className="h-10 min-w-0 flex-1 rounded-md border bg-background px-3"/><Button disabled={busy}><FolderPlus className="mr-2 size-4"/> Create</Button></div></form>
          <div className="rounded-xl border bg-card p-4"><h2 className="font-semibold">Upload file</h2><div className="mt-3 grid gap-2 sm:grid-cols-[1fr_auto]"><input type="file" onChange={e=>setFile(e.target.files?.[0]??null)} className="min-w-0 text-sm"/><select value={classification} onChange={e=>setClassification(e.target.value)} className="h-10 rounded-md border bg-background px-3 text-sm"><option value="internal">Internal</option><option value="confidential">Confidential</option><option value="restricted">Restricted</option></select></div><Button className="mt-3" disabled={busy||!file} onClick={()=>void uploadFile()}><Upload className="mr-2 size-4"/> Upload and scan</Button>{file&&<p className="mt-2 text-xs text-muted-foreground">{file.name} · {(file.size/1024/1024).toFixed(2)} MB · maximum 20 MB</p>}</div>
        </div>
        {share && <div className="rounded-xl border border-primary/30 bg-card p-4"><h2 className="font-semibold">Share link — shown once</h2><p className="mt-1 text-sm text-muted-foreground">This link expires and permits one download. Store it securely; the token cannot be retrieved later.</p><code className="mt-3 block break-all rounded bg-muted p-3 text-xs">{base}{share.download_path}</code><Button className="mt-3" size="sm" variant="outline" onClick={()=>setShare(null)}>Dismiss</Button></div>}
        <div className="rounded-xl border bg-card p-4">
          <div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="font-semibold">Organization files</h2><p className="text-xs text-muted-foreground">{parentId===null?"Root folder":`Folder #${parentId}`}</p></div><div className="flex gap-2">{parentId!==null&&<Button size="sm" variant="outline" onClick={()=>setParentId(null)}>Root folder</Button>}</div></div>
          {files.isPending?<p className="mt-4 text-sm text-muted-foreground">Loading files…</p>:files.isError?<p role="alert" className="mt-4 text-sm text-destructive">{describeApiError(files.error)}</p>:(files.data??[]).length===0?<p className="mt-4 text-sm text-muted-foreground">No files or folders in this location.</p>:<div className="mt-3 divide-y">{files.data.map(item=><div key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3"><div className="flex min-w-0 items-center gap-3">{item.is_folder?<Folder className="size-5 text-muted-foreground"/>:<FileText className="size-5 text-muted-foreground"/>}<div className="min-w-0"><p className="truncate text-sm font-medium">{item.name}</p><p className="text-xs text-muted-foreground">{item.is_folder?"Folder":`${(item.size_bytes/1024).toFixed(1)} KB · ${item.content_type}`} · {item.classification} · scan {item.scan_status}</p></div></div><div className="flex flex-wrap gap-1">{item.is_folder?<Button size="sm" variant="outline" onClick={()=>setParentId(item.id)}>Open</Button>:<><Button size="sm" variant="outline" onClick={()=>void downloadFile(item)}><Download className="mr-1 size-3"/> Download</Button><Button size="sm" variant="outline" onClick={()=>setSelectedFile(selectedFile===item.id?null:item.id)}><History className="mr-1 size-3"/> Versions</Button><Button size="sm" variant="outline" onClick={()=>void createShare(item)} disabled={busy}><Share2 className="mr-1 size-3"/> Share</Button></>}<Button size="sm" variant="ghost" aria-label={`Delete ${item.name}`} onClick={()=>void removeFile(item)} disabled={busy}><Trash2 className="size-4"/></Button></div></div>)}</div>}
        </div>
        {selectedFile!==null&&<div className="rounded-xl border bg-card p-4"><h2 className="font-semibold">File versions</h2>{versions.isPending?<p className="mt-3 text-sm text-muted-foreground">Loading versions…</p>:versions.isError?<p role="alert" className="mt-3 text-sm text-destructive">{describeApiError(versions.error)}</p>:(versions.data??[]).map(version=><div key={version.id} className="flex items-center justify-between gap-3 border-b py-3 text-sm"><span>Version {version.version_number} · {(version.size_bytes/1024).toFixed(1)} KB · {version.scan_status}</span><Button size="sm" variant="outline" onClick={()=>void downloadVersion(version)}><Download className="mr-1 size-3"/> Download</Button></div>)}<div className="mt-4 flex flex-wrap items-center gap-2"><input type="file" onChange={e=>setFile(e.target.files?.[0]??null)} className="min-w-0 text-sm"/><Button size="sm" disabled={busy||!file} onClick={()=>void uploadVersion()}><Upload className="mr-1 size-3"/> Upload new version</Button></div></div>}
        <div className="rounded-xl border bg-card p-4"><h2 className="font-semibold">Shared links</h2>{shares.isPending?<p className="mt-3 text-sm text-muted-foreground">Loading shares…</p>:shares.isError?<p className="mt-3 text-sm text-muted-foreground">Share management requires organization manage permission: {describeApiError(shares.error)}</p>:(shares.data??[]).length===0?<p className="mt-3 text-sm text-muted-foreground">No file shares created.</p>:(shares.data??[]).map(item=><div key={item.id} className="flex flex-wrap items-center justify-between gap-2 border-b py-3 text-sm"><span>File #{item.file_id} · {item.downloads}/{item.max_downloads} downloads · expires {new Date(item.expires_at).toLocaleString()} · {item.revoked_at?"revoked":"active"}</span>{!item.revoked_at&&<Button size="sm" variant="outline" onClick={()=>void revokeShare(item.id)} disabled={busy}>Revoke</Button>}</div>)}</div>
      </div>
    </Section>
  </SiteLayout>;
}
