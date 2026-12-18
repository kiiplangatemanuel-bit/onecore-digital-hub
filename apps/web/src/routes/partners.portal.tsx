import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  LogOut,
  Users,
  UserPlus,
  Handshake,
  Target,
  Wallet,
  FileText,
  RefreshCw,
  Copy,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { PageHero, Section } from "@/components/site/blocks";
import {
  ApiError,
  api,
  apiRequest,
  describeApiError,
  getAccessToken,
  setActiveOrganizationId,
  getActiveOrganizationId,
} from "@/lib/api";
import { pageHead } from "@/lib/site";
import { toast } from "sonner";

type PartnerRecord = {
  id: number;
  payload: Record<string, unknown>;
  status: string;
  created_at: string;
  updated_at?: string;
};
type TeamMember = {
  user_id: number;
  name: string;
  email: string;
  role: string;
  is_active: boolean;
};
const textValue = (row: PartnerRecord, key: string) =>
  row.payload[key] == null ? "" : String(row.payload[key]);
const money = (minor: number, currency = "KES") =>
  new Intl.NumberFormat("en-KE", { style: "currency", currency }).format(minor / 100);
const inputClass = "mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm";

export const Route = createFileRoute("/partners/portal")({
  head: () =>
    pageHead({
      title: "Partner dashboard",
      description:
        "Manage referrals, leads, commissions, statements, payouts and your partner team.",
      path: "/partners/portal",
      noindex: true,
    }),
  component: PartnerPortal,
});

function PartnerPortal() {
  const [ready, setReady] = useState(false);
  const [referral, setReferral] = useState({
    company_name: "",
    contact_email: "",
    contact_name: "",
    notes: "",
  });
  const [lead, setLead] = useState({
    company_name: "",
    contact_email: "",
    contact_name: "",
    phone: "",
    notes: "",
    expected_value_minor: "",
  });
  const [payout, setPayout] = useState({ amount_minor: "", bank_account_reference: "" });
  const [invite, setInvite] = useState({
    email: "",
    role: "partner_staff" as "partner_manager" | "partner_staff",
  });
  const [inviteToken, setInviteToken] = useState("");
  const [leadValues, setLeadValues] = useState<Record<number, string>>({});
  const qc = useQueryClient();
  const workspace = useQuery({
    queryKey: ["partner-workspace"],
    queryFn: api.partnerWorkspace,
    enabled: ready,
    retry: false,
  });
  const organizationId = workspace.data?.organization?.id ?? 0;
  const [tenantOrgId, setTenantOrgId] = useState("");
  useEffect(() => {
    if (!organizationId) {
      setTenantOrgId("");
      return;
    }
    const selected = String(organizationId);
    if (getActiveOrganizationId() !== selected) setActiveOrganizationId(selected);
    setTenantOrgId(selected);
  }, [organizationId]);
  const active =
    !!organizationId &&
    tenantOrgId === String(organizationId) &&
    getActiveOrganizationId() === String(organizationId);
  const role = workspace.data?.membership?.role ?? "";
  const isManager = role === "partner_manager";
  const applications = useQuery({
    queryKey: ["my-partner-applications"],
    queryFn: api.myPartnerApplications,
    enabled: ready && !active && !workspace.isError,
    retry: false,
  });
  const referrals = useQuery({
    queryKey: ["partner-referrals", organizationId],
    queryFn: () => api.partnerRecords("referral", organizationId),
    enabled: active,
    retry: false,
  });
  const leads = useQuery({
    queryKey: ["partner-leads", organizationId],
    queryFn: () => api.partnerRecords("lead", organizationId),
    enabled: active,
    retry: false,
  });
  const commissions = useQuery({
    queryKey: ["partner-commissions", organizationId],
    queryFn: () => api.partnerRecords("commission", organizationId),
    enabled: active,
    retry: false,
  });
  const payouts = useQuery({
    queryKey: ["partner-payouts", organizationId],
    queryFn: () => api.partnerRecords("payout", organizationId),
    enabled: active,
    retry: false,
  });
  const team = useQuery({
    queryKey: ["partner-team"],
    queryFn: api.partnerTeam,
    enabled: active,
    retry: false,
  });
  const invitations = useQuery({
    queryKey: ["partner-team-invitations"],
    queryFn: api.partnerInvitations,
    enabled: active && isManager,
    retry: false,
  });

  useEffect(() => {
    if (!getAccessToken()) window.location.replace("/partners/login");
    else setReady(true);
  }, []);

  const refresh = async () => {
    await Promise.all(
      [
        "partner-workspace",
        "my-partner-applications",
        "partner-referrals",
        "partner-leads",
        "partner-commissions",
        "partner-payouts",
        "partner-team",
        "partner-team-invitations",
      ].map((key) => qc.invalidateQueries({ queryKey: [key] })),
    );
  };
  const createReferral = useMutation({
    mutationFn: () =>
      api.createPartnerRecord("referral", organizationId, {
        company_name: referral.company_name.trim(),
        contact_email: referral.contact_email.trim().toLowerCase(),
        contact_name: referral.contact_name.trim(),
        notes: referral.notes.trim(),
        partner_code: String(workspace.data?.application?.payload.partner_code ?? ""),
      }),
    onSuccess: async () => {
      setReferral({ company_name: "", contact_email: "", contact_name: "", notes: "" });
      toast.success("Referral recorded");
      await refresh();
    },
  });
  const createLead = useMutation({
    mutationFn: () =>
      api.createPartnerRecord("lead", organizationId, {
        company_name: lead.company_name.trim(),
        contact_email: lead.contact_email.trim().toLowerCase(),
        contact_name: lead.contact_name.trim(),
        phone: lead.phone.trim(),
        notes: lead.notes.trim(),
        expected_value_minor: lead.expected_value_minor ? Number(lead.expected_value_minor) : null,
        partner_code: String(workspace.data?.application?.payload.partner_code ?? ""),
      }),
    onSuccess: async () => {
      setLead({
        company_name: "",
        contact_email: "",
        contact_name: "",
        phone: "",
        notes: "",
        expected_value_minor: "",
      });
      toast.success("Lead added to your pipeline");
      await refresh();
    },
  });
  const createPayout = useMutation({
    mutationFn: () =>
      api.createPartnerRecord("payout", organizationId, {
        amount_minor: Number(payout.amount_minor),
        currency: workspace.data?.organization?.currency ?? "KES",
        bank_account_reference: payout.bank_account_reference.trim(),
      }),
    onSuccess: async () => {
      setPayout({ amount_minor: "", bank_account_reference: "" });
      toast.success("Payout request submitted for review");
      await refresh();
    },
  });
  const createInvite = useMutation({
    mutationFn: () => api.createPartnerInvitation(invite.email.trim().toLowerCase(), invite.role),
    onSuccess: async (result) => {
      setInviteToken(result.invitation_token);
      setInvite({ email: "", role: "partner_staff" });
      toast.success("Team invitation created");
      await refresh();
    },
  });
  const revokeInvite = useMutation({ mutationFn: api.revokePartnerInvitation, onSuccess: refresh });
  const updateLead = async (row: PartnerRecord, status: string) => {
    try {
      const deal = leadValues[row.id];
      const body: Record<string, unknown> = { status };
      if (status === "converted") body.payload = { deal_value_minor: Number(deal) };
      await apiRequest(`/portals/partners/records/${row.id}`, { method: "PATCH", body });
      toast.success(
        status === "converted"
          ? "Lead converted and commission submitted for approval"
          : `Lead moved to ${status.replaceAll("_", " ")}`,
      );
      await refresh();
    } catch (error) {
      toast.error(describeApiError(error));
    }
  };

  const approvedMinor = (commissions.data ?? [])
    .filter((row) => row.status === "approved")
    .reduce((sum, row) => sum + Number(row.payload.commission_amount_minor ?? 0), 0);
  const reservedMinor = (payouts.data ?? [])
    .filter((row) => ["submitted", "under_review", "approved"].includes(row.status))
    .reduce((sum, row) => sum + Number(row.payload.amount_minor ?? 0), 0);
  const availableMinor = Math.max(0, approvedMinor - reservedMinor);
  const statementRows = useMemo(() => {
    const groups = new Map<string, { count: number; amount: number; currency: string }>();
    for (const item of commissions.data ?? []) {
      const month = item.created_at.slice(0, 7) || "Unknown";
      const current = groups.get(month) ?? {
        count: 0,
        amount: 0,
        currency: String(item.payload.currency ?? "KES"),
      };
      current.count += 1;
      current.amount += Number(item.payload.commission_amount_minor ?? 0);
      groups.set(month, current);
    }
    return [...groups.entries()]
      .sort((a, b) => b[0].localeCompare(a[0]))
      .map(([month, value]) => ({ month, ...value }));
  }, [commissions.data]);

  const logout = () => {
    api.logout();
    window.location.assign("/partners");
  };
  const loadError = [referrals, leads, commissions, payouts].find((query) => query.isError);
  const workspaceNotFound = workspace.error instanceof ApiError && workspace.error.status === 404;
  return (
    <SiteLayout>
      <PageHero
        eyebrow="Partner account"
        title={active ? "Partner business dashboard" : "Your partnership application"}
        intro={
          active
            ? "Manage your referral pipeline, track commissions, request payouts and administer your partner team."
            : "Track your application and review status. Partner permissions are enabled only after an authorized OneCore review."
        }
      />
      <Section
        eyebrow={active ? "Partner operations" : "Application status"}
        title={
          active ? (workspace.data?.organization?.name ?? "Partner workspace") : "Partner programme"
        }
      >
        {!ready || workspace.isLoading ? (
          <p className="text-sm text-muted-foreground">Loading your partner account…</p>
        ) : workspace.isError ? (
          <div role="alert" className="rounded-xl border p-5 text-sm text-destructive">
            {describeApiError(workspace.error)}{" "}
            <a className="underline" href="/partners/login">
              Sign in again
            </a>
          </div>
        ) : !active ? (
          <div className="space-y-4">
            {(applications.data ?? []).map((item) => (
              <article key={item.id} className="rounded-xl border bg-card p-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="font-semibold">
                    {String(item.payload.organization_name ?? "Partner application")}
                  </h2>
                  <span className="rounded-full border px-3 py-1 text-xs capitalize">
                    {item.status.replaceAll("_", " ")}
                  </span>
                </div>
                <p className="mt-3 text-sm text-muted-foreground">
                  Partnership type: {String(item.payload.partner_type ?? "Not specified")}
                </p>
                <p className="mt-2 text-sm text-muted-foreground">
                  {String(item.payload.overview ?? "")}
                </p>
                <p className="mt-3 text-xs text-muted-foreground">
                  Submitted {new Date(item.created_at).toLocaleDateString()}
                </p>
              </article>
            ))}
            {!applications.data?.length && (
              <p className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">
                No partner application is linked to this account. Apply through the Partners page.
              </p>
            )}
            {workspace.data?.application?.status === "approved" && (
              <p className="text-sm text-muted-foreground">
                Your partner organization is being provisioned. Refresh this page shortly.
              </p>
            )}
          </div>
        ) : (
          <div className="space-y-8">
            {loadError && (
              <p role="alert" className="text-sm text-destructive">
                Some dashboard data could not load: {describeApiError(loadError.error)}
              </p>
            )}
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Metric
                icon={<Handshake className="size-4" />}
                label="Referrals"
                value={(referrals.data ?? []).length}
              />
              <Metric
                icon={<Target className="size-4" />}
                label="Leads"
                value={(leads.data ?? []).length}
              />
              <Metric
                icon={<Wallet className="size-4" />}
                label="Approved commission"
                value={money(approvedMinor, workspace.data?.organization?.currency)}
              />
              <Metric
                icon={<Wallet className="size-4" />}
                label="Available for payout"
                value={money(availableMinor, workspace.data?.organization?.currency)}
              />
            </div>
            {String(workspace.data?.application?.payload.partner_code ?? "") && (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4">
                <div>
                  <p className="text-xs text-muted-foreground">Your OneCore partner code</p>
                  <p className="mt-1 font-mono text-lg font-semibold">
                    {String(workspace.data?.application?.payload.partner_code)}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    navigator.clipboard.writeText(
                      String(workspace.data?.application?.payload.partner_code),
                    )
                  }
                >
                  <Copy className="mr-2 size-3" />
                  Copy code
                </Button>
              </div>
            )}

            <section className="space-y-4">
              <h2 className="text-lg font-semibold">Referrals</h2>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  createReferral.mutate();
                }}
                className="grid gap-3 rounded-xl border bg-card p-4 md:grid-cols-2"
              >
                <Field
                  label="Company name"
                  value={referral.company_name}
                  onChange={(v) => setReferral({ ...referral, company_name: v })}
                />
                <Field
                  label="Contact email"
                  type="email"
                  value={referral.contact_email}
                  onChange={(v) => setReferral({ ...referral, contact_email: v })}
                />
                <Field
                  label="Contact name (optional)"
                  required={false}
                  value={referral.contact_name}
                  onChange={(v) => setReferral({ ...referral, contact_name: v })}
                />
                <Field
                  label="Notes (optional)"
                  required={false}
                  value={referral.notes}
                  onChange={(v) => setReferral({ ...referral, notes: v })}
                />
                <Button
                  type="submit"
                  className="md:col-span-2"
                  disabled={
                    !referral.company_name.trim() ||
                    !referral.contact_email.trim() ||
                    createReferral.isPending
                  }
                >
                  Record referral
                </Button>
              </form>
              <RecordTable
                rows={referrals.data ?? []}
                columns={["company_name", "contact_email", "status", "created_at"]}
                empty="No referrals recorded yet."
              />
            </section>

            <section className="space-y-4">
              <h2 className="text-lg font-semibold">Lead pipeline</h2>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  createLead.mutate();
                }}
                className="grid gap-3 rounded-xl border bg-card p-4 md:grid-cols-2"
              >
                <Field
                  label="Company name"
                  value={lead.company_name}
                  onChange={(v) => setLead({ ...lead, company_name: v })}
                />
                <Field
                  label="Contact email"
                  type="email"
                  value={lead.contact_email}
                  onChange={(v) => setLead({ ...lead, contact_email: v })}
                />
                <Field
                  label="Contact name"
                  required={false}
                  value={lead.contact_name}
                  onChange={(v) => setLead({ ...lead, contact_name: v })}
                />
                <Field
                  label="Phone (optional)"
                  required={false}
                  value={lead.phone}
                  onChange={(v) => setLead({ ...lead, phone: v })}
                />
                <Field
                  label="Expected deal value (KES, minor units)"
                  type="number"
                  required={false}
                  value={lead.expected_value_minor}
                  onChange={(v) => setLead({ ...lead, expected_value_minor: v })}
                />
                <Field
                  label="Notes (optional)"
                  required={false}
                  value={lead.notes}
                  onChange={(v) => setLead({ ...lead, notes: v })}
                />
                <Button
                  type="submit"
                  className="md:col-span-2"
                  disabled={
                    !lead.company_name.trim() || !lead.contact_email.trim() || createLead.isPending
                  }
                >
                  Add lead
                </Button>
              </form>
              <div className="space-y-3">
                {(leads.data ?? []).map((row) => (
                  <article key={row.id} className="rounded-xl border bg-card p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="font-medium">{textValue(row, "company_name")}</h3>
                        <p className="text-xs text-muted-foreground">
                          {textValue(row, "contact_email")}
                        </p>
                      </div>
                      <span className="rounded-full border px-2 py-1 text-xs capitalize">
                        {row.status.replaceAll("_", " ")}
                      </span>
                    </div>
                    {row.status === "contacted" && isManager && (
                      <div className="mt-3 flex flex-wrap gap-2">
                        <input
                          type="number"
                          min="1"
                          placeholder="Confirmed deal value (minor units)"
                          value={leadValues[row.id] ?? ""}
                          onChange={(e) =>
                            setLeadValues({ ...leadValues, [row.id]: e.target.value })
                          }
                          className="h-9 min-w-0 flex-1 rounded-md border bg-background px-3 text-sm"
                        />
                        <Button
                          size="sm"
                          disabled={!leadValues[row.id] || Number(leadValues[row.id]) <= 0}
                          onClick={() => updateLead(row, "converted")}
                        >
                          Convert lead
                        </Button>
                      </div>
                    )}
                    {row.status === "new" && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="mt-3"
                        onClick={() => updateLead(row, "qualified")}
                      >
                        Qualify
                      </Button>
                    )}
                    {row.status === "qualified" && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="mt-3"
                        onClick={() => updateLead(row, "contacted")}
                      >
                        Mark contacted
                      </Button>
                    )}
                  </article>
                ))}
                {!leads.data?.length && (
                  <p className="rounded-xl border p-4 text-sm text-muted-foreground">
                    No leads in your pipeline yet.
                  </p>
                )}
              </div>
            </section>

            <section className="space-y-4">
              <h2 className="text-lg font-semibold">Commissions and statements</h2>
              <RecordTable
                rows={commissions.data ?? []}
                columns={["id", "commission_amount_minor", "currency", "status", "created_at"]}
                empty="No commissions have been generated yet. Commissions are calculated from converted leads using the rate approved by OneCore."
                {...(workspace.data?.organization?.currency ? { currency: workspace.data.organization.currency } : {})}
              />
              <div className="overflow-x-auto rounded-xl border">
                <table className="w-full text-left text-sm">
                  <thead className="bg-muted/50">
                    <tr>
                      <th className="p-3">Statement period</th>
                      <th className="p-3">Commission entries</th>
                      <th className="p-3">Gross commission</th>
                    </tr>
                  </thead>
                  <tbody>
                    {statementRows.map((row) => (
                      <tr key={row.month} className="border-t">
                        <td className="p-3">{row.month}</td>
                        <td className="p-3">{row.count}</td>
                        <td className="p-3">{money(row.amount, row.currency)}</td>
                      </tr>
                    ))}
                    {!statementRows.length && (
                      <tr>
                        <td colSpan={3} className="p-4 text-sm text-muted-foreground">
                          Monthly statements will appear when commission records are generated.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="space-y-4">
              <h2 className="text-lg font-semibold">Payout requests</h2>
              {isManager && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    createPayout.mutate();
                  }}
                  className="grid gap-3 rounded-xl border bg-card p-4 md:grid-cols-2"
                >
                  <p className="text-sm text-muted-foreground md:col-span-2">
                    Available approved commission:{" "}
                    <strong>{money(availableMinor, workspace.data?.organization?.currency)}</strong>
                    . Enter the amount in minor units (for KES, 100 = KSh 1.00).
                  </p>
                  <Field
                    label="Payout amount (minor units)"
                    type="number"
                    value={payout.amount_minor}
                    onChange={(v) => setPayout({ ...payout, amount_minor: v })}
                  />
                  <Field
                    label="Verified payout destination reference"
                    value={payout.bank_account_reference}
                    onChange={(v) => setPayout({ ...payout, bank_account_reference: v })}
                  />
                  <Button
                    type="submit"
                    className="md:col-span-2"
                    disabled={
                      !payout.amount_minor ||
                      availableMinor <= 0 ||
                      Number(payout.amount_minor) !== availableMinor ||
                      !payout.bank_account_reference.trim() ||
                      createPayout.isPending
                    }
                  >
                    Request payout
                  </Button>
                </form>
              )}
              <RecordTable
                rows={payouts.data ?? []}
                columns={["id", "amount_minor", "currency", "status", "created_at"]}
                empty="No payout requests yet."
                {...(workspace.data?.organization?.currency ? { currency: workspace.data.organization.currency } : {})}
              />
            </section>

            <section className="space-y-4">
              <h2 className="text-lg font-semibold">Partner team</h2>
              {isManager && (
                <div className="grid gap-3 rounded-xl border bg-card p-4 md:grid-cols-3">
                  <Field
                    label="Team member email"
                    type="email"
                    value={invite.email}
                    onChange={(v) => setInvite({ ...invite, email: v })}
                  />
                  <label className="block text-sm">
                    Role
                    <select
                      className={inputClass}
                      value={invite.role}
                      onChange={(e) =>
                        setInvite({
                          ...invite,
                          role: e.target.value as "partner_manager" | "partner_staff",
                        })
                      }
                    >
                      <option value="partner_staff">Partner staff</option>
                      <option value="partner_manager">Partner manager</option>
                    </select>
                  </label>
                  <div className="flex items-end">
                    <Button
                      className="w-full"
                      disabled={!invite.email.trim() || createInvite.isPending}
                      onClick={() => createInvite.mutate()}
                    >
                      Create invitation
                    </Button>
                  </div>
                </div>
              )}
              {inviteToken && isManager && (
                <div className="rounded-lg border border-primary/30 bg-card p-3 text-sm">
                  <p className="font-medium">One-time invitation token</p>
                  <code className="mt-2 block break-all text-xs">{inviteToken}</code>
                  <Button
                    size="sm"
                    variant="outline"
                    className="mt-2"
                    onClick={() => navigator.clipboard.writeText(inviteToken)}
                  >
                    <Copy className="mr-2 size-3" />
                    Copy token
                  </Button>
                  <p className="mt-2 text-xs text-muted-foreground">
                    Share securely with the invited user. They must sign in using the invited email,
                    then open{" "}
                    <a
                      className="underline"
                      href={"/accept-invitation?token=" + encodeURIComponent(inviteToken)}
                    >
                      partner team invitation acceptance
                    </a>
                    .
                  </p>
                </div>
              )}
              <TeamTable
                rows={team.data ?? []}
                message={team.isLoading ? "Loading team members…" : "No active team members yet."}
              />
              {isManager && (
                <div className="space-y-2">
                  {(invitations.data ?? [])
                    .filter((item) => !item.accepted_at && !item.revoked_at)
                    .map((item) => (
                      <div
                        key={item.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3 text-sm"
                      >
                        <span>
                          {item.email} · {item.role} · expires{" "}
                          {new Date(item.expires_at).toLocaleDateString()}
                        </span>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => revokeInvite.mutate(item.id)}
                        >
                          Revoke
                        </Button>
                      </div>
                    ))}
                </div>
              )}
            </section>
          </div>
        )}
        <Button className="mt-8" variant="outline" onClick={logout}>
          <LogOut className="mr-2 size-4" />
          Sign out
        </Button>
      </Section>
    </SiteLayout>
  );
}

function Metric({ icon, label, value }: { icon: ReactNode; label: string; value: unknown }) {
  return (
    <div className="rounded-xl border bg-card p-4">
      <div className="flex items-center gap-2 text-muted-foreground">
        {icon}
        <span className="text-xs">{label}</span>
      </div>
      <p className="mt-2 text-xl font-semibold tabular-nums">{String(value ?? "—")}</p>
    </div>
  );
}
function Field({
  label,
  value,
  onChange,
  type = "text",
  required = true,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  required?: boolean;
}) {
  return (
    <label className="block text-sm">
      {label}
      <input
        type={type}
        required={required}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={inputClass}
      />
    </label>
  );
}
function RecordTable({
  rows,
  columns,
  empty,
  currency = "KES",
}: {
  rows: PartnerRecord[];
  columns: string[];
  empty: string;
  currency?: string;
}) {
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <table className="w-full min-w-[560px] text-left text-sm">
        <thead className="bg-muted/50">
          <tr>
            {columns.map((col) => (
              <th key={col} className="p-3 capitalize">
                {col.replaceAll("_", " ")}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-t">
              {columns.map((col) => (
                <td key={col} className="p-3">
                  {col === "created_at"
                    ? new Date(String(row.created_at)).toLocaleDateString()
                    : col === "commission_amount_minor" || col === "amount_minor"
                      ? money(
                          Number(row.payload[col] ?? 0),
                          String(row.payload.currency ?? currency),
                        )
                      : col === "status"
                        ? String(row.status).replaceAll("_", " ")
                        : col === "id"
                          ? row.id
                          : String(row.payload[col] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
          {!rows.length && (
            <tr>
              <td colSpan={columns.length} className="p-4 text-sm text-muted-foreground">
                {empty}
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
function TeamTable({
  rows,
  message = "No active team members yet.",
}: {
  rows: TeamMember[];
  message?: string;
}) {
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <table className="w-full text-left text-sm">
        <thead className="bg-muted/50">
          <tr>
            <th className="p-3">Name</th>
            <th className="p-3">Email</th>
            <th className="p-3">Role</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.user_id} className="border-t">
              <td className="p-3">{row.name}</td>
              <td className="p-3">{row.email}</td>
              <td className="p-3">{row.role.replaceAll("_", " ")}</td>
            </tr>
          ))}
          {!rows.length && (
            <tr>
              <td colSpan={3} className="p-4 text-sm text-muted-foreground">
                {message}
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
