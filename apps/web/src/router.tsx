import { Outlet, createRootRoute, createRoute, createRouter } from "@tanstack/react-router";
import { QueryClient } from "@tanstack/react-query";
import { Toaster } from "sonner";
import {
  DocsPage,
  HomePage,
  InfoSectionPage,
  LegalRoutePage,
  PricingPage,
  ProductDetailPage,
  ProductsPage,
  SearchPage,
  SolutionsPage,
  SupportPage,
} from "@/pages/PublicPages";
import { ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage } from "@/pages/AuthPages";
import {
  AccountSecurityPage,
  AdminWorkspacePage,
  WhiteLabelAdminPage,
  WorkspaceHomePage,
  WorkspaceModulePage,
  WorkspaceSupportPage,
} from "@/pages/WorkspacePages";

const rootRoute = createRootRoute({
  component: () => (
    <>
      <Outlet />
      <Toaster richColors position="top-right" />
    </>
  ),
});

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  component: HomePage,
});

const productsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/products",
  component: ProductsPage,
});

const productSlugRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/products/$slug",
  component: ProductDetailPage,
});

const solutionsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/solutions",
  component: SolutionsPage,
});

const pricingRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/pricing",
  component: PricingPage,
});

const docsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/docs",
  component: DocsPage,
});

const searchRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/search",
  component: SearchPage,
});

const supportRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/support",
  component: SupportPage,
});

const aboutRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/about",
  component: () => (
    <InfoSectionPage
      eyebrow="Company"
      title="About OneCore"
      intro="Unified business, industry, finance and governance software operated on one canonical platform."
      sectionKey="pages"
      path="/about"
    />
  ),
});

const trustRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/trust",
  component: () => (
    <InfoSectionPage
      eyebrow="Security & Trust"
      title="Trust & Security Centre"
      intro="How OneCore isolates tenant data, enforces MFA and maintains immutable audit trails."
      sectionKey="trust"
      path="/trust"
    />
  ),
});

const partnersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/partners",
  component: () => (
    <InfoSectionPage
      eyebrow="Partner Ecosystem"
      title="Partners & Integrators"
      intro="Implementation partners, hardware bridges and developer ecosystem programmes."
      sectionKey="partners"
      path="/partners"
    />
  ),
});

const communityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/community",
  component: () => (
    <InfoSectionPage
      eyebrow="Community"
      title="OneCore User Community"
      intro="Operational playbooks, announcements and shared best practices across organizations."
      sectionKey="community"
      path="/community"
    />
  ),
});

const eventsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/events",
  component: () => (
    <InfoSectionPage
      eyebrow="Events"
      title="Events & Briefings"
      intro="Product walkthroughs, statutory update clinics and customer roundtables."
      sectionKey="events"
      path="/events"
    />
  ),
});

const newsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/news",
  component: () => (
    <InfoSectionPage
      eyebrow="News"
      title="News & Updates"
      intro="Product announcements, operational guidance and OneCore platform updates."
      sectionKey="news"
      path="/news"
    />
  ),
});

const faqsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/faqs",
  component: () => (
    <InfoSectionPage
      eyebrow="Help centre"
      title="Frequently Asked Questions"
      intro="Answers to common questions about OneCore products, implementation and support."
      sectionKey="faqs"
      path="/faqs"
    />
  ),
});

const developersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/developers",
  component: () => (
    <InfoSectionPage
      eyebrow="Developer ecosystem"
      title="Developer Resources"
      intro="Integration guidance, APIs and tools for building with OneCore."
      sectionKey="developers"
      path="/developers"
    />
  ),
});

const statusRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/status",
  component: () => (
    <InfoSectionPage
      eyebrow="Service health"
      title="System Status"
      intro="Current service availability and platform operational notices."
      sectionKey="status"
      path="/status"
    />
  ),
});


const careersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers",
  component: () => (
    <InfoSectionPage
      eyebrow="Careers"
      title="Careers at OneCore"
      intro="Build reliable software infrastructure for organizations across every sector."
      sectionKey="careers"
      path="/careers"
    />
  ),
});

const careersPortalRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers/portal",
  component: () => (
    <InfoSectionPage
      eyebrow="Applicant portal"
      title="My Applications"
      intro="Track active role applications submitted through the OneCore recruitment workflow."
      sectionKey="careers"
      path="/careers/portal"
    />
  ),
});

const privacyRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/privacy",
  component: () => <LegalRoutePage defaultSlug="privacy" />,
});

const termsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/terms",
  component: () => <LegalRoutePage defaultSlug="terms" />,
});

const legalSlugRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/legal/$slug",
  component: () => <LegalRoutePage />,
});

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  component: () => <LoginPage audience="customer" />,
});

const registerRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/register",
  component: RegisterPage,
});

const forgotPasswordRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/forgot-password",
  component: ForgotPasswordPage,
});

const resetPasswordRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/reset-password",
  component: ResetPasswordPage,
});

const adminLoginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/admin/login",
  component: () => <LoginPage audience="admin" />,
});

const appRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app",
  component: WorkspaceHomePage,
});

const appSupportRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app/support",
  component: WorkspaceSupportPage,
});

const appModuleRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app/$module",
  validateSearch: (search: Record<string, unknown>): { section?: string } => ({
    section:
      typeof search.section === "string" && search.section.trim() ? search.section : undefined,
  }),
  component: WorkspaceModulePage,
});

const accountSecurityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/account/security",
  component: AccountSecurityPage,
});

const adminRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/admin",
  component: AdminWorkspacePage,
});

const superadminRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/superadmin",
  component: AdminWorkspacePage,
});

const superadminWhiteLabelRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/superadmin-white-label",
  component: WhiteLabelAdminPage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  productsRoute,
  productSlugRoute,
  solutionsRoute,
  pricingRoute,
  docsRoute,
  searchRoute,
  supportRoute,
  aboutRoute,
  trustRoute,
  partnersRoute,
  communityRoute,
  eventsRoute,
  newsRoute,
  faqsRoute,
  developersRoute,
  statusRoute,
  careersRoute,
  careersPortalRoute,
  privacyRoute,
  termsRoute,
  legalSlugRoute,
  loginRoute,
  registerRoute,
  forgotPasswordRoute,
  resetPasswordRoute,
  adminLoginRoute,
  appRoute,
  appSupportRoute,
  appModuleRoute,
  accountSecurityRoute,
  adminRoute,
  superadminRoute,
  superadminWhiteLabelRoute,
]);

export function getRouter() {
  const queryClient = new QueryClient();
  return createRouter({
    routeTree,
    context: { queryClient },
    scrollRestoration: true,
  });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
