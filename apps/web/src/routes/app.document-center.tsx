import { useEffect, useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, FilePlus2, ShieldCheck, Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import {
  apiRequest,
  apiUpload,
  describeApiError,
  getAccessToken,
  getActiveOrganizationId,
  getActiveBranchId,
  getApiBaseUrl,
} from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type Template = {
  id: number;
  template_key: string;
  version: number;
  name: string;
  category: string;
  description: string;
  body: string;
  placeholders: string[];
  status: string;
  approval_workflow_id?: number | null;
};
type DocumentRecord = {
  id: number;
  document_key: string;
  version: number;
  template_id: number;
  title: string;
  category: string;
  status: string;
  values: Record<string, string | number | boolean>;
  approval_workflow_id?: number | null;
  signed_file_id?: number | null;
  signer_name?: string | null;
  signed_at?: string | null;
  recipient_assignment?: {
    recipient_user_id: number;
    status: string;
    assigned_at: string;
    due_at?: string | null;
    viewed_at?: string | null;
    acknowledged_at?: string | null;
  } | null;
  contract_terms?: {
    start_date?: string | null;
    end_date?: string | null;
    renewal_terms?: string;
    notice_period_days?: number;
  } | null;
  acknowledgement?: {
    recipient_user_id: number;
    recipient_name: string;
    accepted_at: string;
    document_version: number;
    content_hash: string;
  } | null;
};
type ContractRecipient = { id: number; full_name: string; email: string; role: string };
type WorkflowDefinition = {
  id: number;
  name: string;
  module_keys: string[];
  status: string;
  maker_checker: boolean;
};
type DocumentDelivery = {
  id: number;
  recipient_user_id: number;
  status: string;
  attempts: number;
  next_attempt_at?: string | null;
  provider_message_id?: string | null;
  provider_delivery_status?: string;
  delivered_at?: string | null;
  last_error?: string;
  created_at?: string | null;
  updated_at?: string | null;
};
const CATEGORIES = [
  ["employment_contract", "Employment contract"],
  ["offer_letter", "Offer / appointment letter"],
  ["nda", "Confidentiality / NDA"],
  ["service_agreement", "Service agreement"],
  ["partnership_agreement", "Partnership agreement"],
  ["supplier_agreement", "Supplier agreement"],
  ["customer_agreement", "Customer agreement"],
  ["leave_approval", "Leave approval"],
  ["warning_letter", "Warning letter"],
  ["termination_letter", "Termination letter"],
  ["clearance_form", "Employee clearance"],
  ["policy", "Company policy"],
  ["procedure", "Standard operating procedure"],
  ["invoice", "Invoice"],
  ["receipt", "Receipt"],
  ["credit_note", "Credit note"],
  ["payment_voucher", "Payment voucher"],
  ["purchase_order", "Purchase order"],
  ["goods_receipt", "Goods receipt"],
  ["official_letter", "Official letter"],
  ["meeting_minutes", "Meeting minutes"],
  ["privacy_notice", "Privacy notice"],
  ["terms_and_conditions", "Terms and conditions"],
  ["data_processing_agreement", "Data processing agreement"],
  ["other", "Other"],
] as const;

export const Route = createFileRoute("/app/document-center")({
  head: () =>
    pageHead({
      title: "Document Centre",
      description: "Manage company templates, official documents and signed records.",
      path: "/app/document-center",
      noindex: true,
    }),
  component: DocumentCentre,
});

function DocumentCentre() {
  const token = getAccessToken();
  const orgId = getActiveOrganizationId();
  const client = useQueryClient();
  const [templateName, setTemplateName] = useState("");
  const [editingTemplateId, setEditingTemplateId] = useState<number | null>(null);
  const [category, setCategory] = useState("employment_contract");
  const [description, setDescription] = useState("");
  const [templateBody, setTemplateBody] = useState(
    "EMPLOYMENT AGREEMENT\n\nThis agreement is made between {{ employer_name }} and {{ employee_name }}.\n\nPosition: {{ job_title }}\nStart date: {{ start_date }}\nWork location: {{ work_location }}\nSalary: {{ salary }}\n\nTerms and conditions:\n{{ terms }}\n\nEmployer signature: ____________________\nEmployee signature: ____________________",
  );
  const [selectedTemplate, setSelectedTemplate] = useState("");
  const [documentTitle, setDocumentTitle] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [workflowId, setWorkflowId] = useState("");
  const [selectedDocument, setSelectedDocument] = useState<number | null>(null);
  const [selectedDeliveryDocument, setSelectedDeliveryDocument] = useState<number | null>(null);
  const [assigningDocument, setAssigningDocument] = useState<number | null>(null);
  const [recipientUserId, setRecipientUserId] = useState("");
  const [contractStartDate, setContractStartDate] = useState("");
  const [contractEndDate, setContractEndDate] = useState("");
  const [contractDueAt, setContractDueAt] = useState("");
  const [renewalTerms, setRenewalTerms] = useState("");
  const [noticePeriodDays, setNoticePeriodDays] = useState("30");
  const [editingVersion, setEditingVersion] = useState<DocumentRecord | null>(null);
  const [versionTitle, setVersionTitle] = useState("");
  const [versionValues, setVersionValues] = useState<Record<string, string>>({});
  const [signerName, setSignerName] = useState("");
  const [signatureReference, setSignatureReference] = useState("");
  const [searchText, setSearchText] = useState("");
  const [filterCategory, setFilterCategory] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [createdFrom, setCreatedFrom] = useState("");
  const [createdTo, setCreatedTo] = useState("");
  const [currentBranchOnly, setCurrentBranchOnly] = useState(false);
  const [documentPage, setDocumentPage] = useState(1);
  const [selectedExportIds, setSelectedExportIds] = useState<number[]>([]);
  const [preview, setPreview] = useState<{ title: string; url: string } | null>(null);
  const templates = useQuery({
    queryKey: ["document-templates", orgId],
    queryFn: () => apiRequest<Template[]>("/workspace/documents/templates"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const recipients = useQuery({
    queryKey: ["document-recipients", orgId],
    queryFn: () => apiRequest<ContractRecipient[]>("/workspace/documents/recipients"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const myAssignments = useQuery({
    queryKey: ["my-document-assignments", orgId],
    queryFn: () => apiRequest<DocumentRecord[]>("/workspace/documents/my-assignments"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const documentSearchParams = new URLSearchParams({
    q: searchText,
    page: String(documentPage),
    page_size: "50",
  });
  if (filterCategory) documentSearchParams.set("category", filterCategory);
  if (filterStatus) documentSearchParams.set("status", filterStatus);
  if (createdFrom)
    documentSearchParams.set("created_from", new Date(createdFrom + "T00:00:00").toISOString());
  if (createdTo)
    documentSearchParams.set("created_to", new Date(createdTo + "T23:59:59").toISOString());
  const activeBranchId = getActiveBranchId();
  if (currentBranchOnly && activeBranchId) documentSearchParams.set("branch_id", activeBranchId);
  const documents = useQuery({
    queryKey: [
      "documents",
      orgId,
      searchText,
      filterCategory,
      filterStatus,
      createdFrom,
      createdTo,
      currentBranchOnly,
      documentPage,
    ],
    queryFn: () =>
      apiRequest<{
        items: DocumentRecord[];
        page: number;
        page_size: number;
        total: number;
        has_more: boolean;
      }>("/workspace/documents/search?" + documentSearchParams.toString()),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const workflows = useQuery({
    queryKey: ["document-workflows", orgId],
    queryFn: () => apiRequest<WorkflowDefinition[]>("/workflows/definitions"),
    enabled: !!token && !!orgId,
    retry: false,
  });
  const deliveries = useQuery({
    queryKey: ["document-deliveries", orgId, selectedDeliveryDocument],
    queryFn: () =>
      apiRequest<DocumentDelivery[]>(
        "/workspace/documents/" + selectedDeliveryDocument + "/deliveries",
      ),
    enabled: !!token && !!orgId && selectedDeliveryDocument !== null,
    retry: false,
  });
  const selected = templates.data?.find((item) => String(item.id) === selectedTemplate);
  const placeholders = useMemo(() => selected?.placeholders ?? [], [selected]);
  useEffect(() => {
    setValues(Object.fromEntries(placeholders.map((key) => [key, ""])));
  }, [selectedTemplate, placeholders.join("|")]);
  const approvalDefinitions =
    workflows.data?.filter(
      (item) =>
        item.status === "active" &&
        item.module_keys.includes("document_center") &&
        item.maker_checker,
    ) ?? [];
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["document-templates", orgId] });
    void client.invalidateQueries({ queryKey: ["documents", orgId] });
    void client.invalidateQueries({ queryKey: ["my-document-assignments", orgId] });
  };
  const createTemplate = useMutation({
    mutationFn: () =>
      apiRequest<Template>(
        editingTemplateId
          ? "/workspace/documents/templates/" + editingTemplateId + "/versions"
          : "/workspace/documents/templates",
        {
          method: "POST",
          body: {
            name: templateName.trim(),
            category,
            description: description.trim(),
            body: templateBody,
            placeholders: [
              ...new Set(
                Array.from(templateBody.matchAll(/{{\s*([a-zA-Z][a-zA-Z0-9_]*)\s*}}/g)).map(
                  (match) => match[1],
                ),
              ),
            ],
          },
        },
      ),
    onSuccess: () => {
      toast.success(
        editingTemplateId
          ? "New template version saved as a draft"
          : "Document template saved as a draft",
      );
      setTemplateName("");
      setEditingTemplateId(null);
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const submitTemplate = useMutation({
    mutationFn: (template: Template) =>
      apiRequest<Template>("/workspace/documents/templates/" + template.id + "/submit-review", {
        method: "POST",
        body: { workflow_definition_id: Number(workflowId) },
      }),
    onSuccess: () => {
      toast.success("Template submitted for independent review");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const publishTemplate = useMutation({
    mutationFn: (template: Template) =>
      apiRequest<Template>("/workspace/documents/templates/" + template.id + "/publish", {
        method: "POST",
      }),
    onSuccess: () => {
      toast.success("Template published");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const createDocument = useMutation({
    mutationFn: () =>
      apiRequest<DocumentRecord>("/workspace/documents", {
        method: "POST",
        body: { template_id: Number(selectedTemplate), title: documentTitle.trim(), values },
      }),
    onSuccess: () => {
      toast.success("Document draft created");
      setDocumentTitle("");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const createDocumentVersion = useMutation({
    mutationFn: () =>
      apiRequest<DocumentRecord>("/workspace/documents/" + editingVersion!.id + "/versions", {
        method: "POST",
        body: { title: versionTitle.trim(), values: versionValues },
      }),
    onSuccess: () => {
      toast.success("New document version saved as a draft");
      setEditingVersion(null);
      setVersionTitle("");
      setVersionValues({});
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const submitDocument = useMutation({
    mutationFn: (document: DocumentRecord) =>
      apiRequest<DocumentRecord>("/workspace/documents/" + document.id + "/submit-review", {
        method: "POST",
        body: { workflow_definition_id: Number(workflowId) },
      }),
    onSuccess: () => {
      toast.success("Document submitted for independent review");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const publishDocument = useMutation({
    mutationFn: (document: DocumentRecord) =>
      apiRequest<DocumentRecord>("/workspace/documents/" + document.id + "/publish", {
        method: "POST",
      }),
    onSuccess: () => {
      toast.success("Document published");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const uploadSigned = useMutation({
    mutationFn: (input: { document: DocumentRecord; file: File }) =>
      apiUpload<DocumentRecord>(
        "/workspace/documents/" + input.document.id + "/signed-file/upload",
        input.file,
        { signer_name: signerName.trim(), signature_reference: signatureReference.trim() },
      ),
    onSuccess: () => {
      toast.success("Signed PDF attached to the document record");
      setSelectedDocument(null);
      setSignerName("");
      setSignatureReference("");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const assignContract = useMutation({
    mutationFn: (document: DocumentRecord) =>
      apiRequest<DocumentRecord>("/workspace/documents/" + document.id + "/assign", {
        method: "POST",
        body: {
          recipient_user_id: Number(recipientUserId),
          due_at: contractDueAt ? new Date(contractDueAt).toISOString() : null,
          contract_start_date: contractStartDate || null,
          contract_end_date: contractEndDate || null,
          renewal_terms: renewalTerms,
          notice_period_days: Number(noticePeriodDays),
        },
      }),
    onSuccess: () => {
      toast.success("Contract assigned to the selected organisation member");
      setAssigningDocument(null);
      setRecipientUserId("");
      setContractStartDate("");
      setContractEndDate("");
      setContractDueAt("");
      setRenewalTerms("");
      refresh();
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const retryDocumentDelivery = useMutation({
    mutationFn: (input: { documentId: number; deliveryId: number }) =>
      apiRequest<{ id: number; status: string }>(
        "/workspace/documents/" + input.documentId + "/deliveries/" + input.deliveryId + "/retry",
        { method: "POST" },
      ),
    onSuccess: (_result, input) => {
      toast.success("Failed reminder queued for retry");
      void client.invalidateQueries({ queryKey: ["document-deliveries", orgId, input.documentId] });
    },
    onError: (e) => toast.error(describeApiError(e)),
  });
  const acknowledgeAssignment = async (document: DocumentRecord) => {
    await apiRequest<DocumentRecord>("/workspace/documents/" + document.id + "/acknowledge", {
      method: "POST",
      body: { accepted: true },
    });
    toast.success("Your acknowledgement has been recorded");
    refresh();
  };
  const downloadSignedPdf = async (document: DocumentRecord) => {
    const result = await apiRequest<{ url: string }>(
      "/workspace/documents/" + document.id + "/signed-file",
    );
    const response = await fetch(result.url, { cache: "no-store" });
    if (!response.ok) throw new Error("Signed PDF download failed");
    const url = URL.createObjectURL(await response.blob());
    const anchor = window.document.createElement("a");
    anchor.href = url;
    anchor.download = document.title.replace(/[^A-Za-z0-9_-]+/g, "-") + "-signed.pdf";
    anchor.click();
    URL.revokeObjectURL(url);
  };
  const fetchDocumentPdf = async (
    document: DocumentRecord,
    previewMode = false,
    purpose: "preview" | "print" = "preview",
  ) => {
    const base = getApiBaseUrl();
    if (!base) throw new Error("The API connection is not configured");
    const headers: Record<string, string> = { Accept: "application/pdf" };
    if (token) headers.Authorization = "Bearer " + token;
    if (orgId) headers["X-Organization-ID"] = orgId;
    const branchId = getActiveBranchId();
    if (branchId) headers["X-Branch-ID"] = branchId;
    const suffix = previewMode ? "/preview?purpose=" + purpose : "/download";
    const response = await fetch(base + "/api/v1/workspace/documents/" + document.id + suffix, {
      headers,
      cache: "no-store",
    });
    if (!response.ok)
      throw new Error(
        "PDF " + (previewMode ? "preview" : "download") + " failed (" + response.status + ")",
      );
    return await response.blob();
  };
  const openPreview = async (document: DocumentRecord) => {
    const blob = await fetchDocumentPdf(document, true);
    const url = URL.createObjectURL(blob);
    setPreview((current) => {
      if (current) URL.revokeObjectURL(current.url);
      return { title: document.title, url };
    });
  };
  const markAssignmentViewed = async (document: DocumentRecord) => {
    await apiRequest<DocumentRecord>("/workspace/documents/" + document.id + "/mark-viewed", {
      method: "POST",
    });
    await openPreview(document);
    refresh();
  };
  const printPdf = async (document: DocumentRecord) => {
    const blob = await fetchDocumentPdf(document, true, "print");
    const url = URL.createObjectURL(blob);
    const printWindow = window.open(url, "_blank");
    if (!printWindow) {
      URL.revokeObjectURL(url);
      throw new Error("Allow pop-ups to print this document");
    }
    printWindow.opener = null;
    window.setTimeout(() => {
      try {
        printWindow.focus();
        printWindow.print();
      } catch {
        toast.error("The print dialog could not be opened. Download the PDF instead.");
      }
      URL.revokeObjectURL(url);
    }, 700);
  };
  const downloadBulk = async () => {
    if (!selectedExportIds.length) return;
    const base = getApiBaseUrl();
    if (!base) throw new Error("The API connection is not configured");
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      Accept: "application/zip",
    };
    if (token) headers.Authorization = "Bearer " + token;
    if (orgId) headers["X-Organization-ID"] = orgId;
    const branchId = getActiveBranchId();
    if (branchId) headers["X-Branch-ID"] = branchId;
    const response = await fetch(base + "/api/v1/workspace/documents/bulk-export", {
      method: "POST",
      headers,
      body: JSON.stringify({ document_ids: selectedExportIds }),
      cache: "no-store",
    });
    if (!response.ok) throw new Error("Bulk export failed (" + response.status + ")");
    const url = URL.createObjectURL(await response.blob());
    const anchor = window.document.createElement("a");
    anchor.href = url;
    anchor.download = "onecore-documents.zip";
    anchor.click();
    URL.revokeObjectURL(url);
    setSelectedExportIds([]);
  };
  const downloadPdf = async (document: DocumentRecord) => {
    const blob = await fetchDocumentPdf(document, false);
    const url = URL.createObjectURL(blob);
    const anchor = window.document.createElement("a");
    anchor.href = url;
    anchor.download =
      document.title.replace(/[^A-Za-z0-9_-]+/g, "-") + "-v" + document.version + ".pdf";
    anchor.click();
    URL.revokeObjectURL(url);
  };
  if (!token)
    return (
      <SiteLayout>
        <Section>
          <p className="text-sm text-muted-foreground">
            Sign in to access your organisation's Document Centre.
          </p>
          <Link to="/login" className="mt-3 inline-block text-primary underline">
            Sign in
          </Link>
        </Section>
      </SiteLayout>
    );
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Organisation administration"
        title="Document Centre"
        intro="Create controlled document templates, issue official company documents, collect independent approvals and retain signed PDFs."
      />
      <Section>
        <div className="mb-5 flex flex-wrap gap-3">
          <Link to="/app/organization-admin" className="text-sm text-primary underline">
            Company identity and logo settings
          </Link>
          <Link to="/app/workflows" className="text-sm text-primary underline">
            Approval workflows
          </Link>
        </div>
        <div className="grid gap-6 xl:grid-cols-2">
          <section className="rounded-xl border bg-card p-5">
            <h2 className="flex items-center gap-2 text-lg font-semibold">
              <FilePlus2 className="size-5 text-primary" /> Create a document template
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Use placeholders such as {"{{ employee_name }}"} and {"{{ start_date }}"}. Templates
              remain drafts until independently approved and published.
            </p>
            <div className="mt-4 space-y-3">
              <label className="block text-sm font-medium">
                Template name
                <input
                  value={templateName}
                  onChange={(e) => setTemplateName(e.target.value)}
                  maxLength={180}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="block text-sm font-medium">
                Document category
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                >
                  {CATEGORIES.map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium">
                Description
                <input
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  maxLength={1000}
                  className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                />
              </label>
              <label className="block text-sm font-medium">
                Template content
                <textarea
                  value={templateBody}
                  onChange={(e) => setTemplateBody(e.target.value)}
                  rows={10}
                  maxLength={30000}
                  className="mt-1 w-full rounded-md border bg-background p-3 font-mono text-xs"
                />
              </label>
              <Button
                disabled={
                  createTemplate.isPending || templateName.trim().length < 2 || !templateBody.trim()
                }
                onClick={() => createTemplate.mutate()}
              >
                {createTemplate.isPending
                  ? "Saving…"
                  : editingTemplateId
                    ? "Save new template version"
                    : "Save template draft"}
              </Button>
              {editingTemplateId ? (
                <Button
                  variant="ghost"
                  onClick={() => {
                    setEditingTemplateId(null);
                    setTemplateName("");
                  }}
                >
                  Cancel version edit
                </Button>
              ) : null}
            </div>
          </section>
          <section className="rounded-xl border bg-card p-5">
            <h2 className="flex items-center gap-2 text-lg font-semibold">
              <ShieldCheck className="size-5 text-primary" /> Independent review
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Choose an active approval workflow configured for the document centre. The workflow's
              maker/checker rule prevents the submitter from approving their own work.
            </p>
            <label className="mt-4 block text-sm font-medium">
              Approval workflow
              <select
                value={workflowId}
                onChange={(e) => setWorkflowId(e.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              >
                <option value="">Select workflow</option>
                {approvalDefinitions.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} {item.maker_checker ? "· maker/checker" : ""}
                  </option>
                ))}
              </select>
            </label>
            {!approvalDefinitions.length ? (
              <p className="mt-3 text-sm text-amber-700">
                No active document-centre approval workflow is configured yet. Create one in
                Approval Workflows and include the document_center module key.
              </p>
            ) : null}
            <h3 className="mt-5 font-semibold">Template library</h3>
            {templates.isError ? (
              <p role="alert" className="mt-2 text-sm text-destructive">
                {describeApiError(templates.error)}
              </p>
            ) : !templates.data?.length ? (
              <p className="mt-2 text-sm text-muted-foreground">No templates created yet.</p>
            ) : (
              <div className="mt-2 space-y-2">
                {templates.data.map((item) => (
                  <div key={item.id} className="rounded-lg border p-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <p className="font-medium">
                          {item.name} · v{item.version}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {item.category.replaceAll("_", " ")} · {item.status}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setEditingTemplateId(item.id);
                            setTemplateName(item.name);
                            setCategory(item.category);
                            setDescription(item.description);
                            setTemplateBody(item.body);
                          }}
                        >
                          New version
                        </Button>
                        {item.status === "draft" ? (
                          <Button
                            size="sm"
                            disabled={!workflowId || submitTemplate.isPending}
                            onClick={() => submitTemplate.mutate(item)}
                          >
                            Submit review
                          </Button>
                        ) : null}
                        {item.status === "in_review" ? (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={publishTemplate.isPending}
                            onClick={() => publishTemplate.mutate(item)}
                          >
                            Publish after approval
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
        <section className="mt-6 rounded-xl border bg-card p-5">
          <h2 className="text-lg font-semibold">Create an official document</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Only published templates can be used. Each generated PDF receives the organisation's
            private logo and identity plus the mandatory Powered by OneCore footer.
          </p>
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            <label className="text-sm font-medium">
              Published template
              <select
                value={selectedTemplate}
                onChange={(e) => setSelectedTemplate(e.target.value)}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              >
                <option value="">Select template</option>
                {templates.data
                  ?.filter((item) => item.status === "published")
                  .map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} · v{item.version}
                    </option>
                  ))}
              </select>
            </label>
            <label className="text-sm font-medium">
              Document title
              <input
                value={documentTitle}
                onChange={(e) => setDocumentTitle(e.target.value)}
                maxLength={180}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
          </div>
          {selected ? (
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {placeholders.map((key) => (
                <label key={key} className="text-sm font-medium">
                  {key.replaceAll("_", " ")}
                  <input
                    value={values[key] ?? ""}
                    onChange={(e) =>
                      setValues((current) => ({ ...current, [key]: e.target.value }))
                    }
                    className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                  />
                </label>
              ))}
            </div>
          ) : null}
          <Button
            className="mt-4"
            disabled={
              createDocument.isPending ||
              !selectedTemplate ||
              documentTitle.trim().length < 2 ||
              placeholders.some((key) => !String(values[key] ?? "").trim())
            }
            onClick={() => createDocument.mutate()}
          >
            Create document draft
          </Button>
        </section>
        <section className="mt-6 rounded-xl border bg-card p-5">
          <h2 className="text-lg font-semibold">My assigned contracts and agreements</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Review the published document before recording your acknowledgement. Acknowledgement is
            tied to your signed-in account and the exact document version.
          </p>
          {myAssignments.isError ? (
            <p role="alert" className="mt-2 text-sm text-destructive">
              {describeApiError(myAssignments.error)}
            </p>
          ) : !myAssignments.data?.length ? (
            <p className="mt-2 text-sm text-muted-foreground">
              You have no assigned contracts or agreements.
            </p>
          ) : (
            <div className="mt-3 space-y-2">
              {myAssignments.data.map((item) => (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3"
                >
                  <div>
                    <p className="font-medium">
                      {item.title} · v{item.version}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Status: {item.recipient_assignment?.status ?? "assigned"}
                      {item.contract_terms?.end_date
                        ? " · Ends " + item.contract_terms.end_date
                        : ""}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        void markAssignmentViewed(item).catch((e) =>
                          toast.error(describeApiError(e)),
                        )
                      }
                    >
                      Review document
                    </Button>
                    <Button
                      size="sm"
                      disabled={item.recipient_assignment?.status !== "viewed"}
                      onClick={() =>
                        void acknowledgeAssignment(item).catch((e) =>
                          toast.error(describeApiError(e)),
                        )
                      }
                    >
                      {item.recipient_assignment?.status === "acknowledged"
                        ? "Acknowledged"
                        : "Acknowledge"}
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
        <section className="mt-6 rounded-xl border bg-card p-5">
          <h2 className="flex items-center gap-2 text-lg font-semibold">
            <FileText className="size-5 text-primary" /> Document register
          </h2>
          <div className="mt-3 grid gap-2 md:grid-cols-3">
            <label className="text-sm">
              Search
              <input
                value={searchText}
                onChange={(e) => {
                  setSearchText(e.target.value);
                  setDocumentPage(1);
                }}
                placeholder="Title or document reference"
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="text-sm">
              Category
              <select
                value={filterCategory}
                onChange={(e) => {
                  setFilterCategory(e.target.value);
                  setDocumentPage(1);
                }}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              >
                <option value="">All categories</option>
                {CATEGORIES.map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              Status
              <select
                value={filterStatus}
                onChange={(e) => {
                  setFilterStatus(e.target.value);
                  setDocumentPage(1);
                }}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              >
                <option value="">All statuses</option>
                {["draft", "in_review", "published", "rejected"].map((value) => (
                  <option key={value} value={value}>
                    {value.replaceAll("_", " ")}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              Created from
              <input
                type="date"
                value={createdFrom}
                onChange={(e) => {
                  setCreatedFrom(e.target.value);
                  setDocumentPage(1);
                }}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="text-sm">
              Created to
              <input
                type="date"
                value={createdTo}
                onChange={(e) => {
                  setCreatedTo(e.target.value);
                  setDocumentPage(1);
                }}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
              />
            </label>
            <label className="flex items-center gap-2 self-end pb-2 text-sm">
              <input
                type="checkbox"
                checked={currentBranchOnly}
                disabled={!activeBranchId}
                onChange={(e) => {
                  setCurrentBranchOnly(e.target.checked);
                  setDocumentPage(1);
                }}
              />{" "}
              Current branch only
            </label>
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-muted-foreground">
              {documents.data?.total ?? 0} accessible document(s) · select up to 25 reviewed
              documents for a ZIP export
            </p>
            <Button
              size="sm"
              variant="outline"
              disabled={!selectedExportIds.length}
              onClick={() => void downloadBulk().catch((e) => toast.error(String(e)))}
            >
              Download selected ({selectedExportIds.length})
            </Button>
          </div>
          {preview ? (
            <div className="mt-4 rounded-lg border p-3">
              <div className="mb-2 flex items-center justify-between gap-2">
                <p className="font-medium">Preview: {preview.title}</p>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      const frame = window.document.getElementById(
                        "document-preview-frame",
                      ) as HTMLIFrameElement | null;
                      frame?.contentWindow?.print();
                    }}
                  >
                    Print
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      URL.revokeObjectURL(preview.url);
                      setPreview(null);
                    }}
                  >
                    Close preview
                  </Button>
                </div>
              </div>
              <iframe
                id="document-preview-frame"
                title={"Preview " + preview.title}
                src={preview.url}
                className="h-[70vh] w-full rounded-md border"
              />
            </div>
          ) : null}
          {documents.isError ? (
            <p role="alert" className="mt-2 text-sm text-destructive">
              {describeApiError(documents.error)}
            </p>
          ) : !documents.data?.items?.length ? (
            <p className="mt-2 text-sm text-muted-foreground">
              No matching official documents found.
            </p>
          ) : (
            <div className="mt-3 space-y-3">
              {documents.data.items.map((item) => (
                <div key={item.id} className="rounded-lg border p-3">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex items-start gap-2">
                      <input
                        aria-label={"Select " + item.title + " for bulk export"}
                        type="checkbox"
                        checked={selectedExportIds.includes(item.id)}
                        disabled={
                          !["published", "in_review"].includes(item.status) ||
                          (!selectedExportIds.includes(item.id) && selectedExportIds.length >= 25)
                        }
                        onChange={(e) =>
                          setSelectedExportIds((current) =>
                            e.target.checked
                              ? [...current, item.id]
                              : current.filter((id) => id !== item.id),
                          )
                        }
                        className="mt-1"
                      />
                      <div>
                        <p className="font-medium">
                          {item.title} · v{item.version}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {item.category.replaceAll("_", " ")} · {item.status}
                          {item.signer_name ? " · signed by " + item.signer_name : ""}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {["published", "in_review"].includes(item.status) ? (
                          <>
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() =>
                                void openPreview(item).catch((e) => toast.error(String(e)))
                              }
                            >
                              Preview
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                void printPdf(item).catch((e) => toast.error(String(e)))
                              }
                            >
                              Print
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                void downloadPdf(item).catch((e) => toast.error(String(e)))
                              }
                            >
                              <Download className="mr-1 size-4" /> PDF
                            </Button>
                          </>
                        ) : null}
                        {item.status === "draft" ? (
                          <Button
                            size="sm"
                            disabled={!workflowId || submitDocument.isPending}
                            onClick={() => submitDocument.mutate(item)}
                          >
                            Submit review
                          </Button>
                        ) : null}
                        {item.status === "in_review" ? (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={publishDocument.isPending}
                            onClick={() => publishDocument.mutate(item)}
                          >
                            Publish after approval
                          </Button>
                        ) : null}
                        {item.signed_file_id ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              void downloadSignedPdf(item).catch((e) =>
                                toast.error(describeApiError(e)),
                              )
                            }
                          >
                            Signed PDF
                          </Button>
                        ) : null}
                        {item.status === "published" ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              setSelectedDeliveryDocument((current) =>
                                current === item.id ? null : item.id,
                              )
                            }
                          >
                            Delivery history
                          </Button>
                        ) : null}
                        {item.status === "published" && !item.signed_file_id ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setSelectedDocument(item.id)}
                          >
                            Attach signed PDF
                          </Button>
                        ) : null}
                        {item.status === "published" &&
                        [
                          "employment_contract",
                          "offer_letter",
                          "appointment_letter",
                          "nda",
                          "service_agreement",
                          "partnership_agreement",
                          "supplier_agreement",
                          "customer_agreement",
                        ].includes(item.category) &&
                        !item.recipient_assignment ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setAssigningDocument(item.id)}
                          >
                            Assign for acknowledgement
                          </Button>
                        ) : null}
                        {item.status !== "in_review" ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                              setEditingVersion(item);
                              setVersionTitle(item.title);
                              setVersionValues(
                                Object.fromEntries(
                                  Object.entries(item.values ?? {}).map(([key, value]) => [
                                    key,
                                    String(value),
                                  ]),
                                ),
                              );
                            }}
                          >
                            New version
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  </div>
                  {assigningDocument === item.id ? (
                    <div className="mt-3 grid gap-2 rounded-lg bg-muted/30 p-3 sm:grid-cols-2">
                      <label className="text-sm">
                        Employee / recipient
                        <select
                          value={recipientUserId}
                          onChange={(e) => setRecipientUserId(e.target.value)}
                          className="mt-1 h-9 w-full rounded-md border bg-background px-2"
                        >
                          <option value="">Select organisation member</option>
                          {recipients.data?.map((person) => (
                            <option key={person.id} value={person.id}>
                              {person.full_name || person.email} · {person.email}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className="text-sm">
                        Acknowledgement due
                        <input
                          type="datetime-local"
                          value={contractDueAt}
                          onChange={(e) => setContractDueAt(e.target.value)}
                          className="mt-1 h-9 w-full rounded-md border bg-background px-2"
                        />
                      </label>
                      <label className="text-sm">
                        Contract start date
                        <input
                          type="date"
                          value={contractStartDate}
                          onChange={(e) => setContractStartDate(e.target.value)}
                          className="mt-1 h-9 w-full rounded-md border bg-background px-2"
                        />
                      </label>
                      <label className="text-sm">
                        Contract end date
                        <input
                          type="date"
                          value={contractEndDate}
                          onChange={(e) => setContractEndDate(e.target.value)}
                          className="mt-1 h-9 w-full rounded-md border bg-background px-2"
                        />
                      </label>
                      <label className="text-sm">
                        Notice period (days)
                        <input
                          type="number"
                          min="0"
                          max="365"
                          value={noticePeriodDays}
                          onChange={(e) => setNoticePeriodDays(e.target.value)}
                          className="mt-1 h-9 w-full rounded-md border bg-background px-2"
                        />
                      </label>
                      <label className="text-sm sm:col-span-2">
                        Renewal terms
                        <textarea
                          value={renewalTerms}
                          onChange={(e) => setRenewalTerms(e.target.value)}
                          maxLength={1200}
                          rows={2}
                          className="mt-1 w-full rounded-md border bg-background p-2"
                        />
                      </label>
                      <div className="flex gap-2 sm:col-span-2">
                        <Button
                          size="sm"
                          disabled={!recipientUserId || assignContract.isPending}
                          onClick={() => assignContract.mutate(item)}
                        >
                          Assign contract
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => setAssigningDocument(null)}
                        >
                          Cancel
                        </Button>
                      </div>
                    </div>
                  ) : null}
                  {editingVersion?.id === item.id ? (
                    <div className="mt-3 rounded-lg bg-muted/30 p-3">
                      <p className="text-sm font-semibold">Create version {item.version + 1}</p>
                      <label className="mt-2 block text-sm">
                        Document title
                        <input
                          value={versionTitle}
                          onChange={(e) => setVersionTitle(e.target.value)}
                          className="mt-1 h-9 w-full rounded-md border bg-background px-2"
                        />
                      </label>
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        {Object.keys(versionValues).map((key) => (
                          <label key={key} className="text-sm">
                            {key.replaceAll("_", " ")}
                            <input
                              value={versionValues[key] ?? ""}
                              onChange={(e) =>
                                setVersionValues((current) => ({
                                  ...current,
                                  [key]: e.target.value,
                                }))
                              }
                              className="mt-1 h-9 w-full rounded-md border bg-background px-2"
                            />
                          </label>
                        ))}
                      </div>
                      <div className="mt-3 flex gap-2">
                        <Button
                          size="sm"
                          disabled={
                            createDocumentVersion.isPending || versionTitle.trim().length < 2
                          }
                          onClick={() => createDocumentVersion.mutate()}
                        >
                          Save new draft version
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => setEditingVersion(null)}>
                          Cancel
                        </Button>
                      </div>
                    </div>
                  ) : null}
                  {selectedDocument === item.id ? (
                    <div className="mt-3 grid gap-2 sm:grid-cols-2">
                      <label className="text-sm">
                        Signer name
                        <input
                          value={signerName}
                          onChange={(e) => setSignerName(e.target.value)}
                          className="mt-1 h-9 w-full rounded-md border bg-background px-2"
                        />
                      </label>
                      <label className="text-sm">
                        Signature reference (optional)
                        <input
                          value={signatureReference}
                          onChange={(e) => setSignatureReference(e.target.value)}
                          className="mt-1 h-9 w-full rounded-md border bg-background px-2"
                        />
                      </label>
                      <label className="text-sm sm:col-span-2">
                        Signed PDF
                        <input
                          type="file"
                          accept="application/pdf,.pdf"
                          className="mt-1 block w-full text-xs"
                          onChange={(e) => {
                            const file = e.target.files?.[0];
                            if (file && file.type === "application/pdf")
                              uploadSigned.mutate({ document: item, file });
                            else if (file) toast.error("Choose a PDF file");
                            e.currentTarget.value = "";
                          }}
                        />
                      </label>
                      <p className="text-xs text-muted-foreground">
                        Selecting a PDF starts the secure upload and scan automatically.
                      </p>
                      <Button size="sm" variant="ghost" onClick={() => setSelectedDocument(null)}>
                        Cancel
                      </Button>
                    </div>
                  ) : null}
                  {selectedDeliveryDocument === item.id ? (
                    <div className="mt-3 rounded-lg border bg-muted/20 p-3">
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-sm font-semibold">Reminder delivery history</p>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => setSelectedDeliveryDocument(null)}
                        >
                          Close
                        </Button>
                      </div>
                      {deliveries.isError ? (
                        <p role="alert" className="mt-2 text-sm text-destructive">
                          {describeApiError(deliveries.error)}
                        </p>
                      ) : deliveries.isLoading ? (
                        <p className="mt-2 text-sm text-muted-foreground">
                          Loading delivery history…
                        </p>
                      ) : !deliveries.data?.length ? (
                        <p className="mt-2 text-sm text-muted-foreground">
                          No reminder deliveries have been queued for this document.
                        </p>
                      ) : (
                        <div className="mt-2 space-y-2">
                          {deliveries.data.map((delivery) => (
                            <div
                              key={delivery.id}
                              className="flex flex-wrap items-center justify-between gap-3 rounded-md border bg-background p-2 text-xs"
                            >
                              <div>
                                <p className="font-medium">
                                  Recipient #{delivery.recipient_user_id} · {delivery.status}
                                </p>
                                <p className="text-muted-foreground">
                                  Provider: {delivery.provider_delivery_status ?? "pending"} ·
                                  Attempts: {delivery.attempts}
                                  {delivery.provider_message_id
                                    ? " · Receipt ID: " + delivery.provider_message_id
                                    : ""}
                                </p>
                                {delivery.delivered_at ? (
                                  <p className="text-muted-foreground">
                                    Delivered: {new Date(delivery.delivered_at).toLocaleString()}
                                  </p>
                                ) : null}
                                {delivery.last_error ? (
                                  <p className="text-destructive">
                                    Last error: {delivery.last_error}
                                  </p>
                                ) : null}
                              </div>
                              {delivery.status === "failed" ? (
                                <Button
                                  size="sm"
                                  variant="outline"
                                  disabled={retryDocumentDelivery.isPending}
                                  onClick={() =>
                                    retryDocumentDelivery.mutate({
                                      documentId: item.id,
                                      deliveryId: delivery.id,
                                    })
                                  }
                                >
                                  Retry
                                </Button>
                              ) : null}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          )}
          {documents.data?.total && documents.data.total > 50 ? (
            <div className="mt-4 flex items-center justify-between">
              <Button
                size="sm"
                variant="outline"
                disabled={documentPage <= 1}
                onClick={() => setDocumentPage((page) => Math.max(1, page - 1))}
              >
                Previous
              </Button>
              <span className="text-xs text-muted-foreground">Page {documentPage}</span>
              <Button
                size="sm"
                variant="outline"
                disabled={!documents.data.has_more}
                onClick={() => setDocumentPage((page) => page + 1)}
              >
                Next
              </Button>
            </div>
          ) : null}
        </section>
        <p className="mt-4 text-xs text-muted-foreground">
          Legal and employment templates are configurable drafts, not legal advice. Have the final
          clauses reviewed for the applicable jurisdiction before publishing. Signed PDFs are
          retained in private restricted file storage.
        </p>
      </Section>
    </SiteLayout>
  );
}
