import { useEffect, useMemo, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  RefreshCw,
  Plus,
  Database,
  ShieldCheck,
  Play,
  Upload,
  Download,
  KeyRound,
  Users,
  FileText,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { SiteLayout } from "@/components/site/SiteLayout";
import { WorkspaceSidebar } from "@/components/workspace/WorkspaceSidebar";
import { PageHero, Section, EmptyNotice } from "@/components/site/blocks";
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

type Action = { label: string; method?: string; path: string; body?: string };
type Resource = {
  id: string;
  label: string;
  endpoint: string | ((org: string) => string);
  createPath?: string;
  payload?: string;
  actions?: Action[];
};
type ModuleConfig = { title: string; description: string; resources: Resource[] };

const json = (value: unknown) => JSON.stringify(value, null, 2);

export function resolveWorkflowActionPath(template: string, targetId: string): string {
  const ids = targetId.split(",").map((value) => value.trim());
  if (template.includes("{id}") && !ids[0]) throw new Error("Enter the record ID");
  if (template.includes("{line_id}") && !ids[1])
    throw new Error("Enter statement ID and line ID separated by a comma");
  if (template.includes("{interview_id}") && !ids[1])
    throw new Error("Enter candidate ID and interview ID separated by a comma");
  if (template.includes("{payment_id}") && !(ids[1] || (!template.includes("{id}") && ids[0])))
    throw new Error("Enter payment ID, or student ID and payment ID separated by a comma");
  if (template.includes("{mark_id}") && !ids[1])
    throw new Error("Enter assessment ID and mark ID separated by a comma");
  return template
    .replace("{id}", encodeURIComponent(ids[0] ?? ""))
    .replace("{line_id}", encodeURIComponent(ids[1] ?? ""))
    .replace("{interview_id}", encodeURIComponent(ids[1] ?? ""))
    .replace("{mark_id}", encodeURIComponent(ids[1] ?? ""))
    .replace("{payment_id}", encodeURIComponent(ids[1] ?? ids[0] ?? ""));
}
const resource = (
  id: string,
  label: string,
  endpoint: string,
  createPath?: string,
  payload?: unknown,
  actions: Action[] = [],
): Resource => ({
  id,
  label,
  endpoint,
  createPath,
  payload: payload ? json(payload) : "{}",
  actions,
});
const modules: Record<string, ModuleConfig> = {
  website: {
    title: "Website & Digital Presence",
    description:
      "Manage your branded public website, pages, SEO and customer-owned public and staff domains. Existing OneCore staff, roles, permissions, branches and subscriptions remain unchanged.",
    resources: [
      resource(
        "settings",
        "Website identity, branding & SEO",
        "/website/settings",
        undefined,
        undefined,
        [
          {
            label: "Save website settings and publish state",
            method: "PUT",
            path: "/website/settings",
            body: json({
              site_name: "",
              tagline: "",
              logo_url: "",
              favicon_url: "",
              primary_color: "#173b67",
              accent_color: "#e6a23c",
              font_family: "system",
              contact_email: "",
              contact_phone: "",
              address: "",
              about: "",
              social_links: {},
              seo_title: "",
              seo_description: "",
              published: false,
            }),
          },
        ],
      ),
      resource(
        "pages",
        "Website pages & landing pages",
        "/website/pages",
        "/website/pages",
        {
          slug: "about",
          title: "About us",
          summary: "A short introduction",
          body: "Write your public page content here.",
          page_type: "content",
          published: false,
          sort_order: 10,
        },
        [
          {
            label: "Update selected page (enter its ID)",
            method: "PUT",
            path: "/website/pages/{id}",
            body: json({
              slug: "about",
              title: "About us",
              summary: "A short introduction",
              body: "Write your public page content here.",
              page_type: "content",
              published: false,
              sort_order: 10,
            }),
          },
          { label: "Delete selected page", method: "DELETE", path: "/website/pages/{id}" },
        ],
      ),
      resource(
        "domains",
        "Public website and staff portal domains",
        "/website/domains",
        "/website/domains",
        { hostname: "www.example.co.ke" },
        [
          { label: "Verify DNS ownership (enter domain ID)", path: "/website/domains/{id}/verify" },
          {
            label: "Remove domain (enter domain ID)",
            method: "DELETE",
            path: "/website/domains/{id}",
          },
        ],
      ),
    ],
  },
  billing: {
    title: "Billing & Subscriptions",
    description:
      "Manage subscriptions, invoice approvals, receivables, payables and payment records.",
    resources: [
      resource(
        "invoices",
        "Invoices",
        "/accounting/invoices",
        "/accounting/invoices",
        {
          invoice_type: "receivable",
          contact_id: 1,
          invoice_number: "INV-2026-001",
          issue_date: "2026-11-13",
          due_date: "2026-12-13",
          currency: "KES",
          control_account_id: 1,
          lines: [
            {
              description: "Service",
              quantity: "1",
              unit_price: "1000",
              account_id: 1,
              tax_rate: "0",
            },
          ],
        },
        [
          { label: "Submit for approval", path: "/accounting/invoices/{id}/submit-for-approval" },
          { label: "Post invoice", path: "/accounting/invoices/{id}/post" },
          { label: "Cancel invoice", path: "/accounting/invoices/{id}/cancel" },
          {
            label: "Record customer receipt (supplier invoices use verified settlement)",
            path: "/accounting/invoices/{id}/payments",
            body: json({
              payment_account_id: 1,
              amount: "1000.00",
              payment_date: "2026-11-13",
              reference: "BANK-REF",
              bank_statement_line_id: 1,
              idempotency_key: "replace-with-unique-key",
            }),
          },
          {
            label: "Approval decision",
            path: "/accounting/invoices/{id}/approval-decision",
            body: json({ decision: "approved", note: "Reviewed" }),
          },
          {
            label: "Create credit note",
            path: "/accounting/invoices/{id}/credit-notes",
            body: json({
              credit_note_number: "CN-001",
              issue_date: "2026-11-13",
              reason: "Approved credit",
              idempotency_key: "credit-note-001",
              lines: [{ invoice_line_id: 1, quantity: "1" }],
            }),
          },
          {
            label: "View customer statement (enter customer contact ID)",
            method: "GET",
            path:
              "/accounting/statements/customer/{id}?start_date=" +
              new Date().getFullYear() +
              "-01-01&end_date=" +
              new Date().toISOString().slice(0, 10),
          },
          {
            label: "View supplier statement (enter supplier ID)",
            method: "GET",
            path:
              "/accounting/statements/supplier/{id}?start_date=" +
              new Date().getFullYear() +
              "-01-01&end_date=" +
              new Date().toISOString().slice(0, 10),
          },
        ],
      ),
      resource("aging", "Receivables & Payables Aging", "/accounting/aging"),
      resource("plans", "Available Subscription Plans", "/subscription-plans"),
      resource(
        "subscription",
        "Current & Previous Subscriptions",
        "/subscriptions/current",
        "/subscriptions",
        { plan_id: 1, auto_renew: false },
        [{ label: "Cancel subscription", path: "/subscriptions/{id}/cancel" }],
      ),
      resource(
        "subscription-payments",
        "Subscription Payment Records",
        "/subscriptions/payments",
        "",
        {},
        [
          {
            label: "Submit payment reference",
            path: "/subscriptions/{id}/payments",
            body: json({
              method: "mpesa",
              external_reference: "REPLACE-MPESA-RECEIPT",
              idempotency_key: "replace-with-unique-key",
            }),
          },
        ],
      ),
    ],
  },
  finance: {
    title: "Finance & Accounting",
    description:
      "Use your chart of accounts, journals, financial statements, bank reconciliation and multi-currency controls.",
    resources: [
      resource(
        "accounts",
        "Chart of Accounts",
        "/accounting/accounts",
        "/accounting/accounts",
        {
          code: "1000",
          name: "Cash at Bank",
          account_type: "asset",
          category: "cash_and_cash_equivalents",
          description: "Operating bank account",
          parent_account_id: null,
          normal_balance: "debit",
          allow_posting: true,
          is_control_account: false,
        },
        [
          {
            label: "Update account metadata",
            method: "PATCH",
            path: "/accounting/accounts/{id}",
            body: json({
              category: "cash_and_cash_equivalents",
              description: "Operating bank account",
              parent_account_id: null,
              normal_balance: "debit",
              allow_posting: true,
              is_control_account: false,
              is_active: true,
            }),
          },
        ],
      ),
      resource(
        "journals",
        "Journal Creation & Posting",
        "/accounting/journals",
        "/accounting/journals",
        {
          entry_date: new Date().toISOString().slice(0, 10),
          reference: "JV-001",
          memo: "Opening journal",
          lines: [
            { account_id: 1, description: "Debit", debit: "1000.00", credit: "0" },
            { account_id: 2, description: "Credit", debit: "0", credit: "1000.00" },
          ],
        },
        [
          {
            label: "Approve pending journal (enter journal ID)",
            path: "/accounting/journals/{id}/approve",
          },
          {
            label: "Reject pending journal (enter journal ID)",
            path: "/accounting/journals/{id}/reject",
            body: json({ reason: "Rejected after independent review" }),
          },
          {
            label: "Reverse posted journal (enter journal ID)",
            path: "/accounting/journals/{id}/reverse",
            body: json({ reason: "Correct an approved posting error", entry_date: "2026-11-19" }),
          },
        ],
      ),
      resource(
        "budgets",
        "Budget Setup & Performance",
        "/accounting/budgets",
        "/accounting/budgets",
        {
          fiscal_period_id: 1,
          name: "FY2027 Operating Budget",
          lines: [
            { account_id: 1, branch_id: null, amount: "100000" },
            { account_id: 2, branch_id: null, amount: "50000" },
          ],
        },
        [
          { label: "Approve budget", path: "/accounting/budgets/{id}/approve" },
          {
            label: "View budget performance",
            method: "GET",
            path: "/accounting/budgets/{id}/performance",
          },
        ],
      ),
      resource("trial-balance", "Trial Balance", "/accounting/trial-balance"),
      resource("statements", "Financial Statements", "/accounting/financial-statements"),
      resource("cash-flow", "Cash Flow", "/accounting/cash-flow"),
      resource("tax-summary", "Tax Ledger Workpaper", "/accounting/statutory-tax-summary"),
      resource(
        "tax-registration",
        "KRA Taxpayer Registration",
        "/api/v1/tax/registration",
        undefined,
        undefined,
        [
          {
            label: "Submit taxpayer PIN and VAT registration for independent review",
            method: "PUT",
            path: "/api/v1/tax/registration",
            body: json({
              kra_pin: "A123456789Z",
              legal_name: "Legal organisation name",
              trade_name: "Trade name",
              vat_registered: true,
              vat_registration_number: "",
              integration_mode: "oscu",
              effective_from: new Date().toISOString(),
            }),
          },
          {
            label: "Approve taxpayer registration (different reviewer)",
            path: "/api/v1/tax/registration/{id}/approve",
          },
        ],
      ),
      resource(
        "tax-branches",
        "KRA Branch, Till & Device Registration",
        "/api/v1/tax/branches",
        undefined,
        undefined,
        [
          {
            label: "Register branch/till/device for review",
            method: "POST",
            path: "/api/v1/tax/branches",
            body: json({
              branch_id: "",
              kra_branch_code: "",
              device_serial: "",
              effective_from: new Date().toISOString(),
            }),
          },
          {
            label: "Approve branch/till/device registration (different reviewer)",
            path: "/api/v1/tax/branches/{id}/approve",
          },
          {
            label: "Initialize approved OSCU device against configured KRA sandbox",
            method: "POST",
            path: "/api/v1/tax/branches/{id}/initialize",
            body: json({}),
          },
        ],
      ),
      resource(
        "tax-codes",
        "Tax Classifications & VAT Codes",
        "/api/v1/tax/codes",
        undefined,
        undefined,
        [
          {
            label: "Create inactive tax classification",
            method: "POST",
            path: "/api/v1/tax/codes",
            body: json({
              code: "VAT16",
              name: "Standard rated VAT",
              kra_tax_category: "KRA_APPROVED_CATEGORY",
              kra_tax_type: "A",
              treatment: "standard_rated",
              rate: "16",
              calculation_mode: "exclusive",
              effective_from: new Date().toISOString(),
              effective_to: null,
              exemption_reason: "",
              output_tax_account_id: null,
              input_tax_account_id: null,
            }),
          },
          {
            label: "Approve tax classification (different reviewer)",
            path: "/api/v1/tax/codes/{id}/approve",
          },
        ],
      ),
      resource(
        "tax-item-mappings",
        "KRA Product & Service Item Mappings",
        "/api/v1/tax/items/mappings",
        undefined,
        undefined,
        [
          {
            label: "Map POS product or GL account to KRA item code",
            method: "POST",
            path: "/api/v1/tax/items/mappings",
            body: json({
              source_type: "pos_product",
              source_id: 1,
              tax_code_id: 1,
              kra_item_code: "KRA-ITEM-CODE",
              item_classification_code: "",
              item_name: "Mapped product or service",
              product_type: "goods",
              packaging_unit_code: "NT",
              package_quantity: "1",
              quantity_unit_code: "U",
              country_code: "KE",
              effective_from: new Date().toISOString(),
              effective_to: null,
            }),
          },
          {
            label: "Approve KRA item mapping (different reviewer)",
            path: "/api/v1/tax/items/mappings/{id}/approve",
          },
        ],
      ),
      resource(
        "tax-invoices",
        "Tax Invoice Snapshots — Sales, POS & AP",
        "/api/v1/tax/invoices",
        undefined,
        undefined,
        [
          {
            label: "Create immutable snapshot from posted accounting invoice or POS sale",
            method: "POST",
            path: "/api/v1/tax/invoices/from-source",
            body: json({
              source_type: "accounting_invoice",
              source_id: 1,
              customer_pin: "",
              customer_name: "",
              payment_type_code: "",
            }),
          },
          {
            label: "Queue snapshot for eTIMS (idempotent)",
            method: "POST",
            path: "/api/v1/tax/invoices/{id}/enqueue",
            body: json({}),
          },
        ],
      ),
      resource(
        "tax-notes",
        "Tax Credit & Debit Notes",
        "/api/v1/tax/credit-debit-notes",
        undefined,
        undefined,
        [
          {
            label: "Create note against a KRA-accepted original invoice",
            method: "POST",
            path: "/api/v1/tax/credit-debit-notes",
            body: json({
              invoice_snapshot_id: 1,
              note_type: "credit",
              note_number: "CN-001",
              reason: "Documented sales return or correction",
              subtotal: "100.00",
              tax_total: "16.00",
              idempotency_key: "tax-note-key-0001",
            }),
          },
          {
            label: "Approve tax note (different reviewer)",
            path: "/api/v1/tax/credit-debit-notes/{id}/approve",
          },
        ],
      ),
      resource(
        "tax-transmissions",
        "eTIMS Transmission Outbox",
        "/api/v1/tax/transmissions",
        undefined,
        undefined,
        [
          {
            label: "Submit queued invoice through approved KRA OSCU environment",
            method: "POST",
            path: "/api/v1/tax/transmissions/{id}/dispatch",
            body: json({}),
          },
        ],
      ),
      resource(
        "tax-periods",
        "VAT Periods & Close Controls",
        "/api/v1/tax/periods",
        "/api/v1/tax/periods",
        { period_code: "2026-01", start_date: "2026-01-01", end_date: "2026-01-31" },
        [
          { label: "Prepare and review VAT workpaper", path: "/api/v1/tax/periods/{id}/review" },
          { label: "Lock reviewed VAT period", path: "/api/v1/tax/periods/{id}/lock" },
        ],
      ),
      resource(
        "vat-workpaper",
        "VAT Workpaper & GL Reconciliation",
        "/api/v1/tax/reports/vat?start_date=2026-01-01&end_date=2026-12-31",
        undefined,
        undefined,
        [
          {
            label: "Reconcile VAT workpaper to mapped GL tax accounts",
            method: "GET",
            path: "/api/v1/tax/reconciliation?start_date=2026-01-01&end_date=2026-12-31",
          },
        ],
      ),
      resource(
        "fx-rates",
        "FX Rates",
        "/api/v1/accounting/fx/rates",
        "/api/v1/accounting/fx/rates",
        {
          currency: "USD",
          rate_date: "2026-11-13",
          units_per_base: "0.0076923077",
          source: "Treasury",
          reference: "FX-REF-001",
        },
      ),
      resource(
        "fx-postings",
        "Foreign Currency Postings",
        "/api/v1/accounting/fx/postings",
        "/api/v1/accounting/fx/postings",
        {
          rate_id: 1,
          entry_date: "2026-11-13",
          foreign_amount: "100",
          debit_account_id: 1,
          credit_account_id: 2,
          reference: "FX-001",
          memo: "USD transaction",
          idempotency_key: "fx-posting-001",
        },
      ),
      resource(
        "fx-revaluations",
        "FX Revaluations",
        "/api/v1/accounting/fx/revaluations",
        "/api/v1/accounting/fx/revaluations",
        {
          currency: "USD",
          valuation_date: "2026-11-13",
          closing_rate: "0.0076923077",
          closing_rate_source: "Central Bank",
          closing_rate_reference: "CBK-REF",
          fx_gain_account_id: 1,
          fx_loss_account_id: 2,
          positions: [
            {
              account_id: 3,
              position_type: "asset",
              foreign_balance: "100",
              carrying_base_amount: "13000",
            },
          ],
          idempotency_key: "fx-revalue-001",
        },
      ),
      resource(
        "bank-statements",
        "Bank Statements",
        "/accounting/bank-statements",
        "/accounting/bank-statements",
        {
          bank_account_id: 1,
          statement_reference: "BANK-001",
          start_date: "2026-11-01",
          end_date: "2026-11-30",
          opening_balance: "0",
          closing_balance: "0",
          lines: [
            {
              transaction_date: "2026-11-13",
              description: "Bank transaction",
              reference: "BANK-REF",
              amount: "1000.00",
            },
          ],
        },
        [
          {
            label: "Match statement line",
            path: "/accounting/bank-statements/{id}/match",
            body: json({ statement_line_id: 1, journal_line_id: 1 }),
          },
          { label: "Reconcile statement", path: "/accounting/bank-statements/{id}/reconcile" },
        ],
      ),
      resource(
        "bank-evidence",
        "Unmatched Bank Payment Evidence",
        "/accounting/bank-statements/unmatched",
      ),
      resource(
        "fiscal-periods",
        "Fiscal Periods",
        "/accounting/fiscal-periods",
        "/accounting/fiscal-periods",
        { code: "FY2026", start_date: "2026-01-01", end_date: "2026-12-31" },
        [
          {
            label: "Check close readiness",
            method: "GET",
            path: "/accounting/fiscal-periods/{id}/close-check",
          },
          { label: "Close fiscal period", path: "/accounting/fiscal-periods/{id}/close" },
        ],
      ),
      resource(
        "fx-settlements",
        "FX Settlements",
        "/api/v1/accounting/fx/settlements",
        "/api/v1/accounting/fx/settlements",
        {
          currency: "USD",
          settlement_date: "2026-11-13",
          position_type: "asset",
          foreign_amount: "100",
          carrying_base_amount: "13000",
          settlement_rate: "0.0076923077",
          settlement_rate_source: "Treasury",
          settlement_rate_reference: "TREASURY-REF",
          position_account_id: 1,
          bank_account_id: 2,
          fx_gain_account_id: 3,
          fx_loss_account_id: 4,
          reference: "FX-SET-001",
          memo: "USD receivable settlement",
          idempotency_key: "fx-settlement-001",
        },
      ),
      resource(
        "fixed-assets",
        "Fixed Assets",
        "/accounting/fixed-assets",
        "/accounting/fixed-assets",
        {
          asset_code: "FA-001",
          name: "Equipment",
          acquisition_date: "2026-11-13",
          cost: "100000",
          salvage_value: "10000",
          useful_life_months: 60,
          asset_account_id: 1,
          accumulated_depreciation_account_id: 2,
          depreciation_expense_account_id: 3,
          payment_account_id: 4,
        },
        [
          {
            label: "Run depreciation",
            path: "/accounting/fixed-assets/{id}/depreciation",
            body: json({ period_date: "2026-11-30", idempotency_key: "depreciation-001" }),
          },
        ],
      ),
      resource(
        "university-fee-structures",
        "University Fee Structures",
        "/education/finance/fee-structures",
        "/education/finance/fee-structures",
        {
          programme_id: 1,
          academic_year_id: 1,
          semester_id: 1,
          branch_id: null,
          code: "BSCIT-2027",
          name: "BSc IT 2027 Fee Structure",
          currency: "KES",
          lines: [
            {
              code: "TUITION",
              description: "Tuition fees",
              amount: "45000.00",
              revenue_account_id: 1,
              sort_order: 10,
            },
            {
              code: "REGISTRATION",
              description: "Registration fee",
              amount: "2500.00",
              revenue_account_id: 1,
              sort_order: 20,
            },
          ],
        },
        [
          {
            label: "Submit fee structure for approval (enter structure ID)",
            path: "/education/finance/fee-structures/{id}/submit",
          },
          {
            label: "Approve fee structure (enter structure ID)",
            path: "/education/finance/fee-structures/{id}/decision",
            body: json({ decision: "approve", note: "Fee schedule reviewed and approved" }),
          },
          {
            label: "Reject fee structure (enter structure ID)",
            path: "/education/finance/fee-structures/{id}/decision",
            body: json({ decision: "reject", note: "Fee schedule requires correction" }),
          },
        ],
      ),
      resource(
        "university-student-billing",
        "Student Billing & Invoices",
        "/education/finance/invoices",
        undefined,
        undefined,
        [
          {
            label: "Bill a student (enter student ID)",
            path: "/education/finance/billing/students/{id}/bill",
            body: json({
              fee_structure_id: 1,
              control_account_id: 1,
              issue_date: new Date().toISOString().slice(0, 10),
              due_date: new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10),
            }),
          },
          {
            label: "Approve student invoice (enter invoice ID)",
            path: "/accounting/invoices/{id}/approval-decision",
            body: json({ decision: "approved", note: "Student fee invoice reviewed" }),
          },
          {
            label: "Post approved student invoice (enter invoice ID)",
            path: "/accounting/invoices/{id}/post",
          },
        ],
      ),
      resource(
        "university-fee-payments",
        "Student Fee Payments & Receipts",
        "/education/finance/payments",
        "/education/finance/payments",
        {
          invoice_id: 1,
          amount: "10000.00",
          method: "mpesa",
          reference: "STK-PENDING-" + Date.now(),
          idempotency_key: "EDU-FEE-" + Date.now(),
          payment_account_id: 1,
          payment_date: new Date().toISOString().slice(0, 10),
        },
        [
          {
            label: "Request M-Pesa STK Push (enter payment ID)",
            path: "/education/finance/payments/{id}/mpesa-stk-push",
            body: json({ phone_number: "+254700000000" }),
          },
          {
            label: "Verify payment evidence (enter payment ID)",
            path: "/education/finance/payments/{id}/verify",
            body: json({
              payment_date: new Date().toISOString().slice(0, 10),
              bank_statement_line_id: null,
              verification_reference: "",
              note: "Verified against matched Safaricom settlement statement",
            }),
          },
          {
            label: "Post verified payment to accounting (enter payment ID)",
            path: "/education/finance/payments/{id}/post",
            body: json({ posting_date: new Date().toISOString().slice(0, 10) }),
          },
          {
            label: "View official receipt (enter payment ID)",
            method: "GET",
            path: "/education/finance/payments/{id}/receipt",
          },
        ],
      ),
      resource(
        "university-fee-reports",
        "Fee Collection, Balances & Arrears Reports",
        "/education/finance/reports/summary",
        undefined,
        undefined,
        [
          {
            label: "Filter by programme and academic year",
            method: "GET",
            path: "/education/finance/reports/summary?programme_id=1&academic_year_id=1",
          },
        ],
      ),
    ],
  },
  hr: {
    title: "HR & Payroll",
    description:
      "Employee administration, leave, attendance, payroll runs, statutory batches and payment controls.",
    resources: [
      resource(
        "candidates",
        "Recruitment & Applicant Tracking",
        "/hr/workforce/candidates",
        "/hr/workforce/candidates",
        {
          branch_id: null,
          employee_id: null,
          title: "Candidate — Finance Officer",
          payload: {
            candidate_name: "Candidate Name",
            email: "candidate@example.com",
            phone: "+254700000000",
            position_title: "Finance Officer",
            source: "website",
            resume_url: "https://files.example.test/resume.pdf",
            skills: ["accounting", "reconciliation"],
            expected_salary: "80000",
            notes: "Application notes",
          },
          employee_visible: false,
        },
        [
          {
            label: "Advance candidate stage",
            method: "POST",
            path: "/hr/workforce/candidates/{id}/transition",
            body: json({ status: "screening", reason: "Application reviewed" }),
          },
          {
            label: "Schedule candidate interview (candidate ID)",
            method: "POST",
            path: "/hr/workforce/candidates/{id}/interviews",
            body: json({
              scheduled_at: "",
              interviewer_user_ids: [],
              interview_type: "panel",
              location: "Head office",
              meeting_url: "https://meet.example.test/interview",
              notes: "Interview agenda",
            }),
          },
          {
            label: "Record interview outcome (candidate ID, interview ID)",
            method: "POST",
            path: "/hr/workforce/candidates/{id}/interviews/{interview_id}/outcome",
            body: json({ outcome: "passed", feedback: "Candidate meets the role requirements" }),
          },
        ],
      ),
      resource(
        "employees",
        "Employees",
        "/hr/employees",
        "/hr/employees",
        {
          employee_number: "EMP-001",
          first_name: "First",
          last_name: "Last",
          email: "employee@example.com",
          phone: "+254700000000",
          department: "Operations",
          department_record_id: null,
          job_title: "Officer",
          manager_employee_id: null,
          employment_type: "permanent",
          hire_date: "2026-01-01",
          base_salary: "50000",
          currency: "KES",
          recurring_allowances: {},
          recurring_benefits: {},
          pension_contribution: "0",
          scheduled_minutes_per_day: 480,
          scheduled_workdays_per_month: null,
          employment_status: "draft",
        },
        [
          {
            label: "Update employee profile (identity and contact fields)",
            method: "PATCH",
            path: "/hr/employees/{id}",
            body: json({
              first_name: "First",
              last_name: "Last",
              email: "employee@example.com",
              phone: "+254700000000",
              department: "Operations",
              job_title: "Senior Officer",
            }),
          },
          {
            label: "Assign or change reporting manager (enter manager employee ID)",
            method: "PATCH",
            path: "/hr/employees/{id}",
            body: json({ manager_employee_id: null }),
          },
          {
            label: "Assign or change department (enter department record ID)",
            method: "PATCH",
            path: "/hr/employees/{id}",
            body: json({ department_record_id: null }),
          },
          {
            label: "Submit employee for approval",
            path: "/hr/employees/{id}/employment-status",
            body: json({
              status: "pending_approval",
              reason: "Employee profile completed and submitted for independent approval",
            }),
          },
          {
            label: "Approve employee activation (different approver required)",
            path: "/hr/employees/{id}/employment-status",
            body: json({
              status: "active",
              reason: "Employee profile and onboarding requirements independently verified",
            }),
          },
          {
            label: "Set employee on probation",
            path: "/hr/employees/{id}/employment-status",
            body: json({ status: "on_probation", reason: "Probation period commenced" }),
          },
          {
            label: "Suspend employee access",
            path: "/hr/employees/{id}/employment-status",
            body: json({ status: "suspended", reason: "Approved HR suspension decision" }),
          },
          {
            label: "Submit employee offboarding request",
            path: "/hr/employees/{id}/offboarding",
            body: json({
              final_status: "resigned",
              final_working_date: "2026-11-30",
              reason: "Employee submitted a resignation letter",
              assets_to_return: ["Laptop", "Access card"],
            }),
          },
          {
            label: "Update evidence-backed employee tax profile",
            method: "PUT",
            path: "/hr/employees/{id}/tax-profile",
            body: json({
              tax_residency: "resident",
              monthly_insurance_premiums: "0.00",
              monthly_mortgage_interest: "0.00",
              monthly_post_retirement_medical_fund: "0.00",
              insurance_evidence_reference: "",
              mortgage_evidence_reference: "",
              post_retirement_medical_evidence_reference: "",
              non_taxable_for_paye_components: [],
              paye_exemption_evidence_reference: "",
            }),
          },
          {
            label: "Request leave",
            path: "/hr/employees/{id}/leave",
            body: json({
              leave_type: "annual",
              start_date: "2026-12-01",
              end_date: "2026-12-05",
              days: "5",
              reason: "Annual leave",
            }),
          },
          {
            label: "Add payroll adjustment",
            path: "/hr/employees/{id}/payroll-adjustments",
            body: json({
              adjustment_type: "earning",
              amount: "1000",
              effective_date: "2026-11-30",
              description: "Allowance",
              reason: "Approved adjustment",
              idempotency_key: "payroll-adjust-001",
            }),
          },
        ],
      ),
      resource(
        "my-offboarding",
        "My Offboarding Requests",
        "/hr/self-service/offboarding",
        undefined,
        undefined,
        [
          {
            label: "Submit resignation for HR approval",
            path: "/hr/self-service/offboarding",
            body: json({
              final_working_date: "2027-01-15",
              reason: "I am submitting my formal resignation",
            }),
          },
        ],
      ),
      resource("offboarding", "Employee Offboarding", "/hr/offboarding", undefined, undefined, [
        {
          label: "Approve or reject offboarding (independent approver)",
          path: "/hr/offboarding/{id}/decision",
          body: json({ decision: "approved", note: "Reviewed independently and approved" }),
        },
        {
          label: "Complete offboarding after final payroll is paid",
          path: "/hr/offboarding/{id}/complete",
          body: json({
            final_payroll_run_id: 1,
            leave_balance_reviewed: true,
            leave_balance_note: "Checked against approved leave policy",
            assets_returned: true,
            asset_return_note: "All listed assets returned or cleared",
            final_documents_reference: "private-file:employee-exit-pack",
          }),
        },
      ]),
      resource(
        "contracts",
        "Employment Contracts",
        "/hr/workforce/contracts",
        "/hr/workforce/contracts",
        {
          branch_id: null,
          employee_id: null,
          title: "Employment contract — Finance Officer",
          payload: {
            employment_type: "permanent",
            job_title: "Finance Officer",
            department: "Finance",
            start_date: "2026-12-01",
            end_date: "",
            agreed_salary: "85000",
            currency: "KES",
            signed_contract_url: "",
          },
          employee_visible: false,
        },
        [
          {
            label: "Issue contract for signature",
            path: "/hr/workforce/contracts/{id}/transition",
            body: json({
              status: "pending_signature",
              reason: "Contract reviewed and issued for signature.",
            }),
          },
          {
            label: "Record signed contract evidence",
            path: "/hr/workforce/contracts/{id}/signature",
            body: json({
              signed_contract_url: "https://files.example.test/contracts/signed.pdf",
              signed_at: "",
              signed_by: "Employee full name",
            }),
          },
          {
            label: "Activate signed contract",
            path: "/hr/workforce/contracts/{id}/transition",
            body: json({ status: "active", reason: "Signature evidence checked and approved." }),
          },
        ],
      ),
      resource("leave", "Leave Requests", "/hr/leave-requests", "", {}, [
        {
          label: "Approve or reject leave",
          path: "/hr/leave-requests/{id}/decision",
          body: json({ decision: "approved", note: "Approved" }),
        },
      ]),
      resource(
        "attendance",
        "Attendance",
        "/hr/attendance",
        "/hr/attendance",
        {
          employee_id: 1,
          work_date: "2026-11-13",
          clock_in: "2026-11-13T08:00:00+03:00",
          clock_out: "2026-11-13T17:00:00+03:00",
          break_minutes: 60,
          scheduled_minutes: 480,
          idempotency_key: "attendance-001",
        },
        [
          {
            label: "Approve or reject attendance",
            path: "/hr/attendance/{id}/decision",
            body: json({ decision: "approved", note: "Reviewed" }),
          },
        ],
      ),
      resource(
        "rule-sets",
        "Payroll Rule Sets",
        "/payroll/rule-sets",
        "/payroll/rule-sets",
        {
          effective_from: "2026-01-01",
          effective_to: null,
          currency: "KES",
          paye_bands: [],
          personal_relief: "0",
          pension_tax_deductible_limit: "0",
          nssf_tiers: [],
          shif_rate: "0",
          shif_minimum: "",
          housing_levy_employee_rate: "0",
          housing_levy_employer_rate: "0",
          insurance_relief_rate: "",
          insurance_relief_monthly_limit: "",
          mortgage_interest_monthly_limit: "",
          post_retirement_medical_monthly_limit: "",
          source_evidence: [],
        },
        [
          { label: "Submit rule set", path: "/payroll/rule-sets/{id}/submit" },
          { label: "Approve rule set", path: "/payroll/rule-sets/{id}/approve" },
        ],
      ),
      resource(
        "payroll-runs",
        "Payroll Preparation & Runs",
        "/payroll/runs",
        "/payroll/runs",
        {
          period_start: "2026-11-01",
          period_end: "2026-11-30",
          employee_ids: [1],
          idempotency_key: "payroll-run-001",
        },
        [
          { label: "Submit payroll for approval", path: "/payroll/runs/{id}/submit" },
          { label: "Approve payroll", path: "/payroll/runs/{id}/approve" },
          { label: "Load payslips", method: "GET", path: "/payroll/runs/{id}/payslips" },

          { label: "Post to accounting", path: "/payroll/runs/{id}/post-to-accounting" },
        ],
      ),
      resource(
        "payment-batches",
        "Payroll Payment Batches",
        "/payroll/payment-batches",
        "/payroll/payment-batches",
        { payroll_run_ids: [1], idempotency_key: "payroll-batch-001" },
        [
          { label: "Submit batch", path: "/payroll/payment-batches/{id}/submit" },
          { label: "Approve batch", path: "/payroll/payment-batches/{id}/approve" },
          { label: "Cancel batch", path: "/payroll/payment-batches/{id}/cancel" },
          {
            label: "Record confirmed settlements",
            path: "/payroll/payment-batches/{id}/settlements",
            body: json({ items: [{ payroll_run_id: 1, payment_reference: "BANK-REF-001" }] }),
          },
        ],
      ),
      resource(
        "payroll-bank-statements",
        "Payroll Bank Statements & Reconciliation",
        "/payroll/bank-statements",
        "/payroll/bank-statements/import",
        {
          lines: [
            {
              transaction_date: "2026-11-30",
              reference: "BANK-REF-001",
              amount: "50000",
              currency: "KES",
            },
          ],
        },
        [
          {
            label: "Resolve reconciliation exception (enter statement line ID)",
            path: "/payroll/bank-statements/{id}/resolve",
            body: json({ batch_item_id: 1, note: "Exact reference, amount and currency match" }),
          },
        ],
      ),
      resource(
        "payroll-accounting-mapping",
        "Payroll Accounting Mapping",
        "/payroll/accounting-mapping",
        undefined,
        undefined,
        [
          {
            label: "Save payroll ledger mappings",
            method: "PUT",
            path: "/payroll/accounting-mapping",
            body: json({
              salary_expense_account_id: 1,
              employer_contribution_expense_account_id: 2,
              net_payable_account_id: 3,
              paye_payable_account_id: 4,
              nssf_payable_account_id: 5,
              shif_payable_account_id: 6,
              housing_levy_payable_account_id: 7,
              pension_payable_account_id: 8,
              bank_account_id: 9,
              other_deductions_payable_account_id: null,
            }),
          },
        ],
      ),
      resource(
        "statutory",
        "Statutory Remittance Batches",
        "/api/v1/payroll/statutory-batches",
        "/api/v1/payroll/statutory-batches",
        { payroll_run_ids: [1], idempotency_key: "statutory-batch-001" },
        [
          { label: "Submit batch", path: "/api/v1/payroll/statutory-batches/{id}/submit" },
          { label: "Approve batch", path: "/api/v1/payroll/statutory-batches/{id}/approve" },
          {
            label: "Download statutory return schedule",
            method: "GET",
            path: "/api/v1/payroll/statutory-batches/{id}/return",
          },
          {
            label: "Record confirmed payment",
            path: "/api/v1/payroll/statutory-batches/{id}/record-payment",
            body: json({
              payment_reference: "BANK-REF",
              payment_date: "2026-11-30",
              paid_amount: "1000.00",
              bank_account_id: 1,
              paye_payable_account_id: 2,
              nssf_payable_account_id: 3,
              shif_payable_account_id: 4,
              housing_levy_payable_account_id: 5,
              pension_payable_account_id: 6,
            }),
          },
        ],
      ),
    ],
  },
  crm: {
    title: "CRM & Sales",
    description:
      "Manage contacts, leads, activities, quotes, orders, campaigns and sales forecasts.",
    resources: [
      resource("contacts", "Contacts", "/crm/contacts", "/crm/contacts", {
        full_name: "Customer Name",
        email: "customer@example.com",
        phone: "+254700000000",
        company: "Customer Company",
        notes: "",
      }),
      resource(
        "leads",
        "Leads & Pipeline",
        "/crm/leads",
        "/crm/leads",
        {
          title: "New opportunity",
          source: "website",
          stage: "new",
          estimated_value: "10000",
          currency: "KES",
          next_step: "Contact prospect",
        },
        [
          {
            label: "Update lead stage",
            method: "PATCH",
            path: "/crm/leads/{id}/stage",
            body: json({ stage: "qualified" }),
          },
        ],
      ),
      resource("activities", "Activities", "/crm/activities", "/crm/activities", {
        activity_type: "call",
        subject: "Follow up",
        notes: "Discuss proposal",
      }),
      resource(
        "quotes",
        "Quotes",
        "/crm/quotes",
        "/crm/quotes",
        {
          contact_id: 1,
          quote_number: "QT-001",
          currency: "KES",
          issue_date: "2026-11-13",
          valid_until: "2026-12-13",
          lines: [{ description: "Service", quantity: "1", unit_price: "1000", tax_rate: "0" }],
        },
        [
          { label: "Issue quote", path: "/crm/quotes/{id}/issue" },
          { label: "Accept quote", path: "/crm/quotes/{id}/accept" },
          {
            label: "Convert to order",
            path: "/crm/quotes/{id}/convert-to-order",
            body: json({ order_number: "SO-001" }),
          },
        ],
      ),
      resource("orders", "Sales Orders", "/crm/orders"),
      resource("campaigns", "Campaigns", "/crm/campaigns", "/crm/campaigns", {
        campaign_number: "CMP-001",
        name: "Campaign",
        channel: "email",
        message: "Campaign message",
      }),
      resource("forecast", "Sales Forecast", "/crm/forecast"),
    ],
  },
  inventory: {
    title: "Inventory Management",
    description:
      "Manage products, stock movements, warehouses, transfers, reservations, stocktakes and replenishment.",
    resources: [
      resource(
        "products",
        "Products",
        "/inventory/products",
        "/inventory/products",
        {
          sku: "SKU-001",
          name: "Product",
          description: "",
          unit: "unit",
          sale_price: "100",
          cost_price: "70",
          tax_rate: "0",
        },
        [
          {
            label: "Update cost price",
            method: "PATCH",
            path: "/inventory/products/{id}/cost-price",
            body: json({ cost_price: "70.00" }),
          },
          {
            label: "Update tax rate",
            method: "PATCH",
            path: "/inventory/products/{id}/tax-rate",
            body: json({ tax_rate: "16.0000" }),
          },
        ],
      ),
      resource("stock", "Stock Balances", "/inventory/stock", "", {}, [
        {
          label: "Set reorder rule",
          method: "PUT",
          path: "/inventory/reorder-rules",
          body: json({
            warehouse_id: 1,
            product_id: 1,
            minimum_quantity: "5",
            maximum_quantity: "50",
            lead_time_days: 7,
          }),
        },
      ]),
      resource("movements", "Stock Movements", "/inventory/movements", "/inventory/movements", {
        product_id: 1,
        movement_type: "adjustment",
        quantity_delta: "1",
        reference: "ADJ-001",
        idempotency_key: "stock-movement-001",
      }),
      resource("warehouses", "Warehouses", "/inventory/warehouses", "/inventory/warehouses", {
        branch_id: "REPLACE-WITH-BRANCH-ID",
        code: "MAIN",
        name: "Main Warehouse",
      }),
      resource(
        "transfers",
        "Stock Transfers",
        "/inventory/transfers",
        "/inventory/transfers",
        {
          source_warehouse_id: 1,
          destination_warehouse_id: 2,
          lines: [{ product_id: 1, quantity: "1" }],
        },
        [
          {
            label: "Dispatch transfer",
            path: "/inventory/transfers/{id}/dispatch",
            body: json({ reference: "TR-001" }),
          },
          { label: "Receive transfer", path: "/inventory/transfers/{id}/receive" },
        ],
      ),
      resource(
        "reservations",
        "Reservations",
        "/inventory/reservations",
        "/inventory/reservations",
        {
          product_id: 1,
          warehouse_id: 1,
          source_type: "sales_order",
          source_reference: "SO-001",
          quantity: "1",
          expires_at: "2026-11-14T00:00:00Z",
          idempotency_key: "reservation-001",
        },
        [
          { label: "Consume reservation", path: "/inventory/reservations/{id}/consume" },
          { label: "Release reservation", path: "/inventory/reservations/{id}/release" },
        ],
      ),
      resource(
        "batches",
        "Inventory Batches",
        "/inventory/batches",
        "/inventory/batches/receive",
        {
          product_id: 1,
          warehouse_id: 1,
          lot_number: "BATCH-001",
          quantity: "10",
          unit_cost: "70",
          idempotency_key: "batch-receipt-001",
        },
        [
          {
            label: "Issue batch stock",
            path: "/inventory/batches/issue",
            body: json({
              product_id: 1,
              warehouse_id: 1,
              quantity: "1",
              method: "FEFO",
              idempotency_key: "batch-issue-001",
            }),
          },
          {
            label: "Set batch status",
            method: "PATCH",
            path: "/inventory/batches/{id}/status",
            body: json({ status: "quarantined", reason: "Quality hold" }),
          },
        ],
      ),
      resource(
        "stocktakes",
        "Stocktakes",
        "/inventory/stocktakes",
        "/inventory/stocktakes",
        {
          warehouse_id: 1,
          note: "Monthly count",
          lines: [{ product_id: 1, counted_quantity: "10" }],
        },
        [{ label: "Approve stocktake", path: "/inventory/stocktakes/{id}/approve" }],
      ),
      resource("replenishment", "Replenishment", "/inventory/replenishment", "", {}, [
        {
          label: "Draft replenishment requisitions",
          path: "/inventory/replenishment/draft-requisitions",
          body: json({ idempotency_key: "replenishment-draft-001" }),
        },
      ]),
      resource(
        "price-lists",
        "Price Lists",
        "/inventory/price-lists",
        "/inventory/price-lists",
        {
          name: "Retail Price List",
          currency: "KES",
          branch_id: null,
          starts_at: null,
          ends_at: null,
        },
        [
          {
            label: "Set price list prices",
            method: "PUT",
            path: "/inventory/price-lists/{id}/prices",
            body: json({
              prices: [{ product_id: 1, unit_price: "100.00", promotion_percent: "0" }],
            }),
          },
        ],
      ),
      resource("valuation", "Inventory Valuation", "/inventory/valuation"),
      resource("forecast", "Demand Forecast", "/inventory/forecast"),
      resource("dashboard", "Warehouse Dashboard", "/inventory/dashboard"),
      resource("alerts", "Inventory Alerts", "/inventory/alerts"),
    ],
  },
  pos: {
    title: "Point of Sale",
    description:
      "Operate retail shifts, catalogue, customers, device approvals, settlement and reconciliation.",
    resources: [
      resource("catalog", "POS Catalogue", "/pos/catalog"),
      resource(
        "current",
        "Current Shift",
        "/pos/shifts/current",
        "/pos/shifts/open",
        { branch_id: "REPLACE-WITH-BRANCH-ID", opening_cash: "0" },
        [
          {
            label: "Close shift after cash count",
            path: "/pos/shifts/{id}/close",
            body: json({
              closing_cash: "0.00",
              cash_count: {
                "1": 0,
                "5": 0,
                "10": 0,
                "20": 0,
                "40": 0,
                "50": 0,
                "100": 0,
                "200": 0,
                "500": 0,
                "1000": 0,
              },
              note: "Counted and reconciled",
            }),
          },
          {
            label: "Approve or reject closed shift",
            path: "/pos/shifts/{id}/review",
            body: json({ decision: "approve", note: "Reconciled and independently checked" }),
          },
          {
            label: "Get shift cash reconciliation",
            method: "GET",
            path: "/pos/shifts/{id}/reconciliation",
          },
          {
            label: "Record cash in, cash out or safe drop",
            path: "/pos/shifts/{id}/cash-movements",
            body: json({
              movement_type: "cash_in",
              amount: "100.00",
              reason: "Documented till float adjustment",
              reference: "FLOAT-001",
              idempotency_key: "replace-with-unique-key",
            }),
          },
        ],
      ),
      resource("report", "POS Operations Report", "/pos/operations/report"),
      resource(
        "devices",
        "POS Devices",
        "/pos/devices",
        "/pos/devices/register",
        {
          device_key: "REPLACE-WITH-UNIQUE-DEVICE-KEY",
          branch_id: "REPLACE-WITH-BRANCH-ID",
          name: "POS Terminal",
          platform: "browser",
        },
        [
          { label: "Approve device", path: "/pos/devices/{id}/approve" },
          { label: "Revoke device", path: "/pos/devices/{id}/revoke" },
        ],
      ),
      resource(
        "card-terminals",
        "Card Payment Terminals",
        "/pos/card-terminals",
        "/pos/card-terminals",
        {
          branch_id: "REPLACE-WITH-BRANCH-ID",
          name: "Main card terminal",
          provider: "REPLACE-WITH-CONFIGURED_PROVIDER",
          terminal_id: "PROVIDER-TERMINAL-ID",
          currency: "KES",
          active: true,
        },
        [
          {
            label: "Deactivate terminal",
            method: "PATCH",
            path: "/pos/card-terminals/{id}",
            body: json({ active: false }),
          },
          {
            label: "Reactivate terminal",
            method: "PATCH",
            path: "/pos/card-terminals/{id}",
            body: json({ active: true }),
          },
        ],
      ),
      resource("refunds", "POS Refunds & Reconciliation", "/pos/refunds", "", {}, [
        {
          label: "Verify cash refund disbursement",
          path: "/pos/refunds/{id}/verify-cash-disbursement",
          body: json({
            cash_movement_id: 1,
            evidence_note: "Verified against recorded till cash-out movement",
          }),
        },
        {
          label: "Execute physical card-terminal refund",
          path: "/pos/refunds/{id}/terminal/execute",
          body: json({ idempotency_key: "replace-with-unique-refund-key", original_payment_id: 1 }),
        },
        {
          label: "Check card-terminal refund status",
          method: "GET",
          path: "/pos/refunds/{id}/terminal/status",
        },
        {
          label: "Verify bank refund settlement",
          path: "/pos/refunds/{id}/verify-settlement",
          body: json({
            provider_reference: "CONFIRMED-EXTERNAL-REFERENCE",
            bank_statement_line_id: 1,
            evidence_note: "Matched against imported bank statement line",
          }),
        },
      ]),
      resource("payments", "POS Payments & Settlement", "/pos/payments", "", {}, [
        {
          label: "Authorize at card terminal",
          path: "/pos/payments/{id}/terminal/authorize",
          body: json({}),
        },
        {
          label: "Check card terminal status",
          method: "GET",
          path: "/pos/payments/{id}/terminal/status",
        },
        { label: "Cancel pending card transaction", path: "/pos/payments/{id}/terminal/cancel" },
        {
          label: "Reconcile bank transfer against imported statement",
          path: "/pos/payments/{id}/verify-settlement",
          body: json({
            provider_reference: "CONFIRMED-EXTERNAL-REFERENCE",
            bank_statement_line_id: 1,
            evidence_note: "Matched against imported bank statement line",
          }),
        },
      ]),
      resource("customers", "POS Customers", "/pos/customers", "/pos/customers", {
        full_name: "Customer",
        phone: "+254700000000",
        email: "customer@example.com",
      }),
      resource("conflicts", "Offline Conflicts", "/pos/conflicts", "", {}, [
        {
          label: "Resolve offline conflict",
          path: "/pos/conflicts/{id}/resolve",
          body: json({ decision: "accept_server", note: "Reviewed with server data" }),
        },
      ]),
      resource(
        "sales",
        "Sales Transactions",
        "/pos/sales",
        "/pos/sync",
        {
          client_transaction_id: "pos-sale-000001",
          shift_id: 1,
          branch_id: "REPLACE-WITH-BRANCH-ID",
          customer_id: null,
          loyalty_points_redeemed: 0,
          currency: "KES",
          offline_created_at: "2026-11-13T10:00:00+03:00",
          lines: [{ product_id: 1, quantity: "1", discount_percent: "0" }],
          payments: [{ method: "cash", amount: "100.00", provider_reference: "" }],
        },
        [
          {
            label: "Create return",
            path: "/pos/sales/{id}/returns",
            body: json({
              client_return_id: "pos-return-000001",
              reason: "Customer returned damaged item",
              lines: [{ sale_line_id: 1, quantity: "1" }],
              refunds: [{ method: "cash", amount: "100.00", provider_reference: "REFUND-001" }],
            }),
          },
        ],
      ),
      resource("loyalty", "Loyalty Reward Policy", "/pos/loyalty/reward-policy", "", {}, [
        {
          label: "Save reward policy",
          method: "PUT",
          path: "/pos/loyalty/reward-policy",
          body: json({
            earn_points_per_100_units: 1,
            points_per_currency_unit: 100,
            max_redemption_percent: "50.00",
            is_active: true,
          }),
        },
      ]),
      resource("sync", "Offline Sync Monitor", "/pos/sync/monitor"),
      resource("shift-reconciliation", "Shift Reconciliation", "/pos/shifts/current"),
    ],
  },
  procurement: {
    title: "Procurement",
    description:
      "Supplier management, requisitions, purchase orders, goods receiving, settlements and reconciliation.",
    resources: [
      resource("suppliers", "Suppliers", "/procurement/suppliers", "/procurement/suppliers", {
        name: "Supplier",
        email: "supplier@example.com",
        phone: "+254700000000",
        tax_pin: "",
      }),
      resource(
        "orders",
        "Purchase Orders",
        "/procurement/orders",
        "/procurement/orders",
        {
          supplier_id: 1,
          currency: "KES",
          notes: "",
          lines: [{ product_id: 1, quantity: "1", unit_cost: "1000" }],
        },
        [
          { label: "Approve order", path: "/procurement/orders/{id}/approve" },
          {
            label: "Cancel order",
            path: "/procurement/orders/{id}/cancel",
            body: json({ reason: "Supplier or business requirement changed" }),
          },
          {
            label: "Create goods receipt",
            path: "/procurement/orders/{id}/goods-receipts",
            body: json({
              lines: [{ line_id: 1, quantity: "1", idempotency_key: "replace-with-unique-key" }],
            }),
          },
        ],
      ),
      resource(
        "rfqs",
        "Requests for Quotation (RFQs)",
        "/procurement/orders",
        "/procurement/rfqs",
        {
          closing_date: "2026-12-15T17:00:00Z",
          notes: "Request supplier pricing and delivery terms",
          supplier_ids: [1, 2],
          lines: [{ product_id: 1, quantity: "10" }],
        },
        [
          {
            label: "Compare supplier quotations",
            method: "GET",
            path: "/procurement/rfqs/{id}/comparison",
          },
          {
            label: "Award quotation and create draft PO",
            path: "/procurement/rfqs/{id}/quotes/{line_id}/award",
          },
        ],
      ),
      resource(
        "supplier-invoices",
        "Supplier Invoice Matching",
        "/procurement/orders",
        "/procurement/supplier-invoices",
        {
          supplier_id: 1,
          purchase_order_id: 1,
          invoice_number: "SUP-INV-001",
          invoice_date: "2026-11-14",
          currency: "KES",
          tax_total: "0",
          lines: [{ purchase_order_line_id: 1, quantity: "1", unit_cost: "1000" }],
        },
        [
          {
            label: "Integrate matched invoice to accounts payable",
            path: "/procurement/supplier-invoices/{id}/integrate-to-ap",
          },
        ],
      ),
      resource(
        "requisitions",
        "Requisitions",
        "/procurement/requisitions",
        "/procurement/requisitions",
        {
          justification: "Office supplies required for operations",
          lines: [{ product_id: 1, quantity: "1" }],
        },
        [
          { label: "Submit requisition", path: "/procurement/requisitions/{id}/submit" },
          { label: "Approve requisition", path: "/procurement/requisitions/{id}/approve" },
          {
            label: "Reject requisition",
            path: "/procurement/requisitions/{id}/reject",
            body: json({ reason: "Rejected" }),
          },
        ],
      ),
      resource("receipts", "Goods Receipts", "/procurement/goods-receipts"),
      resource(
        "settlements",
        "Supplier Settlements",
        "/procurement/supplier-settlements",
        "/procurement/supplier-settlements",
        {
          supplier_id: 1,
          payment_account_id: 1,
          payment_date: "2026-11-13",
          provider: "bank_transfer",
          provider_reference: "BANK-REF",
          reference: "SUP-PAY-001",
          idempotency_key: "supplier-settlement-001",
          allocations: [{ invoice_id: 1, amount: "1000.00" }],
        },
        [
          {
            label: "Find eligible imported bank evidence",
            method: "GET",
            path: "/procurement/supplier-settlements/{id}/bank-evidence",
          },
          {
            label: "Verify bank/manual supplier settlement (enter evidence line ID)",
            path: "/procurement/supplier-settlements/{id}/verify",
            body: json({
              provider_reference: "",
              bank_statement_line_id: 1,
              verification_note: "Matched against imported bank statement",
            }),
          },
          {
            label: "Verify M-Pesa settlement after successful callback",
            path: "/procurement/supplier-settlements/{id}/verify",
            body: json({
              provider_reference: "MPESA-RECEIPT",
              verification_note: "Provider callback confirmed successful B2C settlement",
            }),
          },
        ],
      ),
      resource(
        "supplier-statements",
        "Supplier Statements",
        "/procurement/supplier-statements",
        "/procurement/supplier-statements",
        {
          supplier_id: 1,
          statement_reference: "STMT-001",
          start_date: "2026-11-01",
          end_date: "2026-11-30",
          opening_balance: "0",
          closing_balance: "0",
          lines: [
            {
              transaction_date: "2026-11-13",
              description: "Supplier statement line",
              reference: "STMT-LINE-001",
              amount: "1000.00",
            },
          ],
        },
        [
          {
            label: "Match supplier statement line",
            path: "/procurement/supplier-statements/{id}/lines/{line_id}/match",
            body: json({ invoice_id: 1 }),
          },
          {
            label: "Reconcile supplier statement",
            path: "/procurement/supplier-statements/{id}/reconcile",
          },
        ],
      ),
      resource(
        "delegations",
        "Approval Delegations",
        "/procurement/approval-delegations",
        "/procurement/approval-delegations",
        {
          principal_user_id: 1,
          delegate_user_id: 2,
          starts_at: "2026-11-13T00:00:00Z",
          ends_at: "2026-11-20T00:00:00Z",
          reason: "Temporary leave cover",
        },
      ),
      resource(
        "reconciliation",
        "Procurement Reconciliation",
        "/procurement/accounting-reconciliation",
      ),
      resource("supplier-performance", "Supplier Performance", "/procurement/supplier-performance"),
    ],
  },
  documents: {
    title: "Files & Document Management",
    description:
      "Private organization folders and files with malware scanning, controlled downloads and expiring share links.",
    resources: [
      resource(
        "files",
        "Files & Folders",
        "/files",
        "/files/folders",
        { name: "New folder", parent_id: null },
        [
          { label: "Download file", method: "GET", path: "/files/{id}/download" },
          { label: "List file versions", method: "GET", path: "/files/{id}/versions" },
          {
            label: "Rename or move",
            method: "PATCH",
            path: "/files/{id}",
            body: json({ name: "renamed-document.pdf", parent_id: null }),
          },
          {
            label: "Create expiring share",
            path: "/files/{id}/shares",
            body: json({ expires_in_hours: 24, max_downloads: 1 }),
          },
          { label: "Delete file or folder", method: "DELETE", path: "/files/{id}" },
        ],
      ),
      resource("shares", "Active & Revoked Shares", "/files/shares", "", {}, [
        { label: "Revoke share", path: "/files/shares/{id}/revoke" },
      ]),
    ],
  },
  reports: {
    title: "Reports & Analytics",
    description:
      "Live tenant reports, financial statements, forecasts, operational summaries and audit history.",
    resources: [
      resource("audit", "Audit History", "/operations/audit?limit=200"),
      resource("statements", "Financial Statements", "/accounting/financial-statements"),
      resource("aging", "Invoice Aging", "/accounting/aging"),
      resource("inventory", "Inventory Valuation", "/inventory/valuation"),
      resource("pos", "POS Operations", "/pos/operations/report"),
      resource("campaign-roi", "Campaign ROI", "/crm/campaigns/roi"),
      resource("forecast", "Advanced Sales Forecast", "/crm/forecast/advanced"),
      resource("supplier-performance", "Supplier Performance", "/procurement/supplier-performance"),
    ],
  },
  developer: {
    title: "Developer API Credentials & Webhooks",
    description:
      "Issue scoped API keys, configure signed HTTPS webhooks, inspect delivery history and retry failed events.",
    resources: [
      {
        id: "keys",
        label: "API Keys",
        endpoint: (org) => `/developer/api-keys?organization_id=${encodeURIComponent(org)}`,
        createPath: "/developer/api-keys",
        payload: json({
          organization_id: Number(getActiveOrganizationId()),
          name: "Integration key",
          environment: "sandbox",
          scopes: ["organization:read"],
          expires_in_days: 90,
        }),
        actions: [
          { label: "Revoke API key", path: "/developer/api-keys/{id}/revoke" },
          { label: "View usage", method: "GET", path: "/developer/api-keys/{id}/usage" },
        ],
      },
      {
        id: "webhooks",
        label: "Developer Webhooks",
        endpoint: (org) => "/developer/webhooks?organization_id=" + encodeURIComponent(org),
        createPath: "/portals/developers/records/webhook",
        payload: json({
          organization_id: Number(getActiveOrganizationId()),
          visibility: "organization",
          payload: {
            name: "ERP event receiver",
            endpoint_url: "https://api.example.com/webhooks/onecore",
            events: ["organization.updated"],
          },
        }),
        actions: [
          {
            label: "Activate webhook and issue signing secret",
            path: "/developer/webhooks/{id}/activate",
          },
          { label: "Rotate signing secret", path: "/developer/webhooks/{id}/rotate-secret" },
          { label: "Deactivate webhook", path: "/developer/webhooks/{id}/deactivate" },
          {
            label: "View delivery attempts",
            method: "GET",
            path: "/developer/webhooks/{id}/deliveries",
          },
          { label: "Send test event", path: "/developer/webhooks/{id}/test" },
        ],
      },
      resource(
        "monitoring",
        "Application Monitoring",
        (org) => "/developer/overview?organization_id=" + encodeURIComponent(org),
      ),
      resource(
        "integration-docs",
        "Integrations & Developer Documentation",
        "/developer/documentation",
      ),
    ],
  },
  "customer-admin": {
    title: "Customer Administration",
    description:
      "Manage organization members, role assignments, branch access, invitations, audit history and organization configuration.",
    resources: [
      resource("role-permissions", "Role Permissions", "/workspace/permissions/roles"),
      resource(
        "member-overrides",
        "Individual Permission Overrides",
        "/workspace/permissions/overrides",
      ),
      resource("members", "Organization Members", "/members", "", {}, [
        {
          label: "Update member role and access",
          method: "PATCH",
          path: "/members/{id}",
          body: json({ role: "viewer", branch_scope: "*", is_active: true }),
        },
      ]),
      resource(
        "invitations",
        "Invitations",
        "/invitations",
        "/invitations",
        { email: "new.member@example.com", role: "staff", branch_scope: "*" },
        [{ label: "Revoke invitation", method: "DELETE", path: "/invitations/{id}" }],
      ),
      resource("branches", "Branches", "/branches", "/branches", {
        code: "BR-01",
        name: "New Branch",
        address: "",
      }),
      resource("module-activation", "Module Activation", "/workspace/modules"),
      resource(
        "domains",
        "Organization Domains",
        "/domains",
        "/domains",
        { hostname: "portal.example.com" },
        [
          { label: "Verify DNS", path: "/domains/{id}/verify" },
          { label: "Set as primary", path: "/domains/{id}/primary" },
        ],
      ),
      resource("organization-audit", "Organization Audit Trail", "/operations/audit"),
    ],
  },
  "platform-admin": {
    title: "OneCore Platform Administration",
    description:
      "Restricted platform-wide controls for organization and user lifecycle, subscriptions, plans, audit and operational overview.",
    resources: [
      resource("overview", "Platform Overview", "/admin/platform/overview"),
      resource("organizations", "Customer Organizations", "/admin/platform/organizations", "", {}, [
        {
          label: "Suspend or reactivate organization",
          method: "PATCH",
          path: "/admin/platform/organizations/{id}/status",
          body: json({ is_active: false, reason: "Compliance review" }),
        },
      ]),
      resource("users", "Platform Users", "/admin/platform/users", "", {}, [
        {
          label: "Suspend or reactivate user",
          method: "PATCH",
          path: "/admin/platform/users/{id}/status",
          body: json({ is_active: false, reason: "Security review" }),
        },
      ]),
      resource("subscriptions", "Customer Subscriptions", "/admin/platform/subscriptions"),
      resource(
        "plans",
        "Subscription Plans",
        "/admin/platform/subscription-plans",
        "/admin/platform/subscription-plans",
        {
          code: "standard",
          name: "Standard",
          description: "Standard plan",
          amount: "2500",
          currency: "KES",
          interval: "monthly",
          entitlements: { modules: ["crm", "finance"], max_users: 10 },
          is_active: true,
        },
      ),
      resource("audit", "Platform Audit Log", "/admin/platform/audit"),
    ],
  },
  school: {
    title: "Education Management",
    description:
      "Integrated school and higher-education operations: admissions, student information, academic records, examinations, fees and student services.",
    resources: [
      resource("students", "Students", "/school/learners", undefined, {
        admission_number: "ADM-001",
        first_name: "Student",
        last_name: "Name",
        date_of_birth: "2015-01-01",
        gender: "unspecified",
        class_id: 1,
        guardian_name: "Guardian",
        guardian_phone: "+254700000000",
      }),
      resource(
        "admissions",
        "Admissions",
        "/school/dashboard",
        "/school/admissions",
        {
          applicant_name: "Applicant Name",
          date_of_birth: "2015-01-01",
          entry_class: "Grade 1",
          guardian_name: "Guardian",
          guardian_phone: "+254700000000",
        },
        [],
      ),
      resource("classes", "Classes & Streams", "/school/classes", "/school/classes", {
        name: "Grade 1",
        stream: "A",
        academic_year: "2027",
        capacity: 40,
        teacher_id: 1,
      }),
      resource("attendance", "Student Attendance", "/school/attendance", "/school/attendance", {
        class_id: 1,
        attendance_date: "2026-11-14",
        entries: [{ student_id: 1, status: "present", note: "" }],
      }),
      resource(
        "guardian-links",
        "Guardian Links",
        "/school/guardian/portal",
        "/school/guardians/links",
        { learner_id: 1, guardian_user_id: 1, relationship: "parent" },
      ),
      resource(
        "assessments",
        "Assessments & Results",
        "/school/assessments",
        "/school/assessments",
        {
          name: "End term assessment",
          class_id: 1,
          subject_id: 1,
          assessment_date: "2026-11-14",
          maximum_score: 100,
          results: [{ student_id: 1, score: 0, remarks: "" }],
        },
        [{ label: "Publish results", path: "/school/assessments/{id}/publish" }],
      ),
      resource("fee-reconciliation", "Fee Reconciliation", "/school/reconciliation"),
      resource(
        "exam-timetables",
        "Exam Timetables & Seating",
        "/school/exam-timetables",
        "/school/exam-timetables",
        {
          name: "Term 1 examinations",
          academic_year: "2027",
          starts_on: "2027-03-01",
          ends_on: "2027-03-12",
          sessions: [],
        },
        [{ label: "Publish examination timetable", path: "/school/exam-timetables/{id}/publish" }],
      ),
      resource(
        "report-cards",
        "Report Cards & Approval",
        "/school/dashboard",
        "/school/report-cards",
        { learner_id: 1, academic_year: "2027", term: "Term 1", subjects: [], teacher_comment: "" },
        [
          { label: "Submit report card", path: "/school/report-cards/{id}/submit" },
          {
            label: "Approve or return report card",
            path: "/school/report-cards/{id}/decision",
            body: json({ decision: "approved", note: "Reviewed by academic office" }),
          },
        ],
      ),
      resource("fee-charges", "Fee Charges", "/school/reconciliation", "/school/fees/charges", {
        learner_id: 1,
        charge_code: "TUITION",
        description: "Term tuition",
        amount: "10000",
        currency: "KES",
        due_date: "2027-01-15",
      }),
      resource(
        "fee-payments",
        "Fee Payments & Allocation",
        "/school/reconciliation",
        "/school/fees/payments",
        {
          learner_id: 1,
          amount: "10000",
          currency: "KES",
          method: "mpesa",
          reference: "MPESA-REF",
          received_at: "2027-01-10T10:00:00+03:00",
        },
        [
          {
            label: "Allocate payment",
            path: "/school/fees/payments/{id}/allocate",
            body: json({ allocations: [{ charge_id: 1, amount: "10000" }] }),
          },
        ],
      ),
      resource(
        "guardians",
        "Guardian Links",
        "/school/guardian/portal",
        "/school/guardians/links",
        { learner_id: 1, guardian_user_id: 1, relationship: "parent" },
      ),
      resource("staff", "School Staff Profiles", "/school/staff/portal", "/school/staff/profiles", {
        user_id: 1,
        staff_number: "TCH-001",
        role: "teacher",
        subjects: [],
        classes: [],
      }),
      resource(
        "curriculum",
        "Curriculum & Learning Outcomes",
        "/school/curriculum/nodes",
        "/school/curriculum/nodes",
        { code: "MATH-G1", name: "Number concepts", level: "Grade 1", parent_id: null },
      ),
      resource(
        "competencies",
        "Learner Competencies",
        "/school/dashboard",
        "/school/competencies",
        {
          learner_id: 1,
          competency_code: "NUM-01",
          level: "achieved",
          assessed_on: "2027-03-10",
          evidence: "Assessment rubric",
        },
      ),
      resource("dashboard", "School Operations Dashboard", "/school/dashboard"),
      resource("reconciliation", "School Fee Reconciliation", "/school/reconciliation"),
      resource(
        "university-departments",
        "University Departments",
        "/education/departments",
        "/education/departments",
        {
          code: "COMPUTING",
          name: "School of Computing",
          description: "Academic department",
          branch_id: null,
          parent_department_id: null,
        },
      ),
      resource(
        "university-programmes",
        "University Programmes",
        "/education/programmes",
        "/education/programmes",
        {
          code: "BSC-IT",
          name: "Bachelor of Science in Information Technology",
          department_id: 1,
          branch_id: null,
          award_type: "bachelor",
          study_mode: "full_time",
          duration_value: 4,
          duration_unit: "years",
          total_credits: null,
          admission_requirements: { minimum_entry: "Configure institutional requirements" },
        },
        [
          {
            label: "Deactivate or reactivate programme (enter programme ID)",
            method: "PATCH",
            path: "/education/programmes/{id}",
            body: json({ is_active: false }),
          },
        ],
      ),
      resource(
        "university-admissions",
        "University Admissions",
        "/education/admissions",
        "/education/admissions",
        {
          programme_id: 1,
          branch_id: null,
          first_name: "Applicant",
          middle_name: "",
          last_name: "Name",
          email: "applicant@example.test",
          phone: "+254700000000",
          date_of_birth: "2005-01-01",
          nationality: "Kenyan",
          intake_code: "2027-JAN",
          academic_year: 2027,
          study_mode: "full_time",
        },
        [
          {
            label: "Approve application (enter application ID)",
            path: "/education/admissions/{id}/decision",
            body: json({ decision: "approve", reason: "Admission requirements verified" }),
          },
          {
            label: "Request information (enter application ID)",
            path: "/education/admissions/{id}/decision",
            body: json({
              decision: "request_information",
              reason: "Additional admission information required",
            }),
          },
          {
            label: "Waitlist application (enter application ID)",
            path: "/education/admissions/{id}/decision",
            body: json({ decision: "waitlist", reason: "Programme intake capacity reached" }),
          },
          {
            label: "Reject application (enter application ID)",
            path: "/education/admissions/{id}/decision",
            body: json({ decision: "reject", reason: "Admission requirements not met" }),
          },
          {
            label: "Attach existing protected file (enter application ID)",
            path: "/education/admissions/{id}/documents",
            body: json({ managed_file_id: 1, document_type: "academic_certificate" }),
          },
          {
            label: "Enrol approved applicant (enter application ID)",
            path: "/education/admissions/{id}/enrol",
          },
        ],
      ),
      resource(
        "university-admission-documents",
        "University Admission Documents",
        "/education/admission-documents",
        undefined,
        undefined,
        [
          {
            label: "Verify document (enter document ID)",
            path: "/education/admission-documents/{id}/review",
            body: json({ status: "verified", reason: "Document reviewed and verified" }),
          },
          {
            label: "Reject document (enter document ID)",
            path: "/education/admission-documents/{id}/review",
            body: json({ status: "rejected", reason: "Document is incomplete or invalid" }),
          },
        ],
      ),
      resource(
        "university-students",
        "University Student Profiles",
        "/education/students",
        undefined,
        undefined,
        [
          {
            label: "Link existing OneCore student account (enter student record ID)",
            path: "/education/students/{id}/link-account",
            body: json({ user_id: 1 }),
          },
        ],
      ),
      resource(
        "university-academic-years",
        "Academic Years",
        "/education/academic-years",
        "/education/academic-years",
        {
          code: "AY-2027",
          name: "2027 Academic Year",
          start_date: "2027-01-01",
          end_date: "2027-12-31",
          status: "active",
          branch_id: null,
        },
        [
          {
            label: "Activate academic year (enter year ID)",
            method: "PATCH",
            path: "/education/academic-years/{id}/status",
            body: json({ status: "active" }),
          },
          {
            label: "Close academic year (enter year ID)",
            method: "PATCH",
            path: "/education/academic-years/{id}/status",
            body: json({ status: "closed" }),
          },
        ],
      ),
      resource(
        "university-semesters",
        "Semesters & Intakes",
        "/education/semesters",
        "/education/semesters",
        {
          academic_year_id: 1,
          code: "SEM-1",
          name: "Semester 1",
          start_date: "2027-01-10",
          end_date: "2027-05-15",
          status: "open",
        },
        [
          {
            label: "Open semester (enter semester ID)",
            method: "PATCH",
            path: "/education/semesters/{id}/status",
            body: json({ status: "open" }),
          },
          {
            label: "Close semester (enter semester ID)",
            method: "PATCH",
            path: "/education/semesters/{id}/status",
            body: json({ status: "closed" }),
          },
        ],
      ),
      resource("university-units", "Academic Units", "/education/units", "/education/units", {
        department_id: 1,
        code: "CSC101",
        name: "Introduction to Computing",
        description: "Foundational computing concepts",
        credit_value: 3,
        branch_id: null,
      }),
      resource(
        "university-curricula",
        "Programme Curricula",
        "/education/curricula",
        "/education/curricula",
        {
          programme_id: 1,
          code: "BSCIT-L1",
          name: "BSc IT Year 1 Curriculum",
          level: 1,
          branch_id: null,
        },
        [
          {
            label: "Add unit to curriculum (enter curriculum ID)",
            path: "/education/curricula/{id}/units",
            body: json({ unit_id: 1, semester_number: 1, is_compulsory: true }),
          },
          {
            label: "Add unit prerequisite (enter unit ID)",
            path: "/education/units/{id}/prerequisites",
            body: json({ prerequisite_unit_id: 1 }),
          },
        ],
      ),
      resource(
        "university-lecturer-assignments",
        "Lecturer & Unit Assignments",
        "/education/lecturer-assignments",
        "/education/lecturer-assignments",
        { semester_id: 1, unit_id: 1, lecturer_user_id: 1 },
      ),
      resource(
        "university-course-registrations",
        "Course Registration",
        "/education/course-registrations",
        "/education/course-registrations",
        { student_id: 1, semester_id: 1, unit_id: 1 },
        [
          {
            label: "Drop course (enter registration ID)",
            method: "PATCH",
            path: "/education/course-registrations/{id}",
            body: json({ status: "dropped" }),
          },
          {
            label: "Record final outcome (enter registration ID)",
            method: "PATCH",
            path: "/education/course-registrations/{id}",
            body: json({ status: "completed" }),
          },
        ],
      ),
      resource(
        "university-attendance",
        "University Attendance Sessions",
        "/education/attendance-sessions",
        "/education/attendance-sessions",
        {
          semester_id: 1,
          unit_id: 1,
          session_date: "2027-02-01",
          session_code: "LEC-01",
          topic: "Week 1 lecture",
        },
        [
          {
            label: "Mark attendance (enter session ID)",
            path: "/education/attendance-sessions/{id}/records",
            body: json({ records: [{ student_id: 1, status: "present" }] }),
          },
          {
            label: "View attendance register (enter session ID)",
            method: "GET",
            path: "/education/attendance-sessions/{id}/records",
          },
        ],
      ),
      resource(
        "university-examinations",
        "University Examinations & Candidate Eligibility",
        "/education/examinations",
        "/education/examinations",
        {
          semester_id: 1,
          unit_id: 1,
          code: "EXAM-2027-S1-CSC101",
          name: "Semester 1 Final Examination",
          exam_date: "2027-05-10T09:00:00+03:00",
          registration_opens_at: "2027-04-01T00:00:00+03:00",
          registration_closes_at: "2027-04-20T23:59:00+03:00",
          minimum_attendance_percent: 75,
        },
        [
          {
            label: "Open candidate registration (enter examination ID)",
            method: "PATCH",
            path: "/education/examinations/{id}/status",
            body: json({ status: "registration_open" }),
          },
          {
            label: "Register eligible candidate (enter examination ID)",
            path: "/education/examinations/{id}/registrations",
            body: json({ student_id: null, override_reason: "" }),
          },
          {
            label: "View candidate eligibility register (enter examination ID)",
            method: "GET",
            path: "/education/examinations/{id}/registrations",
          },
          {
            label: "Close candidate registration (enter examination ID)",
            method: "PATCH",
            path: "/education/examinations/{id}/status",
            body: json({ status: "registration_closed" }),
          },
          {
            label: "Mark examination in progress (enter examination ID)",
            method: "PATCH",
            path: "/education/examinations/{id}/status",
            body: json({ status: "in_progress" }),
          },
          {
            label: "Open marking (enter examination ID)",
            method: "PATCH",
            path: "/education/examinations/{id}/status",
            body: json({ status: "marking" }),
          },
          {
            label: "Move examination to moderation (enter examination ID)",
            method: "PATCH",
            path: "/education/examinations/{id}/status",
            body: json({ status: "moderation" }),
          },
        ],
      ),
      resource(
        "university-assessments",
        "Assessment Setup, Marks & Moderation",
        "/education/examinations",
        undefined,
        undefined,
        [
          {
            label: "List assessments (enter examination ID)",
            method: "GET",
            path: "/education/examinations/{id}/assessments",
          },
          {
            label: "Create assessment component (enter examination ID)",
            path: "/education/examinations/{id}/assessments",
            body: json({
              code: "CAT1",
              name: "Continuous Assessment",
              maximum_score: "100",
              weight_percent: "30",
            }),
          },
          {
            label: "Enter or update marks (enter assessment ID)",
            path: "/education/examinations/assessments/{id}/marks",
            body: json({ marks: [{ student_id: 1, score: "75", feedback: "" }] }),
          },
          {
            label: "Close assessment marking (enter assessment ID)",
            path: "/education/examinations/assessments/{id}/close-marking",
          },
          {
            label: "Reopen rejected marks for correction (enter assessment ID)",
            path: "/education/examinations/assessments/{id}/reopen",
          },
          {
            label: "Moderate a mark (enter assessment ID, mark ID separated by a comma)",
            path: "/education/examinations/assessments/{id}/moderation/{mark_id}",
            body: json({
              decision: "approve",
              reason: "Independently checked against the marking scheme",
            }),
          },
          {
            label: "Approve fully moderated assessment (enter assessment ID)",
            path: "/education/examinations/assessments/{id}/approve",
          },
          {
            label: "Publish approved examination results (enter examination ID)",
            path: "/education/examinations/{id}/publish",
          },
        ],
      ),
      resource(
        "university-exam-results",
        "Published University Results",
        "/education/examinations/results",
        undefined,
        undefined,
        [
          {
            label: "View results for an examination (enter examination ID)",
            method: "GET",
            path: "/education/examinations/results?exam_id={id}",
          },
        ],
      ),
      resource(
        "university-progression",
        "Student Progression",
        "/education/progression",
        "/education/progression",
        { student_id: 1, to_level: 2, reason: "All compulsory units completed" },
        [
          {
            label: "Approve progression (enter progression ID)",
            path: "/education/progression/{id}/decision",
            body: json({ decision: "approve", reason: "Academic requirements verified" }),
          },
          {
            label: "Reject progression (enter progression ID)",
            path: "/education/progression/{id}/decision",
            body: json({ decision: "reject", reason: "Outstanding academic requirements" }),
          },
        ],
      ),
      resource(
        "university-student-service-requests",
        "Student Service Requests & Department Queue",
        "/education/service-requests",
        "/education/students/me/service-requests",
        {
          department_id: 1,
          category: "academic_record",
          subject: "Request for academic record correction",
          description: "Please review and correct the following academic record detail.",
        },
        [
          {
            label: "Submit my service request",
            path: "/education/students/me/service-requests",
            body: json({
              department_id: 1,
              category: "academic_record",
              subject: "Academic record correction",
              description:
                "Please review this request and advise on the required supporting documents.",
            }),
          },
          {
            label: "Assign or progress request (enter request ID)",
            method: "PATCH",
            path: "/education/service-requests/{id}",
            body: json({ status: "in_review", assigned_to: null, resolution: "" }),
          },
          {
            label: "Resolve request (enter request ID)",
            method: "PATCH",
            path: "/education/service-requests/{id}",
            body: json({ status: "resolved", resolution: "Request reviewed and completed." }),
          },
        ],
      ),
      resource(
        "university-departmental-clearance",
        "Departmental & Graduation Clearance",
        "/education/clearances",
        "/education/clearances",
        { student_id: 1, clearance_type: "graduation" },
        [
          {
            label: "Open departmental clearance for a student",
            path: "/education/clearances",
            body: json({ student_id: 1, clearance_type: "departmental" }),
          },
          {
            label: "Approve clearance (enter clearance ID)",
            path: "/education/clearances/{id}/decision",
            body: json({ decision: "approve", reason: "Department obligations verified." }),
          },
          {
            label: "Reject clearance (enter clearance ID)",
            path: "/education/clearances/{id}/decision",
            body: json({
              decision: "reject",
              reason: "Outstanding departmental obligations remain.",
            }),
          },
          {
            label: "Waive clearance (enter clearance ID)",
            path: "/education/clearances/{id}/decision",
            body: json({
              decision: "waive",
              reason: "Approved exception recorded by authorised officer.",
            }),
          },
        ],
      ),
      resource(
        "university-graduation",
        "Graduation Eligibility, Applications & Awards",
        "/education/graduation-applications",
        "/education/students/me/graduation-applications",
        { academic_year_id: 1 },
        [
          {
            label: "Check graduation eligibility (enter student ID)",
            method: "GET",
            path: "/education/students/{id}/graduation-eligibility",
          },
          {
            label: "Submit my graduation application",
            path: "/education/students/me/graduation-applications",
            body: json({ academic_year_id: 1 }),
          },
          {
            label: "Approve or reject application (enter application ID)",
            path: "/education/graduation-applications/{id}/decision",
            body: json({
              decision: "approve",
              reason: "Academic, finance and departmental requirements verified.",
            }),
          },
          {
            label: "Approve final award (enter application ID)",
            path: "/education/graduation-applications/{id}/award-approval",
          },
          {
            label: "Issue official transcript (enter application ID)",
            path: "/education/graduation-applications/{id}/transcripts",
          },
        ],
      ),
      resource(
        "university-student-transcripts",
        "My Official Transcripts",
        "/education/students/me/transcripts",
        undefined,
        undefined,
        [
          {
            label: "View my issued transcripts",
            method: "GET",
            path: "/education/students/me/transcripts",
          },
        ],
      ),
      resource(
        "university-student-fee-statements",
        "My Fee Statement & Receipts",
        "/education/finance/students/me/statement",
        "/education/finance/students/me/payments",
        {
          invoice_id: 1,
          amount: "10000.00",
          idempotency_key: "STU-FEE-" + Date.now(),
          payment_date: new Date().toISOString().slice(0, 10),
        },
        [
          {
            label: "View my fee statement",
            method: "GET",
            path: "/education/finance/students/me/statement",
          },
          {
            label: "Request M-Pesa STK Push (enter payment ID)",
            path: "/education/finance/students/me/payments/{id}/mpesa-stk-push",
            body: json({ phone_number: "+254700000000" }),
          },
          {
            label: "List my fee payments",
            method: "GET",
            path: "/education/finance/students/me/payments",
          },
          {
            label: "View my receipt (enter payment ID)",
            method: "GET",
            path: "/education/finance/students/me/payments/{payment_id}/receipt",
          },
        ],
      ),
    ],
  },
  hospital: {
    title: "Hospital Operations",
    description:
      "Patient registration, appointments, encounters, clinical orders, admissions, wards, billing and discharge workflows.",
    resources: [
      resource("patients", "Patient Registry", "/healthcare/patients", "/healthcare/patients", {
        patient_number: "PAT-001",
        first_name: "Patient",
        last_name: "Name",
        date_of_birth: "1990-01-01",
        sex: "unspecified",
        phone: "+254700000000",
        emergency_contact_name: "Contact",
        emergency_contact_phone: "+254700000000",
      }),
      resource(
        "appointments",
        "Appointments & Triage",
        "/healthcare/appointments",
        "/healthcare/appointments",
        {
          patient_id: 1,
          department_id: 1,
          clinician_id: 1,
          scheduled_at: "2026-11-16T09:00:00+03:00",
          reason: "Consultation",
          triage_priority: "routine",
        },
        [
          {
            label: "Complete triage",
            path: "/healthcare/appointments/{id}/triage",
            body: json({
              priority: "routine",
              observations: {
                temperature_c: 36.8,
                pulse_bpm: 72,
                blood_pressure: "120/80",
                oxygen_saturation: 98,
              },
            }),
          },
          { label: "Check in patient", path: "/healthcare/appointments/{id}/check-in" },
        ],
      ),
      resource(
        "encounters",
        "Clinical Encounters",
        "/healthcare/encounters",
        "/healthcare/encounters",
        {
          patient_id: 1,
          appointment_id: 1,
          clinician_id: 1,
          encounter_type: "outpatient",
          chief_complaint: "",
          clinical_notes: "",
          diagnoses: [],
          idempotency_key: "encounter-001",
        },
        [
          { label: "Sign clinical note", path: "/healthcare/encounters/{id}/sign" },
          { label: "Close encounter", path: "/healthcare/encounters/{id}/close" },
        ],
      ),
      resource(
        "orders",
        "Clinical Orders",
        "/healthcare/orders",
        "/healthcare/orders",
        {
          patient_id: 1,
          encounter_id: 1,
          order_type: "procedure",
          priority: "routine",
          instructions: "",
          items: [{ catalogue_item_id: 1, quantity: 1 }],
        },
        [
          { label: "Approve order", path: "/healthcare/orders/{id}/approve" },
          {
            label: "Record completion",
            path: "/healthcare/orders/{id}/complete",
            body: json({ completion_note: "Completed", result_reference: "" }),
          },
        ],
      ),
      resource(
        "admissions",
        "Admissions & Discharge",
        "/healthcare/admissions",
        "/healthcare/admissions",
        {
          patient_id: 1,
          ward_id: 1,
          bed_id: 1,
          admission_date: "2026-11-14",
          admission_reason: "",
          attending_clinician_id: 1,
        },
        [
          {
            label: "Transfer bed",
            path: "/healthcare/admissions/{id}/transfer",
            body: json({ ward_id: 1, bed_id: 2, reason: "Clinical bed allocation" }),
          },
          {
            label: "Discharge patient",
            path: "/healthcare/admissions/{id}/discharge",
            body: json({
              discharge_date: "2026-11-14",
              disposition: "home",
              summary: "",
              follow_up_date: "",
            }),
          },
        ],
      ),
      resource("wards", "Wards & Beds", "/healthcare/wards"),
      resource(
        "billing",
        "Patient Billing",
        "/healthcare/billing/invoices",
        "/healthcare/billing/invoices",
        {
          patient_id: 1,
          encounter_id: 1,
          currency: "KES",
          lines: [{ description: "Consultation", quantity: 1, unit_price: "1500" }],
        },
        [
          {
            label: "Record payment",
            path: "/healthcare/billing/invoices/{id}/payments",
            body: json({
              amount: "1500",
              method: "cash",
              reference: "",
              idempotency_key: "patient-payment-001",
            }),
          },
        ],
      ),
    ],
  },
  pharmacy: {
    title: "Pharmacy Operations",
    description:
      "Medicine catalogue, prescriptions, dispensing, batch and expiry controls, purchasing and controlled stock audit.",
    resources: [
      resource(
        "medicines",
        "Medicine Catalogue",
        "/pharmacy/medicines",
        "/pharmacy/medicines",
        {
          code: "MED-001",
          generic_name: "Medicine",
          brand_name: "",
          strength: "500 mg",
          dosage_form: "tablet",
          unit: "tablet",
          reorder_level: 10,
        },
        [
          {
            label: "Receive a medicine batch",
            path: "/pharmacy/medicines/{id}/batches",
            body: json({
              batch_number: "LOT-001",
              expiry_date: "2027-12-31",
              quantity_received: 100,
              unit_cost: "10",
              supplier_id: 1,
            }),
          },
        ],
      ),
      resource(
        "prescriptions",
        "Prescriptions",
        "/pharmacy/prescriptions",
        "/pharmacy/prescriptions",
        {
          patient_id: 1,
          encounter_id: 1,
          prescriber_id: 1,
          issued_at: "2026-11-14",
          lines: [
            {
              medicine_id: 1,
              dose: "1 tablet",
              route: "oral",
              frequency: "twice daily",
              duration_days: 5,
              quantity: 10,
            },
          ],
        },
        [
          {
            label: "Dispense prescription",
            path: "/pharmacy/prescriptions/{id}/dispense",
            body: json({
              lines: [{ prescription_line_id: 1, quantity: 10, batch_id: 1 }],
              idempotency_key: "dispense-001",
            }),
          },
          {
            label: "Cancel prescription",
            path: "/pharmacy/prescriptions/{id}/cancel",
            body: json({ reason: "Prescriber cancelled" }),
          },
        ],
      ),
      resource("batches", "Medicine Batches & Expiry", "/pharmacy/batches", "", {}, [
        { label: "Quarantine batch", path: "/pharmacy/batches/{id}/quarantine" },
        {
          label: "Recall batch",
          path: "/pharmacy/batches/{id}/recall",
          body: json({ reason: "Supplier recall" }),
        },
      ]),
      resource("stock", "Pharmacy Stock", "/pharmacy/reports/stock"),
      resource(
        "purchases",
        "Pharmacy Replenishment",
        "/pharmacy/replenishment",
        "/pharmacy/replenishment",
        { medicine_id: 1, quantity: 100, reason: "Reorder threshold reached" },
        [
          {
            label: "Convert replenishment to purchase workflow",
            path: "/pharmacy/replenishment/{id}/convert",
          },
        ],
      ),
      resource("dispensing", "Dispensing & Traceability", "/pharmacy-lab/traceability"),
      resource("alerts", "Expiry & Reorder Stock Report", "/pharmacy/reports/stock"),
    ],
  },
  laboratory: {
    title: "Laboratory Management",
    description:
      "Test catalogue, orders, specimen collection, accessioning, quality control, result validation and report release.",
    resources: [
      resource("catalogue", "Test Catalogue", "/lab/tests", "/lab/tests", {
        code: "CBC",
        name: "Complete blood count",
        specimen_type: "blood",
        turnaround_hours: 24,
        price: "1200",
        reference_ranges: [],
      }),
      resource(
        "orders",
        "Laboratory Orders & Specimens",
        "/lab/orders",
        "/lab/orders",
        {
          patient_id: 1,
          encounter_id: 1,
          clinician_id: 1,
          priority: "routine",
          tests: [{ test_id: 1, clinical_notes: "" }],
        },
        [
          {
            label: "Collect sample",
            path: "/lab/orders/{id}/samples",
            body: json({ accession_number: "LAB-ACC-001", specimen_type: "blood" }),
          },
          { label: "Start processing", path: "/lab/orders/{id}/start-processing" },
        ],
      ),
      resource("specimens", "Specimen Custody & Accession", "/lab/samples", "", {}, [
        {
          label: "Record sample handoff",
          path: "/lab/samples/{id}/custody",
          body: json({
            action: "handoff",
            recipient_user_id: 1,
            location: "Laboratory reception",
            idempotency_key: "sample-custody-001",
          }),
        },
        {
          label: "Accept or reject sample",
          path: "/lab/samples/{id}/decision",
          body: json({ decision: "accepted", reason: "Sample meets acceptance criteria" }),
        },
      ]),
      resource("results", "Test Results & Report Release", "/lab/orders", "", {}, [
        {
          label: "Enter test results",
          path: "/lab/orders/{id}/results",
          body: json({
            test_id: 1,
            observations: [{ analyte: "Haemoglobin", value: "13.5", unit: "g/dL", flag: "normal" }],
            performed_by: 1,
          }),
        },
        {
          label: "Validate results",
          path: "/lab/orders/{id}/validate",
          body: json({ review_note: "Reviewed against reference ranges" }),
        },
        {
          label: "Deliver report",
          path: "/lab/orders/{id}/deliver",
          body: json({ delivery_method: "patient_portal" }),
        },
      ]),
      resource(
        "quality-control",
        "Instrument Quality Control & Calibration",
        "/lab/instruments",
        "/lab/instruments",
        { branch_id: "REPLACE-WITH-BRANCH-ID", name: "Analyzer", manufacturer: "", model: "" },
        [
          {
            label: "Record QC run",
            path: "/lab/instruments/{id}/qc",
            body: json({
              control_lot: "QC-001",
              result: "Control within range",
              expected_range: "0-5",
              valid_until: "2026-12-14",
              passed: true,
            }),
          },
          {
            label: "Record calibration",
            path: "/lab/instruments/{id}/calibration",
            body: json({
              outcome: "passed",
              next_due: "2026-12-14",
              calibration_reference: "CAL-001",
            }),
          },
        ],
      ),
      resource("reports", "Laboratory Operations & Critical Alerts", "/lab/reports/operations"),
    ],
  },
  sacco: {
    title: "SACCO Operations",
    description:
      "Member onboarding, KYC, share capital, savings, loan origination, credit approvals, collateral, disbursement and repayment controls.",
    resources: [
      resource(
        "members",
        "SACCO Members",
        "/sacco/members",
        "/sacco/members",
        {
          member_number: "MEM-001",
          full_name: "Member Name",
          national_id: "12345678",
          phone: "+254700000000",
          email: "member@example.com",
          date_of_birth: "1990-01-01",
          idempotency_key: "member-create-001",
        },
        [
          {
            label: "Review member KYC",
            path: "/sacco/members/{id}/kyc-review",
            body: json({ decision: "verify", note: "Identity documents reviewed" }),
          },
          { label: "View member balances", method: "GET", path: "/sacco/members/{id}/balances" },
          {
            label: "View member transactions",
            method: "GET",
            path: "/sacco/members/{id}/transactions",
          },
        ],
      ),
      resource("kyc", "Member KYC Reviews", "/sacco/members", "", {}, [
        {
          label: "Open member KYC details",
          method: "GET",
          path: "/sacco/members/{id}/kyc-details",
        },
      ]),
      resource("accounts", "Member Accounts & Shares", "/sacco/members", "", {}, [
        { label: "View member balances", method: "GET", path: "/sacco/members/{id}/balances" },
        { label: "View member ledger", method: "GET", path: "/sacco/members/{id}/transactions" },
      ]),
      resource("deposits", "Savings Deposits & Withdrawals", "/sacco/members", "", {}, [
        {
          label: "Record savings deposit",
          path: "/sacco/members/{id}/transactions",
          body: json({
            account_type: "savings",
            transaction_type: "deposit",
            amount: "1000",
            reference: "DEP-001",
            idempotency_key: "sacco-txn-001",
          }),
        },
        {
          label: "Record share contribution",
          path: "/sacco/members/{id}/transactions",
          body: json({
            account_type: "shares",
            transaction_type: "share_contribution",
            amount: "1000",
            reference: "SHARE-001",
            idempotency_key: "sacco-share-001",
          }),
        },
      ]),
      resource("loan-products", "Loan Products", "/sacco/loan-products", "/sacco/loan-products", {
        code: "STANDARD",
        name: "Standard Loan",
        currency: "KES",
        minimum_principal: "1000",
        maximum_principal: "500000",
        annual_interest_rate_bps: 1200,
        minimum_term_months: 3,
        maximum_term_months: 24,
        minimum_guarantors: 1,
        maximum_debt_service_ratio_bps: 4000,
        requires_collateral: false,
      }),
      resource(
        "loans",
        "Loan Applications",
        "/sacco/loan-applications",
        "/sacco/loan-applications",
        {
          member_id: 1,
          product_id: 1,
          principal: "50000",
          term_months: 12,
          purpose: "Working capital for a small retail business",
          monthly_net_income: "30000",
          monthly_existing_debt: "0",
          first_repayment_date: "2026-12-15",
          idempotency_key: "loan-application-001",
        },
        [
          {
            label: "Add guarantor",
            path: "/sacco/loan-applications/{id}/guarantors",
            body: json({ member_id: 2, guaranteed_amount: "25000" }),
          },
          {
            label: "Run loan assessment",
            path: "/sacco/loan-applications/{id}/assessment",
            body: json({ assessment_note: "Credit assessment completed" }),
          },
          {
            label: "Record credit decision",
            path: "/sacco/loan-applications/{id}/decision",
            body: json({
              decision: "approve",
              note: "Credit committee approved the assessed loan application",
            }),
          },
          {
            label: "Request disbursement",
            path: "/sacco/loan-applications/{id}/disbursements",
            body: json({
              amount: "50000",
              currency: "KES",
              channel: "bank_transfer",
              external_reference: "LOAN-DISB-001",
              value_date: "2026-11-14",
              request_note: "Approved loan disbursement",
              idempotency_key: "loan-disbursement-001",
            }),
          },
          {
            label: "View repayment schedule",
            method: "GET",
            path: "/sacco/loan-applications/{id}/schedule",
          },
          {
            label: "View loan balance",
            method: "GET",
            path: "/sacco/loan-applications/{id}/balance",
          },
          {
            label: "Add collateral",
            path: "/sacco/loan-applications/{id}/collateral",
            body: json({
              collateral_type: "equipment",
              description: "Business equipment offered as loan security",
              declared_value: "75000",
              document_reference: "COLL-001",
            }),
          },
        ],
      ),
      resource("repayments", "Loan Repayments", "/sacco/loan-applications", "", {}, [
        {
          label: "Record repayment",
          path: "/sacco/loan-applications/{id}/repayments",
          body: json({
            amount: "5000",
            currency: "KES",
            value_date: "2026-11-14",
            channel: "mpesa",
            external_reference: "MPESA-LOAN-REF",
            request_note: "Monthly loan repayment",
            idempotency_key: "loan-repayment-001",
          }),
        },
      ]),
      resource("reports", "SACCO Financial & Liquidity Reports", "/sacco/reports"),
    ],
  },
  property: {
    title: "Property Management",
    description:
      "Property and unit registers, leases, tenant onboarding, rent billing, collections, maintenance and inspections.",
    resources: [
      resource(
        "properties",
        "Properties & Units",
        "/industry/property/properties",
        "/industry/property/properties",
        {
          property_code: "PROP-001",
          name: "Property",
          property_type: "residential",
          address: "",
          units: [
            {
              unit_number: "A1",
              unit_type: "apartment",
              rent_amount: "25000",
              deposit_amount: "25000",
            },
          ],
        },
        [
          {
            label: "Activate property",
            path: "/industry/property/properties/{id}/transition",
            body: json({ status: "active", reason: "Property onboarding completed" }),
          },
        ],
      ),
      resource(
        "tenants",
        "Tenants",
        "/industry/property/tenants",
        "/industry/property/tenants",
        {
          full_name: "Tenant",
          phone: "+254700000000",
          email: "tenant@example.com",
          national_id: "",
        },
        [
          {
            label: "Activate tenant",
            path: "/industry/property/tenants/{id}/transition",
            body: json({ status: "active", reason: "Tenant verification completed" }),
          },
        ],
      ),
      resource(
        "leases",
        "Leases & Tenancies",
        "/industry/property/leases",
        "/industry/property/leases",
        {
          property_id: 1,
          unit_id: 1,
          tenant_id: 1,
          start_date: "2027-01-01",
          end_date: "2027-12-31",
          rent_amount: "25000",
          deposit_amount: "25000",
          billing_frequency: "monthly",
        },
        [
          {
            label: "Activate lease",
            path: "/industry/property/leases/{id}/transition",
            body: json({ status: "active", reason: "Lease approved and activated" }),
          },
          {
            label: "Terminate lease",
            path: "/industry/property/leases/{id}/transition",
            body: json({ status: "terminated", reason: "Mutual agreement" }),
          },
        ],
      ),
      resource(
        "rent",
        "Rent Invoices, Receipts & Deposits",
        "/industry/property/rent_invoices",
        "/property/rent-invoices",
        {
          lease_id: 1,
          tenant_id: 1,
          invoice_number: "RENT-2027-001",
          amount: "25000.00",
          currency: "KES",
          issue_date: "2027-01-01",
          due_date: "2027-01-05",
          receivable_account_id: 1,
          revenue_account_id: 2,
        },
        [
          {
            label: "Record rent receipt",
            path: "/property/rent-invoices/{id}/entries",
            body: json({
              entry_type: "receipt",
              amount: "25000.00",
              effective_date: "2027-01-05",
              description: "Rent payment received",
              idempotency_key: "rent-receipt-001",
              cash_account_id: 1,
              receivable_account_id: 2,
              provider_reference: "MPESA-REFERENCE",
            }),
          },
          {
            label: "Receive tenant deposit",
            path: "/property/rent-invoices/{id}/entries",
            body: json({
              entry_type: "deposit",
              amount: "25000.00",
              effective_date: "2027-01-01",
              description: "Refundable tenant security deposit",
              idempotency_key: "tenant-deposit-001",
              cash_account_id: 1,
              deposit_liability_account_id: 2,
            }),
          },
          {
            label: "Apply tenant deposit to arrears",
            path: "/property/rent-invoices/{id}/entries",
            body: json({
              entry_type: "deposit_application",
              amount: "5000.00",
              effective_date: "2027-02-01",
              description: "Approved deposit application",
              idempotency_key: "deposit-apply-001",
              receivable_account_id: 1,
              deposit_liability_account_id: 2,
            }),
          },
          {
            label: "Refund tenant deposit",
            path: "/property/rent-invoices/{id}/entries",
            body: json({
              entry_type: "deposit_refund",
              amount: "20000.00",
              effective_date: "2027-12-31",
              description: "Lease close deposit refund",
              idempotency_key: "deposit-refund-001",
              cash_account_id: 1,
              deposit_liability_account_id: 2,
            }),
          },
          {
            label: "Reconcile invoice, receipts and ledger",
            method: "GET",
            path: "/property/rent-invoices/{id}/reconciliation",
          },
          {
            label: "View organization rent arrears",
            method: "GET",
            path: "/property/rent-arrears",
          },
        ],
      ),
      resource(
        "maintenance",
        "Maintenance Requests",
        "/industry/property/maintenance",
        "/industry/property/maintenance",
        {
          property_id: 1,
          unit_id: 1,
          reported_by: "Tenant",
          priority: "normal",
          description: "Repair request",
        },
        [
          {
            label: "Assign work order",
            path: "/industry/property/maintenance/{id}/transition",
            body: json({ status: "assigned", reason: "Work assigned to maintenance team" }),
          },
          {
            label: "Complete work order",
            path: "/industry/property/maintenance/{id}/transition",
            body: json({ status: "completed", reason: "Maintenance work completed" }),
          },
        ],
      ),
      resource(
        "inspections",
        "Inspections",
        "/industry/property/inspections",
        "/industry/property/inspections",
        {
          property_id: 1,
          unit_id: 1,
          inspection_date: "2026-11-14",
          checklist: [{ item: "Walls", status: "good", note: "" }],
        },
        [
          {
            label: "Schedule inspection",
            path: "/industry/property/inspections/{id}/transition",
            body: json({ status: "scheduled", reason: "Inspection date and checklist confirmed" }),
          },
          {
            label: "Complete inspection",
            path: "/industry/property/inspections/{id}/transition",
            body: json({
              status: "completed",
              reason: "Inspection completed and findings recorded",
            }),
          },
          {
            label: "Approve inspection",
            path: "/industry/property/inspections/{id}/transition",
            body: json({ status: "approved", reason: "Inspection findings approved" }),
          },
        ],
      ),
    ],
  },
  hotel: {
    title: "Hotel Operations",
    description:
      "Reservations, room inventory, guest check-in/out, housekeeping, folios, charges and revenue controls.",
    resources: [
      resource(
        "rooms",
        "Rooms & Room Types",
        "/industry/hotel/rooms",
        "/industry/hotel/rooms",
        { room_number: "101", room_type: "standard", capacity: 2, rate_per_night: "5000" },
        [
          {
            label: "Make room available",
            path: "/industry/hotel/rooms/{id}/transition",
            body: json({ status: "available", reason: "Room inspected and released for sale" }),
          },
        ],
      ),
      resource(
        "reservations",
        "Reservations",
        "/industry/hotel/reservations",
        "/industry/hotel/reservations",
        {
          guest_name: "Guest",
          guest_phone: "+254700000000",
          check_in: "2026-11-20",
          check_out: "2026-11-22",
          adults: 2,
          children: 0,
          room_type_id: 1,
          rate_code: "BAR",
        },
        [
          {
            label: "Confirm reservation",
            path: "/industry/hotel/reservations/{id}/transition",
            body: json({ status: "confirmed", reason: "Reservation confirmed" }),
          },
          {
            label: "Check in guest",
            path: "/industry/hotel/reservations/{id}/transition",
            body: json({
              status: "checked_in",
              reason: "Guest checked in; room assigned in reservation record",
            }),
          },
          {
            label: "Check out guest",
            path: "/industry/hotel/reservations/{id}/transition",
            body: json({
              status: "checked_out",
              reason: "Guest checked out; reconcile folio separately",
            }),
          },
          {
            label: "Cancel reservation",
            path: "/industry/hotel/reservations/{id}/transition",
            body: json({ status: "cancelled", reason: "Guest cancellation" }),
          },
        ],
      ),
      resource(
        "guests",
        "Guest Profiles",
        "/industry/hotel/guests",
        "/industry/hotel/guests",
        {
          full_name: "Guest",
          phone: "+254700000000",
          email: "guest@example.com",
          identification_type: "national_id",
          identification_reference: "",
        },
        [
          {
            label: "Activate guest profile",
            path: "/industry/hotel/guests/{id}/transition",
            body: json({ status: "active", reason: "Guest identity and contact details verified" }),
          },
        ],
      ),
      resource(
        "housekeeping",
        "Housekeeping Tasks",
        "/industry/hotel/housekeeping",
        "/industry/hotel/housekeeping",
        {
          room_id: 1,
          task_type: "cleaning",
          priority: "normal",
          assigned_to: 1,
          due_at: "2026-11-14T14:00:00+03:00",
        },
        [
          {
            label: "Assign task",
            path: "/industry/hotel/housekeeping/{id}/transition",
            body: json({ status: "assigned", reason: "Housekeeping task assigned" }),
          },
          {
            label: "Start cleaning",
            path: "/industry/hotel/housekeeping/{id}/transition",
            body: json({ status: "in_progress", reason: "Room cleaning started" }),
          },
          {
            label: "Complete housekeeping task",
            path: "/industry/hotel/housekeeping/{id}/transition",
            body: json({ status: "completed", reason: "Room cleaned and inspected" }),
          },
        ],
      ),
      resource(
        "folios",
        "Guest Folios & Charges",
        "/industry/hotel/folios",
        "/industry/hotel/folios",
        {
          reservation_id: 1,
          charges: [
            { charge_type: "restaurant", description: "Meal", quantity: 1, amount: "1500" },
          ],
        },
        [
          {
            label: "Post guest charge to accounting",
            path: "/hotel/folios/{id}/entries",
            body: json({
              entry_type: "charge",
              amount: "1500.00",
              description: "Guest room or service charge",
              effective_date: "",
              idempotency_key: "folio-charge-001",
              receivable_account_id: 1,
              revenue_account_id: 2,
            }),
          },
          {
            label: "Record guest payment in accounting",
            path: "/hotel/folios/{id}/entries",
            body: json({
              entry_type: "payment",
              amount: "1500.00",
              description: "Guest payment",
              effective_date: "",
              idempotency_key: "folio-payment-001",
              payment_account_id: 1,
              receivable_account_id: 2,
              payment_method: "cash",
              provider_reference: "",
            }),
          },
          { label: "View folio statement", method: "GET", path: "/hotel/folios/{id}/statement" },
          {
            label: "Reconcile folio to posted journals",
            method: "GET",
            path: "/hotel/folios/{id}/reconciliation",
          },
        ],
      ),
      resource("occupancy", "Reservations & Occupancy Register", "/industry/hotel/reservations"),
    ],
  },
  restaurant: {
    title: "Restaurant Operations",
    description:
      "Menu and recipe costing, table service, kitchen tickets, orders, payments, stock consumption and shift reconciliation.",
    resources: [
      resource(
        "menu",
        "Menu Items & Recipes",
        "/industry/restaurant/menu",
        "/industry/restaurant/menu",
        {
          sku: "MENU-001",
          name: "Menu Item",
          category: "main",
          selling_price: "850",
          tax_rate: "0",
          recipe: [{ inventory_product_id: 1, quantity: "0.25", unit: "kg" }],
        },
        [
          {
            label: "Activate menu item",
            path: "/industry/restaurant/menu/{id}/transition",
            body: json({ status: "active", reason: "Menu price and recipe approved" }),
          },
        ],
      ),
      resource(
        "tables",
        "Dining Tables",
        "/industry/restaurant/tables",
        "/industry/restaurant/tables",
        { table_number: "T1", section: "Main", capacity: 4 },
        [
          {
            label: "Mark table available",
            path: "/industry/restaurant/tables/{id}/transition",
            body: json({ status: "available", reason: "Table prepared for service" }),
          },
        ],
      ),
      resource(
        "orders",
        "Restaurant Orders",
        "/industry/restaurant/orders",
        "/industry/restaurant/orders",
        {
          table_id: 1,
          server_id: 1,
          guest_count: 2,
          lines: [{ menu_item_id: 1, quantity: 1, modifiers: [], notes: "" }],
        },
        [
          {
            label: "Submit order",
            path: "/industry/restaurant/orders/{id}/transition",
            body: json({ status: "submitted", reason: "Order checked and submitted" }),
          },
          {
            label: "Send order to kitchen",
            path: "/industry/restaurant/orders/{id}/transition",
            body: json({ status: "in_kitchen", reason: "Order accepted by kitchen" }),
          },
          {
            label: "Mark order ready",
            path: "/industry/restaurant/orders/{id}/transition",
            body: json({ status: "ready", reason: "Kitchen completed all order items" }),
          },
          {
            label: "Serve order",
            path: "/industry/restaurant/orders/{id}/transition",
            body: json({ status: "served", reason: "Order delivered to table" }),
          },
          {
            label: "Cancel order",
            path: "/industry/restaurant/orders/{id}/transition",
            body: json({ status: "cancelled", reason: "Order cancelled with supervisor approval" }),
          },
          {
            label: "Link paid POS checkout",
            path: "/restaurant/orders/{id}/pos-checkout",
            body: json({ sale_id: 1 }),
          },
          {
            label: "Post recipe ingredient consumption to COGS",
            path: "/restaurant/orders/{id}/ingredient-consumption/posting",
            body: json({ cogs_account_id: 1, inventory_account_id: 2 }),
          },
          {
            label: "Reconcile ingredient consumption, POS tenders and ledger",
            method: "GET",
            path: "/restaurant/orders/{id}/accounting-reconciliation",
          },
          {
            label: "Create order refund",
            path: "/restaurant/orders/{id}/returns",
            body: json({
              client_return_id: "restaurant-return-001",
              reason: "Approved restaurant order refund",
              lines: [{ sale_line_id: 1, quantity: "1" }],
              refunds: [{ method: "cash", amount: "850.00", provider_reference: "REFUND-001" }],
            }),
          },
          {
            label: "Settle order",
            path: "/industry/restaurant/orders/{id}/transition",
            body: json({ status: "settled", reason: "Payment reconciled at point of sale" }),
          },
        ],
      ),
      resource("kitchen", "Kitchen Display & Tickets", "/industry/restaurant/kitchen_tickets"),
      resource(
        "reservations",
        "Table Reservations",
        "/industry/restaurant/reservations",
        "/industry/restaurant/reservations",
        {
          guest_name: "Guest",
          guest_phone: "+254700000000",
          party_size: 4,
          reservation_at: "2026-11-20T19:00:00+03:00",
          table_id: 1,
        },
        [
          {
            label: "Confirm table reservation",
            path: "/industry/restaurant/reservations/{id}/transition",
            body: json({ status: "confirmed", reason: "Reservation confirmed" }),
          },
          {
            label: "Seat guests",
            path: "/industry/restaurant/reservations/{id}/transition",
            body: json({ status: "checked_in", reason: "Guests seated at assigned table" }),
          },
        ],
      ),
      resource(
        "stock",
        "Recipe Stock & Waste",
        "/industry/restaurant/waste",
        "/industry/restaurant/waste",
        {
          product_id: 1,
          quantity: "1.000",
          unit: "kg",
          reason: "spoilage",
          recorded_at: "2026-11-14",
          notes: "Waste recorded during shift",
        },
        [
          {
            label: "Record approved waste",
            path: "/industry/restaurant/waste/{id}/transition",
            body: json({
              status: "recorded",
              reason: "Waste quantity and reason independently checked",
            }),
          },
          {
            label: "Post waste stock issue and ledger expense",
            path: "/restaurant/waste/{id}/accounting-posting",
            body: json({ warehouse_id: 1, waste_expense_account_id: 1, inventory_account_id: 2 }),
          },
          {
            label: "Reconcile waste quantity, stock movement and ledger",
            method: "GET",
            path: "/restaurant/waste/{id}/accounting-reconciliation",
          },
        ],
      ),
      resource(
        "shifts",
        "Restaurant Shifts",
        "/industry/restaurant/shifts",
        "/industry/restaurant/shifts",
        { branch_id: null, opening_float: "0" },
        [
          {
            label: "Open shift",
            path: "/industry/restaurant/shifts/{id}/transition",
            body: json({ status: "open", reason: "Opening float counted and shift opened" }),
          },
          {
            label: "Start shift closing",
            path: "/industry/restaurant/shifts/{id}/transition",
            body: json({ status: "closing", reason: "Cash count and settlement review started" }),
          },
          {
            label: "Reconcile POS shift cash and movements",
            method: "GET",
            path: "/pos/shifts/{id}/reconciliation",
          },
          {
            label: "Close cashier POS shift",
            path: "/pos/shifts/{id}/close",
            body: json({
              closing_cash: "0.00",
              cash_count: { "1000": 0 },
              note: "Cash count completed; variance reviewed",
            }),
          },
          {
            label: "Review POS shift variance",
            path: "/pos/shifts/{id}/review",
            body: json({ decision: "approve", note: "Independent supervisor review completed" }),
          },
        ],
      ),
    ],
  },
  industry: {
    title: "Other Industry Operations",
    description:
      "Configurable work orders, service jobs, asset maintenance, field activities, quality checks and operational reporting.",
    resources: [
      resource(
        "work-orders",
        "Work Orders",
        "/industry/industry/work_orders",
        "/industry/industry/work_orders",
        {
          work_order_number: "WO-001",
          work_type: "service",
          customer_id: 1,
          site_id: 1,
          priority: "normal",
          scheduled_at: "2026-11-20T09:00:00+03:00",
          tasks: [{ description: "Inspection", assigned_to: 1, status: "pending" }],
        },
        [
          {
            label: "Assign work order",
            path: "/industry/industry/work_orders/{id}/transition",
            body: json({
              status: "assigned",
              reason: "Technician assigned and schedule confirmed",
            }),
          },
          {
            label: "Start work",
            path: "/industry/industry/work_orders/{id}/transition",
            body: json({ status: "in_progress", reason: "Work commenced on site" }),
          },
          {
            label: "Complete work",
            path: "/industry/industry/work_orders/{id}/transition",
            body: json({
              status: "completed",
              reason: "Work completed; record materials and labor in job notes",
            }),
          },
        ],
      ),
      resource(
        "assets",
        "Assets & Maintenance",
        "/industry/industry/assets",
        "/industry/industry/assets",
        {
          asset_code: "AST-001",
          name: "Equipment",
          asset_type: "equipment",
          location: "Main site",
          commissioned_on: "2026-01-01",
          maintenance_interval_days: 90,
        },
        [
          {
            label: "Activate asset",
            path: "/industry/industry/assets/{id}/transition",
            body: json({ status: "active", reason: "Asset commissioning completed" }),
          },
          {
            label: "Mark asset under maintenance",
            path: "/industry/industry/assets/{id}/transition",
            body: json({ status: "maintenance", reason: "Preventive maintenance scheduled" }),
          },
        ],
      ),
      resource(
        "quality",
        "Quality Inspections",
        "/industry/industry/quality_inspections",
        "/industry/industry/quality_inspections",
        {
          reference: "QC-001",
          subject_type: "work_order",
          subject_id: 1,
          inspected_at: "2026-11-14T10:00:00+03:00",
          checklist: [{ criterion: "Specification", result: "pass", notes: "" }],
        },
        [
          {
            label: "Submit for review",
            path: "/industry/industry/quality_inspections/{id}/transition",
            body: json({ status: "in_review", reason: "Inspection checklist completed" }),
          },
          {
            label: "Approve inspection",
            path: "/industry/industry/quality_inspections/{id}/transition",
            body: json({ status: "approved", reason: "Inspection passed review" }),
          },
        ],
      ),
      resource(
        "field-activity",
        "Field Activities",
        "/industry/industry/field_activities",
        "/industry/industry/field_activities",
        {
          activity_type: "site_visit",
          customer_id: 1,
          site_id: 1,
          assigned_to: 1,
          scheduled_at: "2026-11-20T09:00:00+03:00",
          notes: "",
        },
        [
          {
            label: "Schedule activity",
            path: "/industry/industry/field_activities/{id}/transition",
            body: json({ status: "scheduled", reason: "Field visit scheduled" }),
          },
          {
            label: "Start activity",
            path: "/industry/industry/field_activities/{id}/transition",
            body: json({ status: "in_progress", reason: "Field work started" }),
          },
          {
            label: "Complete activity",
            path: "/industry/industry/field_activities/{id}/transition",
            body: json({ status: "completed", reason: "Field visit completed" }),
          },
        ],
      ),
      resource(
        "sites",
        "Operational Sites",
        "/industry/industry/sites",
        "/industry/industry/sites",
        { site_code: "SITE-001", name: "Main Site", address: "", status: "draft" },
      ),
    ],
  },
  support: {
    title: "Support Centre",
    description: "Create and track support requests for your organization.",
    resources: [
      resource("tickets", "Support Tickets", "/support/tickets", "/support/tickets", {
        subject: "Support request",
        category: "general",
        message: "Describe your issue in at least ten characters",
        contact_name: "Organization Contact",
        contact_email: "contact@example.com",
        contact_phone: "",
      }),
    ],
  },
  // Dedicated route supplies the editable role matrix and member override controls.
  permissions: {
    title: "Permissions",
    description: "Organization role permissions and individual member overrides.",
    resources: [],
  },
};

export const Route = createFileRoute("/app/$module")({
  head: ({ params }) =>
    pageHead({
      title: "OneCore workspace module",
      description: "Authenticated OneCore business operations.",
      path: "/app/" + params.module,
      noindex: true,
    }),
  component: ModulePage,
});

function rowsFrom(value: unknown): Record<string, unknown>[] {
  if (Array.isArray(value)) return value as Record<string, unknown>[];
  if (value && typeof value === "object") {
    const obj = value as Record<string, unknown>;
    for (const key of ["items", "results", "records", "data", "rows", "entries"])
      if (Array.isArray(obj[key])) return obj[key] as Record<string, unknown>[];
    return [obj];
  }
  return [];
}

type GuidedValue = Record<string, unknown>;
const fieldLabel = (key: string) =>
  key.replaceAll("_", " ").replace(/\b\w/g, (value) => value.toUpperCase());
const choiceFields: Record<string, string[]> = {
  source_type: ["sales_order", "purchase_order", "work_order", "manual"],
  method: ["cash", "mpesa", "card", "bank_transfer", "wallet"],
  status: [
    "draft",
    "pending",
    "submitted",
    "approved",
    "rejected",
    "cancelled",
    "quarantined",
    "released",
    "active",
    "inactive",
    "present",
    "absent",
    "late",
    "excused",
    "available",
    "occupied",
    "cleaning",
    "maintenance",
    "received",
    "validated",
    "completed",
    "applied",
    "screening",
    "shortlisted",
    "interview",
    "offered",
    "hired",
    "withdrawn",
    "pending_signature",
    "renewal_due",
    "expired",
    "terminated",
    "not_started",
    "in_progress",
    "awaiting_documents",
    "ready_to_work",
    "enrolled",
    "failed",
    "investigation",
    "hearing_scheduled",
    "decision_pending",
    "warning_issued",
    "appealed",
    "closed",
  ],
  interview_type: ["phone", "video", "onsite", "technical", "panel"],
  outcome: ["passed", "failed", "follow_up"],
  currency: ["KES", "USD", "EUR", "GBP", "TZS", "UGX"],
  position_type: ["asset", "liability"],
  unit: ["unit", "piece", "kg", "g", "litre", "metre", "box", "pack"],
  reason: ["damaged", "expired", "customer_return", "supplier_return", "count_variance", "other"],
  priority: ["low", "normal", "routine", "high", "urgent", "stat"],
  decision: ["approved", "rejected", "accepted", "verified", "declined"],
  transaction_type: ["deposit", "withdrawal", "transfer", "contribution", "fee", "adjustment"],
  account_type: ["savings", "share_capital", "loan", "current"],
  sex: ["female", "male", "other", "unspecified"],
  gender: ["female", "male", "other", "unspecified"],
  frequency: ["daily", "weekly", "twice_daily", "three_times_daily", "once_daily", "monthly"],
  route: ["oral", "topical", "intravenous", "intramuscular", "subcutaneous", "inhaled"],
  specimen_type: ["blood", "urine", "stool", "swab", "tissue", "other"],
  disposition: ["home", "transfer", "referred", "deceased", "other"],
  property_type: ["residential", "commercial", "industrial", "mixed_use"],
  billing_frequency: ["weekly", "monthly", "quarterly", "annually"],
  reservation_status: ["tentative", "confirmed", "checked_in", "checked_out", "cancelled"],
  task_type: ["cleaning", "inspection", "maintenance", "linen", "other"],
  movement_type: ["receipt", "issue", "adjustment", "transfer", "waste"],
  channel: ["cash", "mpesa", "bank_transfer", "card", "wallet"],
  environment: ["sandbox", "production"],
  role: [
    "owner",
    "admin",
    "manager",
    "staff",
    "viewer",
    "teacher",
    "registrar",
    "bursar",
    "clinician",
    "nurse",
    "pharmacist",
    "lab_technician",
    "pathologist",
    "teller",
    "credit_officer",
    "credit_committee",
    "finance_officer",
    "property_manager",
    "front_desk",
    "housekeeping",
    "cashier",
    "kitchen",
    "supervisor",
    "technician",
  ],
};
const numericKey = (key: string) =>
  !/^(branch_id|organization_id|tenant_id)$|^(client|external|transaction)_/.test(key) &&
  /(^id$|_ids?$|quantity|amount|price|cost|rate|percent|balance|cash|count|days|points|tax|discount|debit|credit|salary)/i.test(
    key,
  );
const dateKey = (key: string) =>
  /date|scheduled_at|signed_at|expires_at|created_at|offline_created_at/i.test(key);
export function GuidedPayloadForm({
  value,
  onChange,
}: {
  value: string;
  onChange: (next: string) => void;
}) {
  const data = useMemo<GuidedValue>(() => {
    try {
      const parsed = JSON.parse(value);
      return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
    } catch {
      return {};
    }
  }, [value]);
  const write = (next: GuidedValue) => onChange(json(next));
  const scalar = (key: string, current: unknown, update: (v: unknown) => void) => {
    const choices = choiceFields[key];
    if (typeof current === "boolean")
      return (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={current}
            onChange={(e) => update(e.target.checked)}
            className="size-4"
          />{" "}
          {fieldLabel(key)}
        </label>
      );
    if (choices)
      return (
        <label className="block text-sm">
          {fieldLabel(key)}
          <select
            value={String(current ?? choices[0])}
            onChange={(e) => update(e.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          >
            {choices.map((x) => (
              <option key={x} value={x}>
                {fieldLabel(x)}
              </option>
            ))}
          </select>
        </label>
      );
    const inputType = dateKey(key)
      ? String(current ?? "").includes("T") || key === "scheduled_at" || key === "signed_at"
        ? "datetime-local"
        : "date"
      : numericKey(key) || typeof current === "number"
        ? "number"
        : "text";
    const shown =
      inputType === "datetime-local" ? String(current ?? "").slice(0, 16) : String(current ?? "");
    return (
      <label className="block min-w-0 text-sm">
        {fieldLabel(key)}
        <input
          type={inputType}
          step={inputType === "number" ? "any" : undefined}
          value={shown}
          onChange={(e) =>
            update(
              inputType === "number"
                ? typeof current === "string"
                  ? e.target.value
                  : e.target.value === ""
                    ? key.endsWith("_id")
                      ? null
                      : ""
                    : Number(e.target.value)
                : inputType === "datetime-local" && e.target.value
                  ? new Date(e.target.value).toISOString()
                  : e.target.value,
            )
          }
          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
        />
      </label>
    );
  };
  const renderObject = (obj: GuidedValue, update: (next: GuidedValue) => void, prefix: string) => (
    <div className="grid gap-3 sm:grid-cols-2">
      {Object.entries(obj).map(([key, current]) => {
        if (Array.isArray(current)) {
          const items = current as unknown[];
          const setItems = (next: unknown[]) => update({ ...obj, [key]: next });
          const template = items.find((x) => x && typeof x === "object" && !Array.isArray(x)) as
            GuidedValue | undefined;
          return (
            <fieldset key={prefix + key} className="space-y-3 rounded-lg border p-3 sm:col-span-2">
              <legend className="px-1 text-sm font-semibold">{fieldLabel(key)}</legend>
              {items.map((item, index) => (
                <div key={index} className="rounded-md bg-muted/30 p-3">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-medium text-muted-foreground">
                      {fieldLabel(key)} #{index + 1}
                    </span>
                    <button
                      type="button"
                      onClick={() => setItems(items.filter((_, i) => i !== index))}
                      className="text-xs text-destructive underline"
                    >
                      Remove
                    </button>
                  </div>
                  {item && typeof item === "object" && !Array.isArray(item)
                    ? renderObject(
                        item as GuidedValue,
                        (next) =>
                          setItems(items.map((x, i) => (i === index ? next : (x as GuidedValue)))),
                        prefix + key + index,
                      )
                    : scalar(key, item, (next) =>
                        setItems(items.map((x, i) => (i === index ? next : x))),
                      )}
                </div>
              ))}
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() =>
                  setItems([
                    ...items,
                    template
                      ? Object.fromEntries(
                          Object.entries(template).map(([k, v]) => [
                            k,
                            typeof v === "number" ? 0 : typeof v === "boolean" ? false : "",
                          ]),
                        )
                      : numericKey(key)
                        ? 0
                        : "",
                  ])
                }
              >
                <Plus className="mr-1 size-4" /> Add {fieldLabel(key).replace(/s$/, "")}
              </Button>
            </fieldset>
          );
        }
        if (current && typeof current === "object")
          return (
            <fieldset key={prefix + key} className="space-y-3 rounded-lg border p-3 sm:col-span-2">
              <legend className="px-1 text-sm font-semibold">{fieldLabel(key)}</legend>
              {renderObject(
                current as GuidedValue,
                (next) => update({ ...obj, [key]: next }),
                prefix + key,
              )}
            </fieldset>
          );
        return (
          <div key={prefix + key}>
            {scalar(key, current, (next) => update({ ...obj, [key]: next }))}
          </div>
        );
      })}
    </div>
  );
  return (
    <div className="space-y-3">
      <p className="text-xs text-muted-foreground">
        Complete the fields below. Add or remove line items as needed; OneCore validates the final
        transaction.
      </p>
      {renderObject(data, write, "root")}
    </div>
  );
}

type OrganizationModuleSettings = {
  enabled_modules: string[];
  entitled_modules: string[];
  available_to_activate: string[];
  not_entitled: string[];
  subscription_status: string;
  plan_code: string | null;
};

type RolePermissionRow = { role: string; permissions: Record<string, boolean> };

type MembershipOverride = {
  permission_key: string;
  allowed: boolean;
  reason: string;
  updated_at?: string | null;
};

function MembershipOverrideEditor({ org, role }: { org: string; role: string }) {
  const qc = useQueryClient();
  const [membershipId, setMembershipId] = useState("");
  const [permissionKey, setPermissionKey] = useState("hr.read");
  const [allowed, setAllowed] = useState(true);
  const [reason, setReason] = useState("");
  const validId = /^\d+$/.test(membershipId);
  const overrides = useQuery({
    queryKey: ["membership-permission-overrides", org, membershipId],
    queryFn: () =>
      apiRequest<MembershipOverride[]>(
        "/workspace/permissions/memberships/" + membershipId + "/overrides",
      ),
    enabled: role === "org_admin" && validId,
    retry: false,
  });
  const save = useMutation({
    mutationFn: () =>
      apiRequest(
        "/workspace/permissions/memberships/" +
          membershipId +
          "/overrides/" +
          encodeURIComponent(permissionKey),
        {
          method: "PUT",
          body: { allowed, reason: reason.trim() },
        },
      ),
    onSuccess: async () => {
      toast.success("Member permission override saved");
      setReason("");
      await qc.invalidateQueries({
        queryKey: ["membership-permission-overrides", org, membershipId],
      });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const remove = useMutation({
    mutationFn: (key: string) =>
      apiRequest(
        "/workspace/permissions/memberships/" +
          membershipId +
          "/overrides/" +
          encodeURIComponent(key),
        { method: "DELETE" },
      ),
    onSuccess: async () => {
      toast.success("Member override removed");
      await qc.invalidateQueries({
        queryKey: ["membership-permission-overrides", org, membershipId],
      });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  if (role !== "org_admin")
    return (
      <div className="rounded-xl border bg-muted/30 p-4 text-sm text-muted-foreground">
        Only the organization administrator can configure individual permission overrides.
      </div>
    );
  return (
    <div className="space-y-4 rounded-xl border bg-card p-5">
      <div>
        <h3 className="font-semibold">Individual member permission overrides</h3>
        <p className="mt-1 text-sm text-muted-foreground">
          Use the membership ID from Organization Members. Overrides are audited and cannot change
          an organization administrator's own or peer access.
        </p>
      </div>
      <label className="block max-w-sm text-sm">
        Membership ID
        <input
          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          inputMode="numeric"
          value={membershipId}
          onChange={(event) => setMembershipId(event.target.value)}
          placeholder="Membership ID"
        />
      </label>
      {validId && (
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-sm">
              Permission key
              <input
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                value={permissionKey}
                onChange={(event) => setPermissionKey(event.target.value)}
                placeholder="finance.read"
              />
            </label>
            <label className="block text-sm">
              Reason
              <input
                className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                minLength={3}
                maxLength={500}
                required
              />
            </label>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={allowed}
              onChange={(event) => setAllowed(event.target.checked)}
              className="size-4"
            />
            Allow this permission (unchecked explicitly denies it)
          </label>
          <Button
            disabled={save.isPending || permissionKey.trim().length < 3 || reason.trim().length < 3}
            onClick={() => save.mutate()}
          >
            {save.isPending ? "Saving…" : "Save member override"}
          </Button>
          {overrides.isError ? (
            <p className="text-sm text-destructive">{describeApiError(overrides.error)}</p>
          ) : overrides.isPending ? (
            <p className="text-sm text-muted-foreground">Loading current overrides…</p>
          ) : (
            <div className="space-y-2">
              <h4 className="font-medium">Current overrides</h4>
              {(overrides.data ?? []).length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No individual overrides for this membership.
                </p>
              ) : (
                overrides.data?.map((item) => (
                  <div
                    key={item.permission_key}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3"
                  >
                    <div>
                      <p className="text-sm font-medium">
                        {item.permission_key} · {item.allowed ? "Allowed" : "Denied"}
                      </p>
                      <p className="text-xs text-muted-foreground">{item.reason}</p>
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={remove.isPending}
                      onClick={() => remove.mutate(item.permission_key)}
                    >
                      Remove override
                    </Button>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function RolePermissionEditor({ org, role }: { org: string; role: string }) {
  const qc = useQueryClient();
  const matrix = useQuery({
    queryKey: ["organization-role-permissions", org],
    queryFn: () => apiRequest<RolePermissionRow[]>("/workspace/permissions/roles"),
    enabled: !!org && role === "org_admin",
    retry: false,
  });
  const [selectedRole, setSelectedRole] = useState("");
  const [permissions, setPermissions] = useState<Record<string, boolean>>({});
  const editableRoles = (matrix.data ?? []).filter((item) => item.role !== "org_admin");
  const selected = editableRoles.find((item) => item.role === selectedRole);
  useEffect(() => {
    if (!selectedRole && editableRoles.length) setSelectedRole(editableRoles[0].role);
  }, [editableRoles, selectedRole]);
  useEffect(() => {
    if (selected) setPermissions(selected.permissions);
  }, [selectedRole, matrix.data]);
  const save = useMutation({
    mutationFn: () =>
      apiRequest("/workspace/permissions/roles/" + encodeURIComponent(selectedRole), {
        method: "PUT",
        body: {
          permissions: Object.entries(permissions).map(([permission_key, allowed]) => ({
            permission_key,
            allowed,
          })),
        },
      }),
    onSuccess: async () => {
      toast.success("Role permissions saved");
      await qc.invalidateQueries({ queryKey: ["organization-role-permissions", org] });
      await qc.invalidateQueries({ queryKey: ["workspace-access", org] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  if (role !== "org_admin")
    return (
      <div className="rounded-xl border bg-muted/30 p-4 text-sm text-muted-foreground">
        Only the organization administrator can configure the organization permission matrix.
      </div>
    );
  if (matrix.isPending)
    return (
      <div className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">
        Loading organization role permissions…
      </div>
    );
  if (matrix.isError || !matrix.data)
    return (
      <div
        role="alert"
        className="rounded-xl border border-destructive/30 p-4 text-sm text-destructive"
      >
        {describeApiError(matrix.error)}
      </div>
    );
  return (
    <div className="space-y-4 rounded-xl border bg-card p-5">
      <div>
        <h3 className="font-semibold">Role permission configuration</h3>
        <p className="mt-1 text-sm text-muted-foreground">
          Configure the complete permission matrix for each role. Organization administrator
          permissions are protected and cannot be changed here.
        </p>
      </div>
      <label className="block max-w-sm text-sm">
        Role
        <select
          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          value={selectedRole}
          onChange={(event) => setSelectedRole(event.target.value)}
        >
          {editableRoles.map((item) => (
            <option key={item.role} value={item.role}>
              {item.role.replaceAll("_", " ")}
            </option>
          ))}
        </select>
      </label>
      {selected && (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(permissions)
            .sort(([a], [b]) => a.localeCompare(b))
            .map(([key, allowed]) => (
              <label key={key} className="flex items-center gap-2 rounded-lg border p-2 text-sm">
                <input
                  type="checkbox"
                  checked={Boolean(allowed)}
                  onChange={(event) =>
                    setPermissions((current) => ({ ...current, [key]: event.target.checked }))
                  }
                  className="size-4"
                />
                <span>{key}</span>
              </label>
            ))}
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-muted-foreground">
          {Object.values(permissions).filter(Boolean).length} permissions enabled
        </p>
        <Button disabled={save.isPending || !selectedRole} onClick={() => save.mutate()}>
          {save.isPending ? "Saving…" : "Save role permissions"}
        </Button>
      </div>
    </div>
  );
}

function ModuleActivationEditor({ org, role }: { org: string; role: string }) {
  const qc = useQueryClient();
  const settings = useQuery({
    queryKey: ["organization-module-settings", org],
    queryFn: () => apiRequest<OrganizationModuleSettings>("/workspace/modules"),
    enabled: !!org && role === "org_admin",
    retry: false,
  });
  const [selectedModules, setSelectedModules] = useState<string[]>([]);
  useEffect(() => {
    if (settings.data) setSelectedModules(settings.data.enabled_modules);
  }, [settings.data]);
  const save = useMutation({
    mutationFn: () =>
      apiRequest<{ enabled_modules: string[] }>("/workspace/modules", {
        method: "PUT",
        body: { modules: selectedModules },
      }),
    onSuccess: async () => {
      toast.success("Organization modules updated");
      await qc.invalidateQueries({ queryKey: ["workspace-access", org] });
      await qc.invalidateQueries({ queryKey: ["organization-module-settings", org] });
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  if (role !== "org_admin")
    return (
      <div className="rounded-xl border bg-muted/30 p-4 text-sm text-muted-foreground">
        Only the organization administrator can activate modules. Branch administrators can manage
        branch operations but cannot change subscription module access.
      </div>
    );
  if (settings.isPending)
    return (
      <div className="rounded-xl border bg-card p-5 text-sm text-muted-foreground">
        Loading your subscription entitlements…
      </div>
    );
  if (settings.isError || !settings.data)
    return (
      <div
        role="alert"
        className="rounded-xl border border-destructive/30 p-4 text-sm text-destructive"
      >
        {describeApiError(settings.error)}
      </div>
    );
  return (
    <div className="space-y-4 rounded-xl border bg-card p-5">
      <div>
        <h3 className="font-semibold">Activate subscribed modules</h3>
        <p className="mt-1 text-sm text-muted-foreground">
          Only modules included in your active subscription can be enabled. Changes are enforced by
          the backend on every protected API request; disabling a module preserves its records.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        <span className="rounded-full bg-muted px-2 py-1">
          Plan: {settings.data.plan_code ?? "No active plan"}
        </span>
        <span className="rounded-full bg-muted px-2 py-1">
          Subscription: {settings.data.subscription_status}
        </span>
      </div>
      {settings.data.entitled_modules.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No modules are currently entitled. Contact OneCore subscription administration to activate
          an eligible plan.
        </p>
      ) : (
        <div className="grid gap-2 sm:grid-cols-2">
          {settings.data.entitled_modules.map((moduleKey) => (
            <label
              key={moduleKey}
              className="flex items-center gap-3 rounded-lg border p-3 text-sm"
            >
              <input
                type="checkbox"
                checked={selectedModules.includes(moduleKey)}
                onChange={(event) =>
                  setSelectedModules((current) =>
                    event.target.checked
                      ? [...current, moduleKey].sort()
                      : current.filter((item) => item !== moduleKey),
                  )
                }
                className="size-4"
              />
              <span className="font-medium capitalize">{moduleKey.replaceAll("-", " ")}</span>
              <span className="ml-auto text-xs text-muted-foreground">
                {selectedModules.includes(moduleKey) ? "Enabled" : "Disabled"}
              </span>
            </label>
          ))}
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-muted-foreground">
          {selectedModules.length} of {settings.data.entitled_modules.length} entitled modules
          enabled
        </p>
        <Button
          disabled={
            save.isPending ||
            JSON.stringify([...selectedModules].sort()) ===
              JSON.stringify([...settings.data.enabled_modules].sort())
          }
          onClick={() => save.mutate()}
        >
          {save.isPending ? "Saving…" : "Save module activation"}
        </Button>
      </div>
      {settings.data.not_entitled.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Not included in this plan: {settings.data.not_entitled.join(", ")}. These cannot be
          enabled until the subscription changes.
        </p>
      )}
    </div>
  );
}

function ModulePage() {
  const { module } = Route.useParams();
  const config = modules[module];
  const token = getAccessToken();
  const org = getActiveOrganizationId() ?? "";
  const access = useQuery({
    queryKey: ["workspace-access", org],
    queryFn: () => apiRequest<{ modules: string[]; role?: string }>("/workspace/access"),
    enabled: !!token && !!org,
    retry: false,
  });
  // Treat an incomplete access payload as no granted modules rather than letting
  // the route crash while reading `.includes` and rendering the support workspace.
  const accessibleModules = Array.isArray(access.data?.modules) ? access.data.modules : [];
  const qc = useQueryClient();
  const [selected, setSelected] = useState("");
  const [payload, setPayload] = useState(config?.resources[0]?.payload ?? "{}");
  const [targetId, setTargetId] = useState("");
  const [selectedAction, setSelectedAction] = useState(
    config?.resources[0]?.actions?.[0]?.label ?? "",
  );
  const [actionPayload, setActionPayload] = useState(
    config?.resources[0]?.actions?.[0]?.body ?? "{}",
  );
  const [file, setFile] = useState<File | null>(null);
  const [versionFile, setVersionFile] = useState<File | null>(null);
  const [versionTargetId, setVersionTargetId] = useState("");
  const [folderId, setFolderId] = useState("");
  const [classification, setClassification] = useState("internal");
  const [resultText, setResultText] = useState("");
  const [cashFlowStartDate, setCashFlowStartDate] = useState("2026-01-01");
  const [cashFlowEndDate, setCashFlowEndDate] = useState("2026-12-31");
  const [cashFlowAccountIds, setCashFlowAccountIds] = useState<string[]>([]);
  const [cashFlowRequested, setCashFlowRequested] = useState(false);
  const [taxStartDate, setTaxStartDate] = useState("2026-01-01");
  const [taxEndDate, setTaxEndDate] = useState("2026-12-31");
  const [taxAccountIds, setTaxAccountIds] = useState<string[]>([]);
  const [taxRequested, setTaxRequested] = useState(false);
  const [statementStartDate, setStatementStartDate] = useState("2026-01-01");
  const [statementEndDate, setStatementEndDate] = useState("2026-12-31");
  const [statementRequested, setStatementRequested] = useState(false);
  const current =
    config?.resources.find((x) => x.id === (selected || config.resources[0]?.id)) ??
    config?.resources[0];
  const baseEndpoint =
    module === "documents" && current?.id === "files"
      ? "/files" + (folderId ? "?parent_id=" + encodeURIComponent(folderId) : "")
      : current
        ? typeof current.endpoint === "function"
          ? current.endpoint(org)
          : current.endpoint
        : "";
  const cashFlowAccounts = useQuery({
    queryKey: ["cash-flow-account-options", org],
    queryFn: () =>
      apiRequest<
        Array<{ id: number; code: string; name: string; account_type: string; category?: string }>
      >("/accounting/accounts"),
    enabled:
      module === "finance" &&
      ["cash-flow", "tax-summary"].includes(current?.id ?? "") &&
      !!token &&
      !!org,
    retry: false,
  });
  const endpoint =
    module === "finance" &&
    current?.id === "cash-flow" &&
    cashFlowRequested &&
    cashFlowAccountIds.length
      ? baseEndpoint +
        "?start_date=" +
        encodeURIComponent(cashFlowStartDate) +
        "&end_date=" +
        encodeURIComponent(cashFlowEndDate) +
        cashFlowAccountIds.map((id) => "&cash_account_ids=" + encodeURIComponent(id)).join("")
      : module === "finance" &&
          current?.id === "tax-summary" &&
          taxRequested &&
          taxAccountIds.length
        ? baseEndpoint +
          "?start_date=" +
          encodeURIComponent(taxStartDate) +
          "&end_date=" +
          encodeURIComponent(taxEndDate) +
          taxAccountIds.map((id) => "&tax_account_ids=" + encodeURIComponent(id)).join("")
        : module === "finance" && current?.id === "statements" && statementRequested
          ? baseEndpoint +
            "?start_date=" +
            encodeURIComponent(statementStartDate) +
            "&end_date=" +
            encodeURIComponent(statementEndDate)
          : baseEndpoint;
  const query = useQuery({
    queryKey: ["workspace-module", module, current?.id, org, folderId, endpoint],
    queryFn: () => apiRequest<unknown>(endpoint),
    enabled:
      !!token &&
      !!current &&
      !!org &&
      (current.id !== "cash-flow" || (cashFlowRequested && cashFlowAccountIds.length > 0)) &&
      (current.id !== "tax-summary" || (taxRequested && taxAccountIds.length > 0)) &&
      (current.id !== "statements" || statementRequested),
    retry: false,
  });
  const rows = useMemo(() => rowsFrom(query.data), [query.data]);
  const columns = useMemo(
    () =>
      rows.length
        ? Object.keys(rows[0])
            .filter((k) => !["data", "metadata"].includes(k))
            .slice(0, 10)
        : [],
    [rows],
  );
  const actions = current?.actions ?? [];
  const action = actions.find((x) => x.label === selectedAction) ?? actions[0];

  async function refresh() {
    await qc.invalidateQueries({ queryKey: ["workspace-module", module] });
  }
  function exportCurrentRowsCsv() {
    if (!rows.length || !columns.length) {
      toast.error("There are no report rows to export");
      return;
    }
    const escapeCsv = (value: unknown) =>
      '"' +
      String(
        value == null ? "" : typeof value === "object" ? JSON.stringify(value) : value,
      ).replace(/"/g, '""') +
      '"';
    const csv = [
      columns.map(escapeCsv).join(","),
      ...rows.map((row) => columns.map((column) => escapeCsv(row[column])).join(",")),
    ].join("\r\n");
    const blob = new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download =
      (current?.id ?? "finance-report") + "-" + new Date().toISOString().slice(0, 10) + ".csv";
    anchor.click();
    URL.revokeObjectURL(url);
  }
  async function createRecord(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!current?.createPath) return;
    try {
      const body = JSON.parse(payload);
      if (module === "developer") body.organization_id = Number(org);
      const result = await apiRequest<unknown>(current.createPath, { method: "POST", body });
      setResultText(json(result));
      toast.success("Saved to the OneCore database");
      await refresh();
    } catch (error) {
      toast.error(
        error instanceof SyntaxError ? "The JSON payload is invalid" : describeApiError(error),
      );
    }
  }
  async function runAction(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!action) return;
    try {
      const path = resolveWorkflowActionPath(action.path, targetId);
      const body = action.body === undefined ? undefined : JSON.parse(actionPayload);
      const result = await apiRequest<unknown>(path, {
        method: action.method ?? "POST",
        ...(body === undefined ? {} : { body }),
      });
      setResultText(json(result));
      toast.success("OneCore operation completed");
      await refresh();
    } catch (error) {
      toast.error(
        error instanceof SyntaxError ? "The action JSON is invalid" : describeApiError(error),
      );
    }
  }
  async function fetchPayslipsPdf() {
    const base = getApiBaseUrl();
    const token = getAccessToken();
    const organizationId = getActiveOrganizationId();
    if (!base || !token || !organizationId || !targetId.trim()) {
      throw new Error("Select an organization, sign in and enter the approved payroll run ID");
    }
    const headers: Record<string, string> = {
      Accept: "application/pdf",
      Authorization: `Bearer ${token}`,
      "X-Organization-ID": organizationId,
    };
    const branchId = getActiveBranchId();
    if (branchId) headers["X-Branch-ID"] = branchId;
    const response = await fetch(
      `${base}/api/v1/payroll/runs/${encodeURIComponent(targetId.trim())}/payslips.pdf`,
      {
        headers,
        cache: "no-store",
      },
    );
    if (!response.ok) {
      const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
      throw new Error(payload?.detail || `Payslip PDF request failed (${response.status})`);
    }
    if (!response.headers.get("content-type")?.toLowerCase().includes("application/pdf")) {
      throw new Error("The payroll service did not return a PDF document");
    }
    const blob = await response.blob();
    if (blob.size < 8) throw new Error("The payroll service returned an empty PDF");
    const signature = new Uint8Array(await blob.slice(0, 5).arrayBuffer());
    if (String.fromCharCode(...signature) !== "%PDF-")
      throw new Error("The downloaded document is not a valid PDF");
    return blob;
  }
  async function downloadPayslipsPdf() {
    try {
      const blob = await fetchPayslipsPdf();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `onecore-payslips-run-${targetId.trim()}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
      toast.success("Payslip PDF downloaded");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : describeApiError(error));
    }
  }
  async function printPayslipsPdf() {
    try {
      const blob = await fetchPayslipsPdf();
      const url = URL.createObjectURL(blob);
      const opened = window.open(url, "_blank");
      if (!opened) {
        URL.revokeObjectURL(url);
        toast.error("Allow pop-ups to open the payslip PDF for printing");
        return;
      }
      opened.opener = null;
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }

  function printPayslips() {
    let parsed: unknown;
    try {
      parsed = JSON.parse(resultText);
    } catch {
      toast.error("Load payslips from the API before printing");
      return;
    }
    const rows = Array.isArray(parsed)
      ? parsed
      : parsed &&
          typeof parsed === "object" &&
          Array.isArray((parsed as { payslips?: unknown[] }).payslips)
        ? (parsed as { payslips: unknown[] }).payslips
        : [];
    if (!rows.length) {
      toast.error("The API response contains no payslips to print");
      return;
    }
    const escapeHtml = (value: unknown) =>
      String(value ?? "—").replace(
        /[&<>"']/g,
        (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch] ?? ch,
      );
    const fields: [string, string][] = [
      ["Employee number", "employee_number"],
      ["Employee", "employee_name"],
      ["Currency", "currency"],
      ["Gross pay", "gross_pay"],
      ["Taxable pay", "taxable_pay"],
      ["PAYE", "paye"],
      ["Employee NSSF", "nssf_employee"],
      ["Employee SHIF", "shif_employee"],
      ["Employee Housing Levy", "housing_levy_employee"],
      ["Employee pension", "pension_employee"],
      ["Total deductions", "total_deductions"],
      ["Net pay", "net_pay"],
      ["Employer NSSF", "nssf_employer"],
      ["Employer Housing Levy", "housing_levy_employer"],
    ];
    const sections = rows
      .map((raw, index) => {
        const row = raw && typeof raw === "object" ? (raw as Record<string, unknown>) : {};
        const body = fields
          .map(
            ([label, key]) =>
              `<tr><th>${escapeHtml(label)}</th><td>${escapeHtml(row[key])}</td></tr>`,
          )
          .join("");
        const snapshot =
          row.snapshot && typeof row.snapshot === "object"
            ? JSON.stringify(row.snapshot, null, 2)
            : "";
        return `<article><h2>Payslip ${index + 1}: ${escapeHtml(row.employee_name)}</h2><table>${body}</table>${snapshot ? `<details><summary>Pay calculation detail</summary><pre>${escapeHtml(snapshot)}</pre></details>` : ""}</article>`;
      })
      .join("");
    const printWindow = window.open("", "_blank");
    if (!printWindow) {
      toast.error("Allow pop-ups to print payslips");
      return;
    }
    printWindow.opener = null;
    printWindow.document.write(
      `<!doctype html><html><head><title>OneCore Payslips</title><style>body{font:14px Arial,sans-serif;color:#111;margin:24px}h1{font-size:22px}article{page-break-after:always;break-after:page;margin:0 0 28px}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px;border:1px solid #ccc}th{width:42%;background:#f5f5f5}pre{white-space:pre-wrap;font-size:10px}@media print{button{display:none}}</style></head><body><h1>OneCore Payroll Payslips</h1><p>Generated from the authenticated payroll API response.</p>${sections}<script>window.onload=()=>window.print()</script></body></html>`,
    );
    printWindow.document.close();
  }

  async function uploadFile(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    try {
      const result = await apiUpload<unknown>(
        "/files/upload" +
          (targetId.trim() ? "?parent_id=" + encodeURIComponent(targetId.trim()) : ""),
        file,
        { classification },
      );
      setResultText(json(result));
      toast.success("File uploaded and scanned");
      setFile(null);
      await refresh();
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function uploadVersion(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!versionFile || !versionTargetId.trim()) return;
    try {
      const result = await apiUpload<unknown>(
        "/files/" + encodeURIComponent(versionTargetId.trim()) + "/versions",
        versionFile,
      );
      setResultText(json(result));
      toast.success("New file version uploaded and scanned");
      setVersionFile(null);
      await refresh();
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }
  async function downloadFile() {
    if (!targetId.trim()) {
      toast.error("Enter the file ID first");
      return;
    }
    try {
      const result = await apiRequest<{ url: string }>(
        "/files/" + encodeURIComponent(targetId.trim()) + "/download",
      );
      window.open(result.url, "_blank", "noopener,noreferrer");
    } catch (error) {
      toast.error(describeApiError(error));
    }
  }

  if (!config)
    return (
      <SiteLayout>
        <Section>
          <EmptyNotice
            title="Module not found"
            body="Choose a module from your workspace."
            action={
              <Link to="/app" className="text-primary underline">
                Back to workspace
              </Link>
            }
          />
        </Section>
      </SiteLayout>
    );
  return (
    <SiteLayout>
      <PageHero eyebrow="Business operations" title={config.title} intro={config.description}>
        <Link
          to="/app"
          className="inline-flex items-center gap-2 text-sm font-semibold text-primary-foreground underline"
        >
          <ArrowLeft className="size-4" /> Back to workspace
        </Link>
      </PageHero>
      <Section>
        <div className="grid gap-5 pb-8 lg:grid-cols-[232px_minmax(0,1fr)] xl:gap-7">
          <WorkspaceSidebar />
          <div>
            {!token ? (
              <EmptyNotice
                title="Sign in required"
                body="This module requires an authenticated OneCore account."
                action={
                  <Link to="/login" className="text-primary underline">
                    Sign in
                  </Link>
                }
              />
            ) : !org ? (
              <EmptyNotice
                title="Select an organization"
                body="Choose an active organization in your workspace before using tenant-scoped services."
                action={
                  <Link to="/app" className="text-primary underline">
                    Open workspace
                  </Link>
                }
              />
            ) : access.isPending ? (
              <div className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">
                Verifying your module access…
              </div>
            ) : access.isError ? (
              <EmptyNotice
                title="Access could not be verified"
                body={describeApiError(access.error)}
                action={
                  <Link to="/app" className="text-primary underline">
                    Return to workspace
                  </Link>
                }
              />
            ) : !accessibleModules.includes(module) ? (
              <EmptyNotice
                title="Module access is not enabled"
                body="This module is not included in your organization's active subscription or your assigned role. Contact your organization administrator if you need access."
                action={
                  <Link to="/app" className="text-primary underline">
                    Return to workspace
                  </Link>
                }
              />
            ) : (
              <div className="min-w-0 space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4">
                  <div className="flex items-center gap-2 text-sm text-muted-foreground">
                    <Database className="size-4" /> Live OneCore API · selected organization
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {module === "finance" && (
                      <>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={exportCurrentRowsCsv}
                          disabled={!rows.length}
                        >
                          <Download className="mr-2 size-4" /> Export CSV
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => window.print()}
                          disabled={!rows.length}
                        >
                          Print / Save PDF
                        </Button>
                      </>
                    )}
                    <Button
                      variant="outline"
                      onClick={() => query.refetch()}
                      disabled={query.isFetching}
                    >
                      <RefreshCw
                        className={query.isFetching ? "mr-2 size-4 animate-spin" : "mr-2 size-4"}
                      />{" "}
                      Refresh data
                    </Button>
                  </div>
                </div>
                {module === "customer-admin" && current?.id === "member-overrides" && (
                  <MembershipOverrideEditor org={org} role={access.data?.role ?? ""} />
                )}
                {module === "customer-admin" && current?.id === "role-permissions" && (
                  <RolePermissionEditor org={org} role={access.data.role ?? ""} />
                )}
                {module === "customer-admin" && current?.id === "module-activation" && (
                  <ModuleActivationEditor org={org} role={access.data.role ?? ""} />
                )}
                {module === "finance" && (
                  <div className="rounded-lg border bg-muted/30 p-4 text-sm">
                    <strong>Finance controls:</strong> FX rates are entered as foreign-currency
                    units per one unit of your base currency. With KES base and USD 1 = KES 130, use
                    about 0.0076923077 USD per KES. Budget creation requires an open fiscal-period
                    ID and revenue/expense ledger accounts.
                  </div>
                )}
                {module === "finance" && current?.id === "cash-flow" && (
                  <form
                    onSubmit={(event) => {
                      event.preventDefault();
                      if (cashFlowEndDate < cashFlowStartDate) {
                        toast.error("End date must not precede start date");
                        return;
                      }
                      if (!cashFlowAccountIds.length) {
                        toast.error("Select at least one cash or bank asset account");
                        return;
                      }
                      setCashFlowRequested(true);
                    }}
                    className="space-y-4 rounded-xl border bg-card p-5"
                  >
                    <div>
                      <h3 className="font-semibold">Cash-flow report filters</h3>
                      <p className="mt-1 text-sm text-muted-foreground">
                        Choose the cash and bank asset accounts included in this ledger-derived
                        report. Do not select receivable or fixed-asset accounts.
                      </p>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <label className="block text-sm">
                        Start date
                        <input
                          required
                          type="date"
                          value={cashFlowStartDate}
                          onChange={(event) => setCashFlowStartDate(event.target.value)}
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                      <label className="block text-sm">
                        End date
                        <input
                          required
                          type="date"
                          min={cashFlowStartDate}
                          value={cashFlowEndDate}
                          onChange={(event) => setCashFlowEndDate(event.target.value)}
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                    </div>
                    {cashFlowAccounts.isPending ? (
                      <p className="text-sm text-muted-foreground">
                        Loading organization asset accounts…
                      </p>
                    ) : cashFlowAccounts.isError ? (
                      <p role="alert" className="text-sm text-destructive">
                        {describeApiError(cashFlowAccounts.error)}
                      </p>
                    ) : (
                      <fieldset className="space-y-2">
                        <legend className="text-sm font-medium">Cash and bank accounts</legend>
                        <div className="grid gap-2 sm:grid-cols-2">
                          {cashFlowAccounts.data
                            ?.filter((account) => account.account_type === "asset")
                            .map((account) => (
                              <label
                                key={account.id}
                                className="flex items-center gap-2 rounded-lg border p-3 text-sm"
                              >
                                <input
                                  type="checkbox"
                                  checked={cashFlowAccountIds.includes(String(account.id))}
                                  onChange={(event) =>
                                    setCashFlowAccountIds((current) =>
                                      event.target.checked
                                        ? [...current, String(account.id)]
                                        : current.filter((id) => id !== String(account.id)),
                                    )
                                  }
                                  className="size-4"
                                />
                                <span>
                                  <strong>{account.code}</strong> · {account.name}
                                </span>
                              </label>
                            ))}
                        </div>
                      </fieldset>
                    )}
                    <Button
                      type="submit"
                      disabled={
                        cashFlowAccounts.isPending ||
                        cashFlowAccounts.isError ||
                        !cashFlowAccountIds.length
                      }
                    >
                      Run cash-flow report
                    </Button>
                  </form>
                )}
                {module === "finance" && current?.id === "statements" && (
                  <form
                    onSubmit={(event) => {
                      event.preventDefault();
                      if (statementEndDate < statementStartDate) {
                        toast.error("End date must not precede start date");
                        return;
                      }
                      setStatementRequested(true);
                    }}
                    className="space-y-4 rounded-xl border bg-card p-5"
                  >
                    <div>
                      <h3 className="font-semibold">Financial statement reporting period</h3>
                      <p className="mt-1 text-sm text-muted-foreground">
                        The profit-and-loss report uses activity inside this period. The balance
                        sheet is calculated as at the end date from posted ledger balances.
                      </p>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <label className="block text-sm">
                        Start date
                        <input
                          required
                          type="date"
                          value={statementStartDate}
                          onChange={(event) => setStatementStartDate(event.target.value)}
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                      <label className="block text-sm">
                        End date
                        <input
                          required
                          type="date"
                          min={statementStartDate}
                          value={statementEndDate}
                          onChange={(event) => setStatementEndDate(event.target.value)}
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                    </div>
                    <Button type="submit">Run financial statements</Button>
                  </form>
                )}
                {module === "finance" && current?.id === "tax-summary" && (
                  <form
                    onSubmit={(event) => {
                      event.preventDefault();
                      if (taxEndDate < taxStartDate) {
                        toast.error("End date must not precede start date");
                        return;
                      }
                      if (!taxAccountIds.length) {
                        toast.error("Select at least one input/output tax ledger account");
                        return;
                      }
                      setTaxRequested(true);
                    }}
                    className="space-y-4 rounded-xl border bg-card p-5"
                  >
                    <div>
                      <h3 className="font-semibold">Tax ledger workpaper filters</h3>
                      <p className="mt-1 text-sm text-muted-foreground">
                        Select input-tax asset and output-tax liability accounts. This is a ledger
                        reconciliation workpaper, not a statutory tax filing or KRA certification.
                      </p>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <label className="block text-sm">
                        Start date
                        <input
                          required
                          type="date"
                          value={taxStartDate}
                          onChange={(event) => setTaxStartDate(event.target.value)}
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                      <label className="block text-sm">
                        End date
                        <input
                          required
                          type="date"
                          min={taxStartDate}
                          value={taxEndDate}
                          onChange={(event) => setTaxEndDate(event.target.value)}
                          className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                        />
                      </label>
                    </div>
                    {cashFlowAccounts.isPending ? (
                      <p className="text-sm text-muted-foreground">
                        Loading organization tax accounts…
                      </p>
                    ) : cashFlowAccounts.isError ? (
                      <p role="alert" className="text-sm text-destructive">
                        {describeApiError(cashFlowAccounts.error)}
                      </p>
                    ) : (
                      <fieldset className="space-y-2">
                        <legend className="text-sm font-medium">Input/output tax accounts</legend>
                        <div className="grid gap-2 sm:grid-cols-2">
                          {cashFlowAccounts.data
                            ?.filter(
                              (account) =>
                                account.account_type === "asset" ||
                                account.account_type === "liability",
                            )
                            .map((account) => (
                              <label
                                key={account.id}
                                className="flex items-center gap-2 rounded-lg border p-3 text-sm"
                              >
                                <input
                                  type="checkbox"
                                  checked={taxAccountIds.includes(String(account.id))}
                                  onChange={(event) =>
                                    setTaxAccountIds((current) =>
                                      event.target.checked
                                        ? [...current, String(account.id)]
                                        : current.filter((id) => id !== String(account.id)),
                                    )
                                  }
                                  className="size-4"
                                />
                                <span>
                                  <strong>{account.code}</strong> · {account.name}{" "}
                                  <span className="text-muted-foreground">
                                    ({account.account_type})
                                  </span>
                                </span>
                              </label>
                            ))}
                        </div>
                      </fieldset>
                    )}
                    <Button
                      type="submit"
                      disabled={
                        cashFlowAccounts.isPending ||
                        cashFlowAccounts.isError ||
                        !taxAccountIds.length
                      }
                    >
                      Run tax workpaper
                    </Button>
                  </form>
                )}
                {module === "finance" && current?.id === "bank-statements" && (
                  <BankStatementCsvImport onComplete={refresh} />
                )}
                {module === "hr" && (
                  <div className="rounded-lg border bg-muted/30 p-4 text-sm">
                    <strong>Payroll controls:</strong> Activate a statutory rule set only after
                    independent review of current official KRA, NSSF and SHA evidence. Payment
                    batches record externally confirmed payment references; they do not initiate
                    transfers. Statutory return schedules are not proof of filing with an authority.
                  </div>
                )}
                <div className="grid gap-5 lg:grid-cols-[220px_240px_minmax(0,1fr)]">
                  <aside aria-label="Workspace sidebar" className="rounded-xl border bg-card p-3">
                    <p className="px-3 py-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      Workspace modules
                    </p>
                    <nav className="space-y-1">
                      {Object.entries(modules)
                        .filter(([key]) => access.data.modules.includes(key))
                        .map(([key, item]) => (
                          <a
                            key={key}
                            href={"/app/" + key}
                            aria-current={module === key ? "page" : undefined}
                            className={
                              "block rounded-lg px-3 py-2 text-sm " +
                              (module === key
                                ? "bg-primary text-primary-foreground font-semibold"
                                : "hover:bg-muted")
                            }
                          >
                            {item.title}
                          </a>
                        ))}
                    </nav>
                    <a
                      href="/app"
                      className="mt-3 block rounded-lg px-3 py-2 text-sm font-semibold text-primary hover:bg-muted"
                    >
                      Workspace home
                    </a>
                  </aside>
                  <nav
                    aria-label="Module resources"
                    className="space-y-1 rounded-xl border bg-card p-3"
                  >
                    {config.resources.map((item) => (
                      <button
                        key={item.id}
                        onClick={() => {
                          setSelected(item.id);
                          setPayload(item.payload ?? "{}");
                          setSelectedAction(item.actions?.[0]?.label ?? "");
                          setActionPayload(item.actions?.[0]?.body ?? "{}");
                          setResultText("");
                          if (item.id === "cash-flow") setCashFlowRequested(false);
                          if (item.id === "tax-summary") setTaxRequested(false);
                          if (item.id === "statements") setStatementRequested(false);
                          if (item.id === "tax-summary") setTaxRequested(false);
                          if (item.id === "statements") setStatementRequested(false);
                        }}
                        className={
                          "w-full rounded-lg px-3 py-2 text-left text-sm " +
                          (current?.id === item.id
                            ? "bg-primary text-primary-foreground"
                            : "hover:bg-muted")
                        }
                      >
                        {item.label}
                      </button>
                    ))}
                  </nav>
                  <div className="min-w-0 space-y-5">
                    <div className="rounded-2xl border border-border/80 bg-card p-5 shadow-elevated">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h2 className="text-lg font-semibold">{current?.label}</h2>
                          <p className="mt-1 break-all text-xs text-muted-foreground">
                            GET {endpoint.startsWith("/api/v1/") ? endpoint : "/api/v1" + endpoint}
                          </p>
                        </div>
                        <span className="rounded-full bg-muted px-3 py-1 text-xs">
                          Live records
                        </span>
                      </div>
                      {(current?.id === "cash-flow" && !cashFlowRequested) ||
                      (current?.id === "tax-summary" && !taxRequested) ||
                      (current?.id === "statements" && !statementRequested) ? (
                        <p className="mt-5 text-sm text-muted-foreground">
                          {current?.id === "tax-summary"
                            ? "Choose a reporting period and input/output tax ledger accounts above, then run the workpaper."
                            : current?.id === "statements"
                              ? "Choose the financial statement reporting period above, then run the report."
                              : "Choose a reporting period and at least one cash/bank account above, then run the report."}
                        </p>
                      ) : query.isPending ? (
                        <p className="mt-5 text-sm text-muted-foreground">Loading live records…</p>
                      ) : query.isError ? (
                        <div
                          role="alert"
                          className="mt-5 rounded-lg border border-destructive/30 p-4"
                        >
                          <p className="font-semibold">The API request failed</p>
                          <p className="mt-2 text-sm text-muted-foreground">
                            {describeApiError(query.error)}
                          </p>
                          <p className="mt-2 text-xs text-muted-foreground">
                            Check your organization role, module entitlement and API configuration.
                            No sample records are substituted.
                          </p>
                        </div>
                      ) : rows.length === 0 ? (
                        <p className="mt-5 rounded-lg bg-muted/40 p-5 text-sm text-muted-foreground">
                          The OneCore API returned no records for this organization.
                        </p>
                      ) : (
                        <div className="mt-5 overflow-x-auto">
                          <table className="w-full min-w-[620px] text-left text-sm">
                            <thead className="bg-muted/60">
                              <tr>
                                {columns.map((col) => (
                                  <th key={col} className="px-3 py-3 font-semibold capitalize">
                                    {col.replaceAll("_", " ")}
                                  </th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {rows.slice(0, 250).map((row, i) => (
                                <tr key={String(row.id ?? i)} className="border-t">
                                  {columns.map((col) => (
                                    <td key={col} className="max-w-[260px] truncate px-3 py-3">
                                      {row[col] == null
                                        ? "—"
                                        : typeof row[col] === "object"
                                          ? JSON.stringify(row[col])
                                          : String(row[col])}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                    {current?.createPath && (
                      <div className="rounded-xl border bg-card p-5">
                        <div className="flex items-center gap-2">
                          <Plus className="size-5 text-primary" />
                          <h3 className="font-semibold">Create record</h3>
                        </div>
                        <p className="mt-1 text-xs text-muted-foreground">
                          POST{" "}
                          {current.createPath.startsWith("/api/v1/")
                            ? current.createPath
                            : "/api/v1" + current.createPath}{" "}
                          · The backend validates the request and applies tenant permissions.
                        </p>
                        <form onSubmit={createRecord} className="mt-4 space-y-4">
                          <GuidedPayloadForm value={payload} onChange={setPayload} />
                          <Button type="submit">Save record</Button>
                        </form>
                      </div>
                    )}
                    {actions.length > 0 && (
                      <div className="rounded-xl border bg-card p-5">
                        <div className="flex items-center gap-2">
                          <Play className="size-5 text-primary" />
                          <h3 className="font-semibold">Workflow actions</h3>
                        </div>
                        <form onSubmit={runAction} className="mt-4 space-y-3">
                          <label className="block text-sm">
                            Action
                            <select
                              value={selectedAction || action?.label || ""}
                              onChange={(e) => {
                                setSelectedAction(e.target.value);
                                setActionPayload(
                                  actions.find((x) => x.label === e.target.value)?.body ?? "{}",
                                );
                              }}
                              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            >
                              {actions.map((x) => (
                                <option key={x.label}>{x.label}</option>
                              ))}
                            </select>
                          </label>
                          <label className="block text-sm">
                            Record ID
                            <input
                              required={
                                !!action?.path.includes("{id}") ||
                                !!action?.path.includes("{interview_id}")
                              }
                              value={targetId}
                              onChange={(e) => setTargetId(e.target.value)}
                              placeholder={
                                action?.path.includes("{interview_id}")
                                  ? "Candidate ID, interview ID"
                                  : action?.path.includes("{line_id}")
                                    ? current?.id === "rfqs"
                                      ? "RFQ ID, quotation ID"
                                      : "Statement ID, line ID"
                                    : action?.path.includes("{id}")
                                      ? "Enter the record ID"
                                      : "Not required for this action"
                              }
                              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            />
                          </label>
                          {action?.body !== undefined && (
                            <div className="rounded-lg border p-3">
                              <p className="mb-3 text-sm font-medium">Workflow details</p>
                              <GuidedPayloadForm
                                value={actionPayload}
                                onChange={setActionPayload}
                              />
                            </div>
                          )}
                          <Button type="submit">Run workflow action</Button>
                        </form>
                      </div>
                    )}
                    {module === "documents" && current?.id === "files" && (
                      <div className="rounded-xl border bg-card p-5">
                        <h3 className="font-semibold">Folder navigation</h3>
                        <div className="mt-3 flex gap-2">
                          <input
                            value={folderId}
                            onChange={(e) => setFolderId(e.target.value)}
                            placeholder="Folder ID (blank for root)"
                            className="h-10 min-w-0 flex-1 rounded-md border bg-background px-3"
                          />
                          <Button variant="outline" onClick={() => query.refetch()}>
                            Open folder
                          </Button>
                        </div>
                      </div>
                    )}
                    {module === "documents" && (
                      <div className="rounded-xl border bg-card p-5">
                        <div className="flex items-center gap-2">
                          <Upload className="size-5 text-primary" />
                          <h3 className="font-semibold">Upload a private document</h3>
                        </div>
                        <p className="mt-1 text-xs text-muted-foreground">
                          Uploads are rejected unless private object storage and the malware scanner
                          are configured on the backend.
                        </p>
                        <form onSubmit={uploadFile} className="mt-4 space-y-3">
                          <input
                            required
                            type="file"
                            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                            className="block w-full text-sm"
                          />
                          <label className="block text-sm">
                            Classification
                            <select
                              value={classification}
                              onChange={(e) => setClassification(e.target.value)}
                              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            >
                              <option value="internal">Internal</option>
                              <option value="confidential">Confidential</option>
                              <option value="restricted">Restricted</option>
                            </select>
                          </label>
                          <label className="block text-sm">
                            Parent folder ID (optional)
                            <input
                              value={targetId}
                              onChange={(e) => setTargetId(e.target.value)}
                              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            />
                          </label>
                          <Button type="submit" disabled={!file}>
                            <Upload className="mr-2 size-4" /> Upload and scan
                          </Button>
                        </form>
                        <Button variant="outline" className="mt-3" onClick={downloadFile}>
                          <Download className="mr-2 size-4" /> Download by file ID
                        </Button>
                        <form onSubmit={uploadVersion} className="mt-5 space-y-3 border-t pt-4">
                          <h3 className="font-semibold">Upload a new version</h3>
                          <label className="block text-sm">
                            Existing file ID
                            <input
                              required
                              value={versionTargetId}
                              onChange={(e) => setVersionTargetId(e.target.value)}
                              className="mt-1 h-10 w-full rounded-md border bg-background px-3"
                            />
                          </label>
                          <input
                            required
                            type="file"
                            onChange={(e) => setVersionFile(e.target.files?.[0] ?? null)}
                            className="block w-full text-sm"
                          />
                          <Button type="submit" disabled={!versionFile}>
                            <Upload className="mr-2 size-4" /> Upload new version
                          </Button>
                        </form>
                      </div>
                    )}
                    {module === "developer" && (
                      <div className="rounded-xl border bg-card p-5">
                        <div className="flex items-center gap-2">
                          <KeyRound className="size-5 text-primary" />
                          <h3 className="font-semibold">API credential security</h3>
                        </div>
                        <p className="mt-2 text-sm text-muted-foreground">
                          Production keys require organization-admin privileges. The secret is
                          returned once by the API and stored only as a hash. Copy the secret from
                          the result immediately and store it in your server-side secret manager,
                          never in browser code. Choose only the scopes your integration needs in
                          the API-key request; each endpoint enforces its exact read scope, active
                          module entitlement and key-owner permission.
                        </p>
                      </div>
                    )}
                    {module === "customer-admin" && (
                      <div className="rounded-xl border bg-card p-5">
                        <div className="flex items-center gap-2">
                          <Users className="size-5 text-primary" />
                          <h3 className="font-semibold">Access administration</h3>
                        </div>
                        <p className="mt-2 text-sm text-muted-foreground">
                          Only organization administrators can change member roles, branch scopes
                          and invitations. The backend prevents removing the last active
                          organization administrator.
                        </p>
                      </div>
                    )}
                    {resultText && (
                      <div className="rounded-xl border bg-card p-5">
                        <div className="flex items-center gap-2">
                          <FileText className="size-4 text-primary" />
                          <h3 className="font-semibold">API response</h3>
                        </div>
                        {module === "hr" &&
                          current?.id === "payroll-runs" &&
                          selectedAction === "Load payslips" && (
                            <div className="mt-3 flex flex-wrap gap-2">
                              <Button variant="outline" size="sm" onClick={downloadPayslipsPdf}>
                                Download PDF
                              </Button>
                              <Button variant="outline" size="sm" onClick={printPayslipsPdf}>
                                Print PDF
                              </Button>
                              <Button variant="ghost" size="sm" onClick={printPayslips}>
                                Print API preview
                              </Button>
                            </div>
                          )}
                        <pre className="mt-3 max-h-80 overflow-auto rounded-lg bg-muted p-3 text-xs">
                          {resultText}
                        </pre>
                        <Button
                          variant="outline"
                          size="sm"
                          className="mt-3"
                          onClick={() => {
                            navigator.clipboard.writeText(resultText);
                            toast.success("Response copied");
                          }}
                        >
                          Copy response
                        </Button>
                      </div>
                    )}
                    <p className="flex items-center gap-2 text-xs text-muted-foreground">
                      <ShieldCheck className="size-4" /> Tenant access, permissions, approvals and
                      audit logging are enforced by the OneCore backend.
                    </p>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </Section>
    </SiteLayout>
  );
}

function BankStatementCsvImport({ onComplete }: { onComplete: () => Promise<void> }) {
  const [bankAccountId, setBankAccountId] = useState("");
  const [branchId, setBranchId] = useState("");
  const [reference, setReference] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [opening, setOpening] = useState("0.00");
  const [closing, setClosing] = useState("0.00");
  const [csvText, setCsvText] = useState(
    "transaction_date,description,reference,amount\\n2026-11-01,Opening adjustment,REF-001,100.00",
  );
  const [busy, setBusy] = useState(false);
  const organizationId = getActiveOrganizationId();
  const branches = useQuery({
    queryKey: ["finance-bank-statement-branches", organizationId],
    queryFn: () => apiRequest<Array<{ id: string; code: string; name: string }>>("/branches"),
    enabled: !!organizationId,
    retry: false,
  });
  const accounts = useQuery({
    queryKey: ["finance-bank-statement-accounts", organizationId],
    queryFn: () =>
      apiRequest<Array<{ id: number; code: string; name: string; account_type: string }>>(
        "/accounting/accounts",
      ),
    enabled: !!organizationId,
    retry: false,
  });
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      const result = await apiRequest<{
        id: number;
        statement_reference: string;
        line_count: number;
        status: string;
      }>("/accounting/bank-statements/import-csv", {
        method: "POST",
        body: {
          bank_account_id: Number(bankAccountId),
          branch_id: branchId.trim() || null,
          statement_reference: reference,
          start_date: startDate,
          end_date: endDate,
          opening_balance: opening,
          closing_balance: closing,
          csv_text: csvText,
        },
      });
      toast.success(`Imported ${result.line_count} bank statement lines`);
      setReference("");
      await onComplete();
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="rounded-xl border bg-card p-4">
      <h3 className="font-semibold">Import a bank statement CSV</h3>
      <p className="mt-1 text-xs text-muted-foreground">
        Use ISO dates (YYYY-MM-DD) and signed amounts: deposits are positive, withdrawals are
        negative. Required headers: transaction_date, description, amount. Optional header:
        reference.
      </p>
      <form onSubmit={submit} className="mt-4 grid gap-3 sm:grid-cols-2">
        <label className="text-sm">
          Bank ledger account
          <select
            required
            value={bankAccountId}
            onChange={(e) => setBankAccountId(e.target.value)}
            disabled={accounts.isPending || accounts.isError}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          >
            <option value="">
              {accounts.isPending ? "Loading asset accounts…" : "Select a bank/cash asset account"}
            </option>
            {accounts.data
              ?.filter((account) => account.account_type === "asset")
              .map((account) => (
                <option key={account.id} value={account.id}>
                  {account.code} · {account.name}
                </option>
              ))}
          </select>
          {accounts.isError && (
            <span className="text-xs text-destructive">{describeApiError(accounts.error)}</span>
          )}
        </label>
        <label className="text-sm">
          Branch (required for branch-scoped users)
          <select
            value={branchId}
            onChange={(e) => setBranchId(e.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          >
            <option value="">All branches / not branch-specific</option>
            {(branches.data ?? []).map((branch) => (
              <option key={branch.id} value={branch.id}>
                {branch.code} · {branch.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          Statement reference
          <input
            required
            minLength={2}
            maxLength={80}
            value={reference}
            onChange={(e) => setReference(e.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        <label className="text-sm">
          Start date
          <input
            required
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        <label className="text-sm">
          End date
          <input
            required
            type="date"
            min={startDate}
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        <label className="text-sm">
          Opening balance
          <input
            required
            type="number"
            step="0.01"
            value={opening}
            onChange={(e) => setOpening(e.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        <label className="text-sm">
          Closing balance
          <input
            required
            type="number"
            step="0.01"
            value={closing}
            onChange={(e) => setClosing(e.target.value)}
            className="mt-1 h-10 w-full rounded-md border bg-background px-3"
          />
        </label>
        <label className="text-sm sm:col-span-2">
          Choose CSV file
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              if (file) {
                try {
                  setCsvText(await file.text());
                } catch {
                  toast.error("Could not read the selected CSV file.");
                }
              }
            }}
            className="mt-1 block w-full text-xs"
          />
        </label>
        <label className="text-sm sm:col-span-2">
          CSV contents
          <textarea
            required
            rows={7}
            value={csvText}
            onChange={(e) => setCsvText(e.target.value)}
            className="mt-1 w-full rounded-md border bg-background p-3 font-mono text-xs"
          />
        </label>
        <Button
          type="submit"
          disabled={
            busy || !bankAccountId || !reference.trim() || !startDate || !endDate || !csvText.trim()
          }
          className="sm:col-span-2"
        >
          {busy ? "Validating and importing…" : "Import CSV statement"}
        </Button>
      </form>
    </section>
  );
}
