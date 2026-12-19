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
  active: boolean;
  activated_by_user_id: number | null;
  activated_at: string | null;
  deactivated_at: string | null;
  activation_key_id: string | null;
};

export function SuperadminDocumentsPanel({ canManageDocuments = false, canManageSignature = false, canViewSignature = false, canActivateSignature = false, canSignDocuments = false }: { canManageDocuments?: boolean; canManageSignature?: boolean; canViewSignature?: boolean; canActivateSignature?: boolean; canSignDocuments?: boolean }) {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [signerName, setSignerName] = useState("");
  const [signerTitle, setSignerTitle] = useState("Chief Executive Officer");
  const [authorizationReference, setAuthorizationReference] = useState("");
  const [authorizationConfirmed, setAuthorizationConfirmed] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [activationReason, setActivationReason] = useState("CEO confirms authority under the recorded board or company authorisation");
  const [activationConfirmed, setActivationConfirmed] = useState(false);
  const [activating, setActivating] = useState(false);
  const signature = useQuery({
    queryKey: ["superadmin-company-signature"],
    queryFn: () => apiRequest<SignatureRecord | null>("/api/v1/admin/legal-documents/company-signature"),
    enabled: canViewSignature || canManageSignature,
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
      toast.success("CEO signature asset saved as pending activation. The CEO must activate it before signing or publication.");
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

  async function activateSignature() {
    if (!activationConfirmed || !activationReason.trim()) {
      toast.error("The CEO must confirm the written authority and provide an activation reason.");
      return;
    }
    setActivating(true);
    try {
      await apiRequest("/api/v1/admin/legal-documents/company-signature/activate", {
        method: "POST", body: { reason: activationReason.trim(), confirm_authority: true },
      });
      toast.success("CEO signature activated. The Ed25519 signing key is now ready for signed document versions.");
      setActivationConfirmed(false);
      await queryClient.invalidateQueries({ queryKey: ["superadmin-company-signature"] });
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setActivating(false);
    }
  }

  async function revokeSignature() {
    if (!window.confirm("Revoke the active CEO signature? New document signing will stop immediately.")) return;
    setActivating(true);
    try {
      await apiRequest("/api/v1/admin/legal-documents/company-signature/revoke", {
        method: "POST", body: { reason: "CEO revoked active company signature" },
      });
      toast.success("CEO signature revoked. New document signing is blocked.");
      await queryClient.invalidateQueries({ queryKey: ["superadmin-company-signature"] });
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setActivating(false);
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

      <LegalDocumentsManager enabled={canManageDocuments} canSignDocuments={canSignDocuments} />

      {(canViewSignature || canManageSignature || canActivateSignature) && (
        <section className="space-y-4 rounded-xl border bg-card p-5">
          <div className="flex items-center gap-2"><ShieldCheck className="size-5 text-primary" /><h3 className="text-lg font-semibold">Official CEO signature</h3></div>
          <p className="text-sm text-muted-foreground">The Superadmin uploads the authorised signature artwork. Only the CEO can activate it from an MFA-verified session. Activation creates and rotates a versioned Ed25519 key whose private bytes are encrypted at rest. Publishing remains blocked until the exact document version has a verifiable detached signature.</p>
          {signature.isPending ? <p className="text-sm text-muted-foreground">Checking signature configuration…</p> :
            signature.isError ? <p role="alert" className="text-sm text-destructive">{describeApiError(signature.error)}</p> :
            signature.data ? (
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-4 text-sm">
                <p className="font-semibold">Signature asset · Version {signature.data.version} · {signature.data.active ? "Active" : "Pending activation / revoked"}</p>
                <p className="mt-1 text-muted-foreground">{signature.data.signer_name} · {signature.data.signer_title}</p>
                <p className="mt-1 text-xs text-muted-foreground">File: {signature.data.filename} · Saved: {new Date(signature.data.created_at).toLocaleString()}</p>
                <p className="mt-1 break-all font-mono text-[11px] text-muted-foreground">Asset SHA-256: {signature.data.sha256}</p>
                {signature.data.activated_at && <p className="mt-1 text-xs text-emerald-700">Activated {new Date(signature.data.activated_at).toLocaleString()} · Key {signature.data.activation_key_id}</p>}
                {signature.data.deactivated_at && <p className="mt-1 text-xs text-destructive">Revoked {new Date(signature.data.deactivated_at).toLocaleString()}</p>}
              </div>
            ) : (
              <p className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-sm">No CEO signature has been uploaded. Official document publishing will remain blocked until an authorised signature is configured.</p>
            )}
          {canActivateSignature && signature.data && !signature.data.active && (
            <div className="space-y-3 rounded-lg border border-amber-500/30 p-4">
              <p className="text-sm font-semibold">CEO activation — MFA required</p>
              <label className="grid gap-1 text-sm">Activation reason
                <input value={activationReason} onChange={event=>setActivationReason(event.target.value)} minLength={8} maxLength={500} className="h-10 rounded-lg border bg-background px-3"/>
              </label>
              <label className="flex items-start gap-2 text-sm">
                <input type="checkbox" checked={activationConfirmed} onChange={event=>setActivationConfirmed(event.target.checked)} className="mt-1 size-4"/>
                <span>I am the CEO, I have reviewed the uploaded signature and confirm the referenced written authority. I understand activation enables cryptographic signing of official document versions.</span>
              </label>
              <Button type="button" disabled={activating || !activationConfirmed} onClick={()=>void activateSignature()}>{activating?"Activating…":"Activate CEO signature"}</Button>
            </div>
          )}
          {canActivateSignature && signature.data?.active && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-emerald-500/30 p-4">
              <p className="text-sm text-emerald-700">The CEO signature is active. Every new signing action still requires a fresh MFA-verified CEO session.</p>
              <Button type="button" variant="destructive" disabled={activating} onClick={()=>void revokeSignature()}>Revoke signature</Button>
            </div>
          )}
          {canManageSignature && <form onSubmit={uploadSignature} className="grid gap-3 md:grid-cols-2">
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
            <div className="md:col-span-2"><Button type="submit" disabled={uploading || !file || !authorizationConfirmed}><UploadCloud className="mr-2 size-4"/>{uploading?"Saving signature…": "Save signature for CEO activation"}</Button></div>
          </form>}
        </section>
      )}
      <p className="border-t pt-4 text-xs text-muted-foreground">Internal documents must be handled according to their classification. Never add passwords, API keys, private keys, access tokens, patient/student records or other sensitive personal data to downloadable plans.</p>
    </div>
  );
}
