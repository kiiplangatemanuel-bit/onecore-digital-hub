import { useEffect, useMemo, useState } from "react";
import { Download, FileText, Palette, Save, Stamp } from "lucide-react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";

type BrandDraft = { documentKind: string; logoName: string; tagline: string; primary: string; accent: string; logoStyle: "round" | "square" | "wordmark"; stampText: string; stampNumber: string; stampColor: string; documentTitle: string; documentBody: string };
const KEY = "onecore.superadmin.design-studio.v1";
const defaults: BrandDraft = { documentKind: "contract", logoName: "OneCore", tagline: "Digital Hub", primary: "#0757d8", accent: "#14a7ff", logoStyle: "round", stampText: "OFFICIAL", stampNumber: "OC-001", stampColor: "#0757d8", documentTitle: "Official OneCore Document", documentBody: "This document is issued by OneCore Solutions Ltd.\n\nPurpose:\n\nPrepared by:\n\nDate:" };
const escapeXml = (value: string) => value.replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[char] || char);
function saveBlob(name: string, content: string, type = "image/svg+xml") { const url = URL.createObjectURL(new Blob([content], { type })); const anchor = document.createElement("a"); anchor.href = url; anchor.download = name; anchor.click(); URL.revokeObjectURL(url); }
export function OneCoreDesignStudio() {
  const [draft, setDraft] = useState<BrandDraft>(defaults);
  const [saved, setSaved] = useState(false);
  useEffect(() => { try { const raw = localStorage.getItem(KEY); if (raw) setDraft({ ...defaults, ...JSON.parse(raw) as Partial<BrandDraft> }); } catch { /* ignore invalid local draft */ } }, []);
  const logoSvg = useMemo(() => {
    const shape = draft.logoStyle === "round" ? '<circle cx="34" cy="34" r="29" />' : '<rect x="5" y="5" width="58" height="58" rx="12" />';
    const mark = draft.logoStyle === "wordmark" ? "" : shape;
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 90"><g fill="${draft.primary}">${mark}<text x="34" y="48" text-anchor="middle" font-family="Arial" font-size="42" font-weight="700" fill="#fff" ${draft.logoStyle === "wordmark" ? 'display="none"' : ""}>1</text></g><text x="82" y="42" font-family="Arial" font-size="34" font-weight="700" fill="${draft.primary}">${escapeXml(draft.logoName)}</text><text x="84" y="68" font-family="Arial" font-size="18" fill="#334155">${escapeXml(draft.tagline)}</text></svg>`;
  }, [draft.logoName, draft.tagline, draft.primary, draft.logoStyle]);
  const stampSvg = useMemo(() => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 240"><circle cx="120" cy="120" r="104" fill="none" stroke="${draft.stampColor}" stroke-width="7"/><circle cx="120" cy="120" r="88" fill="none" stroke="${draft.stampColor}" stroke-width="2"/><text x="120" y="100" text-anchor="middle" font-family="Arial" font-size="21" font-weight="700" fill="${draft.stampColor}">${escapeXml(draft.stampText.toUpperCase())}</text><text x="120" y="135" text-anchor="middle" font-family="Arial" font-size="15" fill="${draft.stampColor}">ONECORE SOLUTIONS</text><text x="120" y="163" text-anchor="middle" font-family="Arial" font-size="13" fill="${draft.stampColor}">${escapeXml(draft.stampNumber)}</text></svg>`, [draft.stampText, draft.stampNumber, draft.stampColor]);
  const update = <K extends keyof BrandDraft>(key: K, value: BrandDraft[K]) => { setDraft(current => ({ ...current, [key]: value })); setSaved(false); };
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
        <Button variant="outline" onClick={()=>saveBlob("onecore-logo.svg",logoSvg)}><Download className="mr-2 size-4"/>Download SVG logo</Button>
      </section>
      <section className="space-y-3 rounded-lg border p-4"><h3 className="flex items-center gap-2 font-semibold"><Stamp className="size-4"/> Official stamp designer</h3>
        <label className="block text-sm">Stamp heading<input value={draft.stampText} onChange={e=>update("stampText",e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        <label className="block text-sm">Reference number<input value={draft.stampNumber} onChange={e=>update("stampNumber",e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
        <label className="flex items-center justify-between rounded-md border p-2 text-sm">Stamp ink colour<input aria-label="Stamp ink colour" type="color" value={draft.stampColor} onChange={e=>update("stampColor",e.target.value)}/></label>
        <div className="mx-auto aspect-square max-w-52" dangerouslySetInnerHTML={{ __html: stampSvg }}/>
        <Button variant="outline" onClick={()=>saveBlob("onecore-official-stamp.svg",stampSvg)}><Download className="mr-2 size-4"/>Download stamp SVG</Button>
      </section>
    </div>
    <section className="space-y-3 rounded-lg border p-4"><h3 className="flex items-center gap-2 font-semibold"><FileText className="size-4"/> Document designer & preview</h3>
      <label className="block text-sm">Document template<select value={draft.documentKind} onChange={e=>applyDocumentTemplate(e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"><option value="contract">Contracts</option><option value="agreement">Agreements</option><option value="terms">Terms &amp; Conditions</option><option value="policy">Company Policies</option><option value="memo">Internal Memoranda</option></select></label>\n      <label className="block text-sm">Document title<input value={draft.documentTitle} onChange={e=>update("documentTitle",e.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3"/></label>
      <label className="block text-sm">Document content<textarea rows={7} value={draft.documentBody} onChange={e=>update("documentBody",e.target.value)} className="mt-1 w-full rounded-md border bg-background p-3"/></label>
      <div className="rounded-lg border bg-white p-6 text-slate-800"><div className="border-b-2 pb-3" style={{borderColor:draft.primary}}><strong className="text-xl" style={{color:draft.primary}}>{draft.logoName}</strong><p className="text-xs text-slate-500">{draft.tagline}</p></div><h4 className="mt-6 text-lg font-semibold">{draft.documentTitle}</h4><pre className="mt-3 whitespace-pre-wrap font-sans text-sm leading-7">{draft.documentBody}</pre><p className="mt-8 border-t pt-3 text-xs text-slate-500">OneCore Solutions Ltd · Innovate · Collaborate · Deliver</p></div>
      <Button variant="outline" onClick={downloadDocument}><Download className="mr-2 size-4"/>Export document preview</Button>
    </section>
    <div className="flex flex-wrap items-center gap-3 border-t pt-4"><Button onClick={save}><Save className="mr-2 size-4"/>Save design drafts</Button><span className="text-xs text-muted-foreground">{saved ? "Saved locally in this browser." : "Unsaved changes."} These design drafts are not yet registered as approved company assets.</span></div>
  </section>;
}
