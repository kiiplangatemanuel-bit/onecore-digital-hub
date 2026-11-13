import { QueryClient } from "@tanstack/react-query";
import { createRouter, rootRouteId } from "@tanstack/react-router";
import { describe, expect, it } from "vitest";
import { routeTree } from "@/routeTree.gen";
import { primaryNav, companyNav, searchIndex } from "@/lib/site";

const router = createRouter({ routeTree, context: { queryClient: new QueryClient() } });
const resolves = (path: string) => router.matchRoutes(path).at(-1)?.routeId !== rootRouteId;

describe("private workspace routes", () => {
  it("registers the customer workspace and its module routes", () => {
    for (const path of ["/app", "/app/crm", "/app/billing", "/app/finance", "/app/hr", "/app/inventory", "/app/procurement", "/app/pos", "/app/reports", "/app/support", "/app/ai", "/app/crm-leads", "/app/crm-activities", "/app/crm-campaigns", "/app/finance-fx", "/app/hr-leave", "/app/payroll-runs", "/app/inventory-warehouses", "/app/inventory-transfers", "/app/procurement-suppliers", "/app/procurement-receipts", "/app/procurement-settlements", "/app/school", "/app/healthcare", "/app/pharmacy", "/app/laboratory", "/app/sacco", "/app/billing-refunds", "/app/billing-credit-notes", "/app/finance-journals", "/app/finance-trial-balance", "/app/finance-bank-statements", "/app/hr-attendance", "/app/payroll-payment-batches", "/app/payroll-statutory", "/app/inventory-stock", "/app/inventory-reservations", "/app/inventory-stocktakes", "/app/inventory-valuation", "/app/procurement-requisitions", "/app/procurement-reconciliation", "/app/pos-report", "/app/school-classes", "/app/school-learners", "/app/school-assessments", "/app/pharmacy-batches", "/app/pharmacy-prescriptions", "/app/lab-orders", "/app/lab-critical-alerts", "/app/sacco-loan-products", "/app/sacco-loan-applications", "/app/developer-api-keys", "/app/subscription-plans", "/app/subscriptions", "/app/customer-invitations", "/app/hr-operations", "/app/finance-operations", "/app/payroll-operations", "/app/customer-members", "/app/files", "/app/pos-sales", "/app/procurement-supplier-statements"]) {
      expect(resolves(path), path).toBe(true);
    }
  });

  it("registers Superadmin without exposing it in public navigation or search", () => {
    expect(resolves("/superadmin")).toBe(true);
    const publicLinks = [...primaryNav, ...companyNav, ...searchIndex];
    expect(publicLinks.some((item) => item.to.toLowerCase().includes("superadmin"))).toBe(false);
  });
});
