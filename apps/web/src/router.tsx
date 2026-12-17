import { createRootRoute, createRoute, createRouter, Link, Outlet } from "@tanstack/react-router";
import { SiteLayout } from "@/components/site/SiteLayout";
import { EmptyNotice, Section } from "@/components/site/blocks";
import { Button } from "@/components/ui/button";
import {
  CompanyInfoPage,
  DevelopersPage,
  DocsPage,
  HomePage,
  LegalDocumentRoutePage,
  PricingPage,
  ProductDetailPage,
  ProductsPage,
  SearchPage,
  SolutionsPage,
  StatusPage,
  SupportPage,
} from "@/pages/PublicPages";
import {
  AdminLoginPage,
  CustomerLoginPage,
  DeveloperLoginPage,
  ForgotPasswordPage,
  RegisterPage,
  ResetPasswordPage,
} from "@/pages/AuthPages";
import {
  AccountSecurityPage,
  AdminWorkspacePage,
  CareersPortalPage,
  WhiteLabelAdminPage,
  WorkspaceHomePage,
  WorkspaceModulePage,
  WorkspaceSupportPage,
} from "@/pages/WorkspacePages";

const rootRoute = createRootRoute({
  component: () => <Outlet />,
  notFoundComponent: () => (
    <SiteLayout>
      <Section>
        <EmptyNotice
          title="Page not found"
          body="The requested OneCore route could not be found."
          action={
            <Button asChild>
              <Link to="/">Return to OneCore home</Link>
            </Button>
          }
        />
      </Section>
    </SiteLayout>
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

const developersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/developers",
  component: DevelopersPage,
});

const developersLoginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/developers/login",
  component: DeveloperLoginPage,
});

const docsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/docs",
  component: DocsPage,
});

const supportRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/support",
  component: SupportPage,
});

const statusRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/status",
  component: StatusPage,
});

const aboutRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/about",
  component: () => (
    <CompanyInfoPage
      eyebrow="About OneCore"
      title="One cohesive platform for modern organizations"
      intro="Built on one unified domain, shared identity, role-driven workspace and production API."
      sectionKey="pages"
      path="/about"
    />
  ),
});

const partnersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/partners",
  component: () => (
    <CompanyInfoPage
      eyebrow="Partners"
      title="Implementation, Channel & Technology Partners"
      intro="Collaborate with OneCore to deliver integrated enterprise operations."
      sectionKey="partners"
      path="/partners"
    />
  ),
});

const trustRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/trust",
  component: () => (
    <CompanyInfoPage
      eyebrow="Trust & Security"
      title="Enterprise security, privacy and compliance by design"
      intro="Enforced MFA, tenant row-level security, encrypted credentials and immutable audit trails."
      sectionKey="trust"
      path="/trust"
    />
  ),
});

const communityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/community",
  component: () => (
    <CompanyInfoPage
      eyebrow="Community"
      title="OneCore Practitioner Community"
      intro="Connect with finance leaders, operators and developers running on OneCore."
      sectionKey="community"
      path="/community"
    />
  ),
});

const eventsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/events",
  component: () => (
    <CompanyInfoPage
      eyebrow="Events"
      title="Events, Workshops & Briefings"
      intro="Join upcoming OneCore platform briefings and technical workshops."
      sectionKey="events"
      path="/events"
    />
  ),
});

const careersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers",
  component: () => (
    <CompanyInfoPage
      eyebrow="Careers"
      title="Build the operating system for organizations"
      intro="Explore engineering, product, security and customer operations openings at OneCore."
      sectionKey="careers"
      path="/careers"
    />
  ),
});

const careersPortalRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers/portal",
  component: CareersPortalPage,
});

const searchRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/search",
  component: SearchPage,
});

const legalSlugRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/legal/$slug",
  component: LegalDocumentRoutePage,
});

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  component: CustomerLoginPage,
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
  component: WorkspaceModulePage,
});

const accountSecurityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/account/security",
  component: AccountSecurityPage,
});

const adminLoginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/admin/login",
  component: AdminLoginPage,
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
  developersRoute,
  developersLoginRoute,
  docsRoute,
  supportRoute,
  statusRoute,
  aboutRoute,
  partnersRoute,
  trustRoute,
  communityRoute,
  eventsRoute,
  careersRoute,
  careersPortalRoute,
  searchRoute,
  legalSlugRoute,
  loginRoute,
  registerRoute,
  forgotPasswordRoute,
  resetPasswordRoute,
  appRoute,
  appSupportRoute,
  appModuleRoute,
  accountSecurityRoute,
  adminLoginRoute,
  adminRoute,
  superadminRoute,
  superadminWhiteLabelRoute,
]);

export const router = createRouter({ routeTree });

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
