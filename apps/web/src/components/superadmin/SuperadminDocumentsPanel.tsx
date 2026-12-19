import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, ShieldCheck, UploadCloud } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError } from "@/lib/api";
import { toast } from "sonner";
import { LegalDocumentsManager } from "@/components/superadmin/LegalDocumentsManager";

const documents = [
  {
    title: "OneCore Master Product, Integration & Deployment Plan",
    description: "The company-wide operating plan covering reusable product frontends and backends, the product portfolio, external integrations, client onboarding, Superadmin, environments, security, quality gates, deployment, support and roadmap.",
    filename: "ONECORE_MASTER_PRODUCT_AND_DEPLOYMENT_PLAN.md",
    category: "Company master plan",
    version: "1.0",
    href: "/documents/ONECORE_MASTER_PRODUCT_AND_DEPLOYMENT_PLAN.md",
  },
];

type SignatureRecord = {
  version: number;
  filename: string;
  content_type: string;
  sha256: string;
  signer_name: string;
  signer_title: string;
  authorization_reference: string;
  created_at: string;
};

export function SuperadminDocumentsPanel({ canManageDocuments = false, canManageSignature = false }: { canManageDocuments?: boolean; canManageSignature?: boolean }) {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [signerName, setSignerName] = useState("");
  const [signerTitle, setSignerTitle] = useState("Chief Executive Officer");
  const [authorizationReference, setAuthorizationReference] = useState("");
  const [authorizationConfirmed, setAuthorizationConfirmed] = useState(false);
  const [uploading, setUploading] = useState(false);
  const signature = useQuery({
    queryKey: ["superadmin-company-signature"],
    queryFn: () => apiRequest<SignatureRecord | null>("/api/v1/admin/legal-documents/company-signature"),
    enabled: canManageSignature,
    retry: false,
  });

  async function uploadSignature(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || !signerName.trim() || !authorizationReference.trim() || !authorizationConfirmed) {
      toast.error("Provide the CEO signature PNG, signer details and written authorisation confirmation.");
      return;
    }
    if (file.type !== "image/png" || file.size > 2 * 1024 * 1024) {
      toast.error("Use a PNG image no larger than 2 MB.");
      return;
    }
    const body = new FormData();
    body.append("file", file);
    body.append("signer_name", signerName.trim());
    body.append("signer_title", signerTitle.trim());
    body.append("authorization_reference", authorizationReference.trim());
    body.append("authorization_confirmed", "true");
    setUploading(true);
    try {
      await apiRequest<SignatureRecord>("/api/v1/admin/legal-documents/company-signature", {
        method: "POST",
        body,
      });
      toast.success("Authorised CEO signature saved. New official document publications will use this signature.");
      setFile(null);
      setAuthorizationReference("");
      setAuthorizationConfirmed(false);
      await queryClient.invalidateQueries({ queryKey: ["superadmin-company-signature"] });
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-6">
      <header className="rounded-xl border bg-card p-5">
        <div className="flex items-start gap-3">
          <span className="grid size-11 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary"><FileText className="size-5" /></span>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-primary">OneCore internal knowledge library</p>
            <h2 className="mt-1 text-xl font-semibold">Documents & Master Plans</h2>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">Download controlled company reference documents for product engineering, integrations, client implementation and deployment. These documents describe the target operating model; check each product's release status and evidence before representing a capability as live.</p>
          </div>
        </div>
      </header>

      <section className="space-y-3">
        <div className="flex items-center gap-2"><ShieldCheck className="size-5 text-primary" /><h3 className="text-lg font-semibold">Company documents</h3></div>
        {documents.map((document) => (
          <article key={document.filename} className="flex flex-col gap-4 rounded-xl border bg-card p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex min-w-0 items-start gap-3">
              <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-muted"><FileText className="size-5" /></span>
              <div className="min-w-0">
                <h4 className="font-semibold">{document.title}</h4>
                <p className="mt-1 text-xs leading-5 text-muted-foreground">{document.description}</p>
                <p className="mt-2 text-[11px] text-muted-foreground">{document.category} · Version {document.version} · Markdown document</p>
              </div>
            </div>
            <a href={document.href} download={document.filename} className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:opacity-90">
              <Download className="size-4" /> Download document
            </a>
          </article>
        ))}
      </section>

      <LegalDocumentsManager enabled={canManageDocuments} />

      {canManageSignature && (
        <section className="space-y-4 rounded-xl border bg-card p-5">
          <div className="flex items-center gap-2"><ShieldCheck className="size-5 text-primary" /><h3 className="text-lg font-semibold">Official CEO signature</h3></div>
          <p className="text-sm text-muted-foreground">Upload the real, authorised CEO signature. It is stored in private object storage; its version and SHA-256 digest are recorded in the platform audit trail. New official legal-document publications capture the current signature version and company stamp. Existing published versions remain unchanged.</p>
          {signature.isPending ? <p className="text-sm text-muted-foreground">Checking signature configuration…</p> :
            signature.isError ? <p role="alert" className="text-sm text-destructive">{describeApiError(signature.error)}</p> :
            signature.data ? (
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4 text-sm">
                <p className="font-semibold">Signature configured · Version {signature.data.version}</p>
                <p className="mt-1 text-muted-foreground">{signature.data.signer_name} · {signature.data.signer_title}</p>
                <p className="mt-1 text-xs text-muted-foreground">File: {signature.data.filename} · Saved: {new Date(signature.data.created_at).toLocaleString()}</p>
                <p className="mt-1 break-all font-mono text-[11px] text-muted-foreground">SHA-256: {signature.data.sha256}</p>
              </div>
            ) : (
              <p className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-sm">No CEO signature has been uploaded. Official document publishing will remain blocked until an authorised signature is configured.</p>
            )}
          <form onSubmit={uploadSignature} className="grid gap-3 md:grid-cols-2">
            <label className="grid gap-1 text-sm font-medium">CEO signature image (PNG, maximum 2 MB)
              <input type="file" accept="image/png,.png" onChange={event=>setFile(event.target.files?.[0]??null)} required className="min-w-0 rounded-lg border bg-background p-2 text-sm"/>
            </label>
            <label className="grid gap-1 text-sm font-medium">Signer full name
              <input value={signerName} onChange={event=>setSignerName(event.target.value)} minLength={2} maxLength={180} required className="h-10 rounded-lg border bg-background px-3"/>
            </label>
            <label className="grid gap-1 text-sm font-medium">Signer title
              <input value={signerTitle} onChange={event=>setSignerTitle(event.target.value)} minLength={2} maxLength={120} required className="h-10 rounded-lg border bg-background px-3"/>
            </label>
            <label className="grid gap-1 text-sm font-medium">Written authorisation reference
              <input value={authorizationReference} onChange={event=>setAuthorizationReference(event.target.value)} minLength={3} maxLength={180} required placeholder="Board resolution / signed authorisation reference" className="h-10 rounded-lg border bg-background px-3"/>
            </label>
            <label className="flex items-start gap-2 text-sm md:col-span-2">
              <input type="checkbox" checked={authorizationConfirmed} onChange={event=>setAuthorizationConfirmed(event.target.checked)} className="mt-1 size-4"/>
              <span>I confirm that written authorisation exists to use this CEO signature on OneCore's official documents.</span>
            </label>
            <div className="md:col-span-2"><Button type="submit" disabled={uploading || !file || !authorizationConfirmed}><UploadCloud className="mr-2 size-4"/>{uploading?"Saving signature…": "Save authorised CEO signature"}</Button></div>
          </form>
        </section>
      )}
      <p className="border-t pt-4 text-xs text-muted-foreground">Internal documents must be handled according to their classification. Never add passwords, API keys, private keys, access tokens, patient/student records or other sensitive personal data to downloadable plans.</p>
    </div>
  );
}
