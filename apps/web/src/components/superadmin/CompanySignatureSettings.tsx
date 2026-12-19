import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Eye, FileImage, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiDownloadAsset, apiRequest, apiUpload, describeApiError } from "@/lib/api";
import { toast } from "sonner";

type SignatureInfo = {
  version: number;
  filename: string;
  content_type: string;
  sha256: string;
  signer_name: string;
  signer_title: string;
  authorization_reference: string;
  created_at: string;
};

export function CompanySignatureSettings() {
  const client = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [signerName, setSignerName] = useState("");
  const [signerTitle, setSignerTitle] = useState("Chief Executive Officer");
  const [authorizationReference, setAuthorizationReference] = useState("");
  const [authorizationConfirmed, setAuthorizationConfirmed] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const signature = useQuery({
    queryKey: ["onecore-company-ceo-signature"],
    queryFn: () => apiRequest<SignatureInfo | null>("/admin/legal-documents/company-signature"),
    retry: false,
  });

  useEffect(() => () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
  }, [previewUrl]);

  const upload = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Choose a PNG signature image first.");
      const data = new FormData();
      data.append("file", file);
      data.append("signer_name", signerName.trim());
      data.append("signer_title", signerTitle.trim());
      data.append("authorization_reference", authorizationReference.trim());
      data.append("authorization_confirmed", String(authorizationConfirmed));
      return apiUpload<SignatureInfo>("/admin/legal-documents/company-signature", data);
    },
    onSuccess: async (saved) => {
      toast.success(`CEO signature saved as version ${saved.version}`);
      setFile(null);
      setAuthorizationConfirmed(false);
      await client.invalidateQueries({ queryKey: ["onecore-company-ceo-signature"] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });

  async function showPreview() {
    try {
      const blob = await apiDownloadAsset("/admin/legal-documents/company-signature/preview");
      setPreviewUrl(URL.createObjectURL(blob));
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }

  return (
    <section className="space-y-4 rounded-xl border bg-card p-5">
      <div className="flex items-center gap-2">
        <FileImage className="size-5 text-primary" />
        <div>
          <h3 className="font-semibold">Official CEO signature</h3>
          <p className="text-sm text-muted-foreground">Root Superadmin only · private storage · versioned and audited</p>
        </div>
      </div>

      {signature.isPending ? (
        <p className="text-sm text-muted-foreground">Checking signature configuration…</p>
      ) : signature.isError ? (
        <p role="alert" className="text-sm text-destructive">{describeApiError(signature.error)}</p>
      ) : signature.data ? (
        <div className="rounded-lg border p-3 text-sm">
          <p className="font-medium">Current signature · version {signature.data.version}</p>
          <p className="mt-1 text-muted-foreground">{signature.data.signer_name} · {signature.data.signer_title}</p>
          <p className="text-xs text-muted-foreground">Authorisation: {signature.data.authorization_reference}</p>
          <p className="text-xs text-muted-foreground">SHA-256: {signature.data.sha256}</p>
          <Button type="button" size="sm" variant="outline" className="mt-3" onClick={() => void showPreview()}>
            <Eye className="mr-2 size-4" /> Preview stored signature
          </Button>
          {previewUrl && <img src={previewUrl} alt="Private CEO signature preview" className="mt-3 max-h-24 max-w-full rounded border bg-white p-2" />}
        </div>
      ) : (
        <p className="rounded-lg border border-dashed p-3 text-sm text-muted-foreground">No CEO signature is configured. Publishing official stamped documents remains blocked until an authorised signature is uploaded.</p>
      )}

      <form className="grid gap-3 md:grid-cols-2" onSubmit={(event) => { event.preventDefault(); upload.mutate(); }}>
        <label className="text-sm font-medium">
          Signer full name
          <input required minLength={2} maxLength={180} value={signerName} onChange={(event) => setSignerName(event.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" />
        </label>
        <label className="text-sm font-medium">
          Signer title
          <input required minLength={2} maxLength={120} value={signerTitle} onChange={(event) => setSignerTitle(event.target.value)} className="mt-1 h-10 w-full rounded-md border bg-background px-3" />
        </label>
        <label className="text-sm font-medium md:col-span-2">
          Written authorisation reference
          <input required minLength={3} maxLength={180} value={authorizationReference} onChange={(event) => setAuthorizationReference(event.target.value)} placeholder="Board resolution / signed authority reference" className="mt-1 h-10 w-full rounded-md border bg-background px-3" />
        </label>
        <label className="text-sm font-medium md:col-span-2">
          Signature image (PNG, maximum 2 MB)
          <input required type="file" accept="image/png,.png" onChange={(event) => setFile(event.target.files?.[0] ?? null)} className="mt-1 block w-full text-sm file:mr-3 file:rounded-md file:border file:bg-muted file:px-3 file:py-2" />
        </label>
        <label className="flex items-start gap-2 text-sm md:col-span-2">
          <input type="checkbox" checked={authorizationConfirmed} onChange={(event) => setAuthorizationConfirmed(event.target.checked)} className="mt-1" />
          I confirm that written standing authorisation exists to use this CEO signature on official OneCore documents.
        </label>
        <div className="md:col-span-2">
          <Button type="submit" disabled={upload.isPending || !file || signerName.trim().length < 2 || authorizationReference.trim().length < 3 || !authorizationConfirmed}>
            <Upload className="mr-2 size-4" /> {upload.isPending ? "Uploading…" : "Upload authorised signature"}
          </Button>
        </div>
      </form>
      <p className="text-xs text-muted-foreground">Each upload creates a new immutable signature version. The image is kept in private object storage and is only used in official PDF stamps.</p>
    </section>
  );
}
