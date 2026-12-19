import { useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Download, FileText, Palette, Save, Stamp } from "lucide-react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { apiRequest, apiUpload, describeApiError } from "@/lib/api";

type BrandDraft = { companyAddress: string; companyPhone: string; signatoryName: string; signatoryTitle: string; signatureImageDataUrl: string; documentKind: string; logoName: string; tagline: string; primary: string; accent: string; logoStyle: "round" | "square" | "wordmark"; stampText: string; stampNumber: string; stampColor: string; documentTitle: string; documentBody: string };
const KEY = "onecore.superadmin.design-studio.v1";
const defaults: BrandDraft = { companyAddress: "", companyPhone: "", signatoryName: "", signatoryTitle: "", signatureImageDataUrl: "", documentKind: "contract", logoName: "OneCore", tagline: "Digital Hub", primary: "#0757d8", accent: "#14a7ff", logoStyle: "round", stampText: "OFFICIAL", stampNumber: "OC-001", stampColor: "#0757d8", documentTitle: "Official OneCore Document", documentBody: "This document is issued by OneCore Solutions Ltd.\n\nPurpose:\n\nPrepared by:\n\nDate:" };
const escapeXml = (value: string) => value.replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char] || char);
function saveBlob(name: string, content: string, type = "image/svg+xml") { const url = URL.createObjectURL(new Blob([content], { type })); const anchor = document.createElement("a"); anchor.href = url; anchor.download = name; anchor.click(); URL.revokeObjectURL(url); }
async function svgAsPngFile(svg: string, filename: string): Promise<File> {
  const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  try {
    const image = new Image();
    image.src = url;
    await new Promise<void>((resolve, reject) => {
      image.onload = () => resolve();
      image.onerror = () => reject(new Error("Artwork preview could not be rendered"));
    });
    const viewBox = svg.match(/viewBox="0 0 ([0-9.]+) ([0-9.]+)"/);
    const width = Math.max(480, Number(viewBox?.[1] ?? image.naturalWidth) * 3);
    const height = Math.max(480, Number(viewBox?.[2] ?? image.naturalHeight) * 3);
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Artwork canvas is unavailable");
    context.drawImage(image, 0, 0, width, height);
    const blob = await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob((value) => value ? resolve(value) : reject(new Error("PNG export failed")), "image/png"),
    );
    return new File([blob], filename, { type: "image/png" });
  } finally {
    URL.revokeObjectURL(url);
  }
}
type Appearance = {
  logo_media_id: string | null; stamp_media_id?: string | null;
  auth_background_media_id?: string | null; auth_background_settings?: Record<string, unknown>;
  section_backgrounds: Record<string, string>; section_background_settings?: Record<string, Record<string, unknown>>;
  theme: Record<string, unknown>;
};
export function OneCoreDesignStudio({ canManage }: { canManage: boolean }) {
  const queryClient = useQueryClient();
  const [publishing, setPublishing] = useState<"logo" | "stamp" | null>(null);
  const [draft, setDraft] = useState<BrandDraft>(defaults);
  const [saved, setSaved] = useState(false);
  useEffect(() => { try { const raw = localStorage.getItem(KEY); if (raw) setDraft({ ...defaults, ...JSON.parse(raw) as Partial<BrandDraft> }); } catch { /* ignore invalid local draft */ } }, []);
  const logoSvg = useMemo(() => {
    const shape = draft.logoStyle === "round" ? '<circle cx="34" cy="34" r="29" />' : '<rect x="5" y="5" width="58" height="58" rx="12" />';
    const mark = draft.logoStyle === "wordmark" ? "" : shape;
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 90"><g fill="${draft.primary}">${mark}<text x="34" y="48" text-anchor="middle" font-family="Arial" font-size="42" font-weight="700" fill="#fff" ${draft.logoStyle === "wordmark" ? 'display="none"' : ""}>1</text></g><text x="82" y="42" font-family="Arial" font-size="34" font-weight="700" fill="${draft.primary}">${escapeXml(draft.logoName)}</text><text x="84" y="68" font-family="Arial" font-size="18" fill="#334155">${escapeXml(draft.tagline)}</text></svg>`;
  }, [draft.logoName, draft.tagline, draft.primary, draft.logoStyle]);
  const stampSvg = useMemo(() => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 240"><circle cx="120" cy="120" r="104" fill="none" stroke="${draft.stampColor}" stroke-width="7"/><circle cx="120" cy="120" r="88" fill="none" stroke="${draft.stampColor}" stroke-width="2"/><text x="120" y="100" text-anchor="middle" font-family="Arial" font-size="21" font-weight="700" fill="${draft.stampColor}">${escapeXml(draft.stampText.toUpperCase())}</text><text x="120" y="135" text-anchor="middle" font-family="Arial" font-size="15" fill="${draft.stampColor}">ONECORE SOLUTIONS</text><text x="120" y="163" text-anchor="middle" font-family="Arial" font-size="13" fill="${draft.stampColor}">${escapeXml(draft.stampNumber)}</text></svg>`, [draft.stampText, draft.stampNumber, draft.stampColor]);
  const publishArtwork = async (kind: "logo" | "stamp") => {
    if (!canManage || publishing) return;
    setPublishing(kind);
    try {
      const artwork = await svgAsPngFile(kind === "logo" ? logoSvg : stampSvg, kind === "logo" ? "onecore-logo.png" : "onecore-company-stamp.png");
      const uploaded = await apiUpload<{ media_id: string }>("/admin/public-site/media", artwork);
      const current = await apiRequest<Appearance>("/admin/public-site/appearance");
      const sectionBackgrounds: Record<string, string> = {};
      for (const [slot, url] of Object.entries(current.section_backgrounds ?? {})) {
        const match = url.match(/\\/media\\/([a-f0-9]+)$/i);
        if (match) sectionBackgrounds[slot] = match[1];
      }
      await apiRequest("/admin/public-site/appearance", {
        method: "PUT",
        body: {
          logo_media_id: kind === "logo" ? uploaded.media_id : current.logo_media_id,
          stamp_media_id: kind === "stamp" ? uploaded.media_id : current.stamp_media_id ?? null,
          auth_background_media_id: current.auth_background_media_id ?? null,
          section_backgrounds: sectionBackgrounds,
          auth_background_settings: current.auth_background_settings ?? {},
          section_background_settings: current.section_background_settings ?? {},
          theme: current.theme ?? {},
          reason: kind === "logo" ? "Published logo artwork from OneCore Design Studio" : "Published company stamp artwork from OneCore Design Studio",
        },
      });
      await queryClient.invalidateQueries({ queryKey: ["public-site-appearance-admin"] });
      await queryClient.invalidateQueries({ queryKey: ["public-site-appearance"] });
      toast.success(kind === "logo" ? "Logo artwork uploaded and published to the public website" : "Stamp artwork uploaded and published as a public brand asset");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setPublishing(null);
    }
  };

  const uploadCeoSignature = (file?: File) => { if (!file) return; if (!file.type.startsWith("image/")) { toast.error("Choose an image file for the CEO-provided signature"); return; } const reader = new FileReader(); reader.onload = () => { update("signatureImageDataUrl", String(reader.result || "")); toast.success("CEO signature image added as an unapproved draft"); }; reader.readAsDataURL(file); };\n  const update = <K extends keyof BrandDraft>(key: K, value: BrandDraft[K]) => { setDraft(current => ({ ...current, [key]: value })); setSaved(false); };
  const save = () => { localStorage.setItem(KEY, JSON.stringify(draft)); setSaved(true); toast.success("Design draft saved in this browser"); };
  const applyDocumentTemplate = (kind: string) => {
    const templates: Record<string, { title: string; body: string }> = {
      contract: { title: "OneCore Employment Contract", body: "EMPLOYMENT CONTRACT\\n\\nThis agreement is made between OneCore Solutions Ltd (the Employer) and {{employee_name}} (the Employee).\\n\\n1. ROLE AND RESPONSIBILITIES\\nPosition: {{position}}\\nStart date: {{start_date}}\\n\\n2. TERMS OF EMPLOYMENT\\n{{employment_terms}}\\n\\n3. CONFIDENTIALITY AND DATA PROTECTION\\n{{confidentiality_terms}}\\n\\n4. TERMINATION\\n{{termination_terms}}\\n\\nSigned for the Employer: ____________________\\nEmployee: ____________________\\nDate: ____________________" },
      agreement: { title: "OneCore Service Agreement", body: "SERVICE AGREEMENT\\n\\nParties: OneCore Solutions Ltd and {{client_name}}\\nEffective date: {{effective_date}}\\n\\n1. SCOPE OF SERVICES\\n{{scope}}\\n\\n2. FEES AND PAYMENT\\n{{fees}}\\n\\n3. CONFIDENTIALITY\\n{{confidentiality}}\\n\\n4. TERM AND TERMINATION\\n{{term}}\\n\\nAuthorised signatures: ____________________" },
      terms: { title: "OneCore Terms and Conditions", body: "TERMS AND CONDITIONS\\n\\nEffective date: {{effective_date}}\\n\\n1. DEFINITIONS AND ACCEPTANCE\\n{{acceptance}}\\n\\n2. SERVICES AND ACCESS\\n{{services}}\\n\\n3. USER RESPONSIBILITIES\\n{{responsibilities}}\\n\\n4. FEES, LIABILITY AND TERMINATION\\n{{fees_liability}}\\n\\n5. GOVERNING LAW AND CONTACT\\n{{governing_law}}" },
      policy: { title: "OneCore Company Policy", body: "POLICY STATEMENT\\n\\nPolicy owner: {{owner}}\\nVersion: {{version}}\\nEffective date: {{effective_date}}\\nReview date: {{review_date}}\\n\\n1. PURPOSE\\n{{purpose}}\\n\\n2. SCOPE\\n{{scope}}\\n\\n3. POLICY REQUIREMENTS\\n{{requirements}}\\n\\n4. RESPONSIBILITIES AND COMPLIANCE\\n{{responsibilities}}\\n\\n5. REVIEW AND APPROVAL\\nApproved by: ____________________" },
      memo: { title: "OneCore Internal Memorandum", body: "MEMORANDUM\\n\\nTo: {{recipient}}\\nFrom: {{sender}}\\nDate: {{date}}\\nSubject: {{subject}}\\n\\nPURPOSE\\n{{purpose}}\\n\\nBACKGROUND\\n{{background}}\\n\\nACTION REQUIRED\\n{{actions}}\\n\\nDeadline: {{deadline}}\\nPrepared by: {{prepared_by}}" },
    };
    const selected = templates[kind] || templates.contract;
    update("documentKind", kind);
    update("documentTitle", selected.title);
    update("documentBody", selected.body);
  };
  const downloadDocument = () => {
    const html = `<!doctype html><html><head><meta charset="utf-8"><title>${escapeXml(draft.documentTitle)}</title><style>body{font:15px Arial,sans-serif;color:#172b4d;margin:60px;line-height:1.65}header{border-bottom:3px solid ${draft.primary};padding-bottom:18px;margin-bottom:36px}h1{color:${draft.primary}}pre{white-space:pre-wrap;font:inherit}</style></head><body><header><h1>${escapeXml(draft.logoName)} ${escapeXml(draft.tagline)}</h1></header><h2>${escapeXml(draft.documentTitle)}</h2><pre>${escapeXml(draft.documentBody)}</pre><footer>OneCore Solutions Ltd · Innovate · Collaborate · Deliver</footer></body></html>`;
    saveBlob("onecore-document-preview.html", html, "text/html");
  };
  return <section className="space-y-5 rounded-xl border bg-card p-5">
    <header><div className="flex items-center gap-2"><Palette className="size-5 text-primary"/><h2 className="font-semibold">OneCore Brand & Document Design Studio</h2></div><p className="mt-1 text-sm text-muted-foreground">Create logo concepts, official stamp artwork and document drafts. Save editable drafts in this browser or export artwork for approval.</p></header>
    <div className="grid gap-5 xl:grid-cols-2">
      <section className="space-y-3 rounded-lg border p-4"><h3 className="flex items-center gap-2 font-semibold"><Palette className="size-4"/> Logo designer</h3>
        <label className="block text-sm">Brand name<input value={draft.logoName} onChange={e=>update("logoName",e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        <label className="block text-sm">Tagline<input value={draft.tagline} onChange={e=>update("tagline",e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        <label className="block text-sm">Logo layout<select value={draft.logoStyle} onChange={e=>update("logoStyle",e.target.value as BrandDraft["logoStyle"])} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="round">Round mark</option><option value="square">Square mark</option><option value="wordmark">Wordmark only</option></select></label>
        <label className="flex items-center justify-between rounded-md border p-2 text-sm">Primary colour<input aria-label="Logo primary colour" type="color" value={draft.primary} onChange={e=>update("primary",e.target.value)}/></label>
        <div className="rounded-lg bg-slate-50 p-5" dangerouslySetInnerHTML={{ __html: logoSvg }} />
        <div className="flex flex-wrap gap-2"><Button variant="outline" onClick={()=>saveBlob("onecore-logo.svg",logoSvg)}><Download className="mr-2 size-4"/>Download SVG logo</Button><Button disabled={!canManage || publishing !== null} onClick={()=>publishArtwork("logo")}>{publishing === "logo" ? "Publishing…" : "Upload & publish logo"}</Button></div>
      </section>
      <section className="space-y-3 rounded-lg border p-4"><h3 className="flex items-center gap-2 font-semibold"><Stamp className="size-4"/> Official stamp designer</h3>
        <label className="block text-sm">Stamp heading<input value={draft.stampText} onChange={e=>update("stampText",e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        <label className="block text-sm">Reference number<input value={draft.stampNumber} onChange={e=>update("stampNumber",e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        <label className="flex items-center justify-between rounded-md border p-2 text-sm">Stamp ink colour<input aria-label="Stamp ink colour" type="color" value={draft.stampColor} onChange={e=>update("stampColor",e.target.value)}/></label>
        <div className="mx-auto aspect-square max-w-52" dangerouslySetInnerHTML={{ __html: stampSvg }}/>
        <div className="flex flex-wrap gap-2"><Button variant="outline" onClick={()=>saveBlob("onecore-official-stamp.svg",stampSvg)}><Download className="mr-2 size-4"/>Download stamp SVG</Button><Button disabled={!canManage || publishing !== null} onClick={()=>publishArtwork("stamp")}>{publishing === "stamp" ? "Publishing…" : "Upload & publish stamp"}</Button></div><p className="text-xs text-muted-foreground">Publishing uploads a PNG export of this design and updates the versioned public brand settings. Stamp artwork is not a digital signature.</p>
      </section>
    </div>
    <section className="space-y-3 rounded-lg border p-4"><h3 className="flex items-center gap-2 font-semibold"><FileText className="size-4"/> Document designer & preview</h3>
      <label className="block text-sm">Document template<select value={draft.documentKind} onChange={e=>applyDocumentTemplate(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="contract">Contracts</option><option value="agreement">Agreements</option><option value="terms">Terms &amp; Conditions</option><option value="policy">Company Policies</option><option value="memo">Internal Memoranda</option></select></label>\n      <label className="block text-sm">Document title<input value={draft.documentTitle} onChange={e=>update("documentTitle",e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
      <label className="block text-sm">Document content<textarea rows={7} value={draft.documentBody} onChange={e=>update("documentBody",e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3"/></label>
      <div className="grid gap-3 md:grid-cols-2"><label className="block text-sm">Company address<input value={draft.companyAddress} onChange={e=>update("companyAddress",e.target.value)} placeholder="Enter registered company address" className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><label className="block text-sm">Company phone number<input value={draft.companyPhone} onChange={e=>update("companyPhone",e.target.value)} placeholder="Enter official phone number" className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><label className="block text-sm">Authorised signatory name<input value={draft.signatoryName} onChange={e=>update("signatoryName",e.target.value)} placeholder="Name of authorised signatory" className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label><label className="block text-sm">Signatory title<input value={draft.signatoryTitle} onChange={e=>update("signatoryTitle",e.target.value)} placeholder="e.g. Chief Executive Officer" className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label></div>
      <div className="rounded-lg border p-4 space-y-3"><h4 className="font-semibold">CEO signature asset</h4><p className="text-xs text-muted-foreground">Upload only a signature image supplied or explicitly authorised by the CEO. Saving here creates a local draft, not a legally verified e-signature.</p><label className="block text-sm">CEO-provided signature image<input type="file" accept="image/*" onChange={e=>uploadCeoSignature(e.target.files?.[0])} className="mt-1 block w-full text-sm"/></label>{draft.signatureImageDataUrl ? <img src={draft.signatureImageDataUrl} alt="CEO signature draft preview" className="max-h-20 max-w-64 object-contain"/> : <p className="text-sm italic text-muted-foreground">No CEO signature image uploaded. The document will show a signature line.</p>}</div>\n      <div className="rounded-lg border bg-white p-6 text-slate-800"><div className="border-b-2 pb-3" style={{borderColor:draft.primary}}><strong className="text-xl" style={{color:draft.primary}}>{draft.logoName}</strong><p className="text-xs text-slate-500">{draft.tagline}</p></div><h4 className="mt-6 text-lg font-semibold">{draft.documentTitle}</h4><pre className="mt-3 whitespace-pre-wrap font-sans text-sm leading-7">{draft.documentBody}</pre><div className="mt-8 grid gap-6 border-t pt-5 sm:grid-cols-2"><div><p className="font-semibold">Authorised signature</p>{draft.signatureImageDataUrl ? <img src={draft.signatureImageDataUrl} alt="CEO signature pending approval" className="mt-2 max-h-16 max-w-56 object-contain"/> : <div className="mt-8 border-b border-slate-500"/>}<p className="mt-2 text-sm">{draft.signatoryName || "Name pending"}</p><p className="text-xs">{draft.signatoryTitle || "Title pending"}</p><p className="text-xs">Date: {new Date().toLocaleDateString()}</p></div><div className="rounded border-2 border-dashed p-4 text-center text-sm" style={{borderColor:draft.stampColor,color:draft.stampColor}}><strong>{draft.stampText} · {draft.stampNumber}</strong><p>OneCore Solutions Ltd</p><p>{draft.companyAddress || "Company address pending"}</p><p>{draft.companyPhone || "Company phone pending"}</p><p>{new Date().toLocaleDateString()}</p><small>DRAFT STAMP — NOT APPROVED</small></div></div><p className="mt-4 text-xs font-semibold text-amber-700">DRAFT — AWAITING AUTHORISED SIGNATURE AND APPROVAL</p><p className="mt-3 border-t pt-3 text-xs text-slate-500">OneCore Solutions Ltd · Innovate · Collaborate · Deliver</p></div>
      <Button variant="outline" onClick={downloadDocument}><Download className="mr-2 size-4"/>Export document preview</Button>
    </section>
    <div className="flex flex-wrap items-center gap-3 border-t pt-4"><Button onClick={save}><Save className="mr-2 size-4"/>Save design drafts</Button><span className="text-xs text-muted-foreground">{saved ? "Saved locally in this browser." : "Unsaved changes."} These design drafts are not yet registered as approved company assets.</span></div>
  </section>;
}
