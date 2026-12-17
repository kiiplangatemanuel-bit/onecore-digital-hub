import { createRootRoute, createRoute, createRouter, Outlet } from "@tanstack/react-router";
import {
  DevelopersPage,
  DocsPage,
  HomePage,
  LegalPage,
  PricingPage,
  ProductDetailPage,
  ProductsPage,
  SearchPage,
  SimpleCmsSectionPage,
  SolutionsPage,
  StatusPage,
  SupportPage,
  TrustPage,
} from "@/pages/PublicPages";
import {
  AdminLoginPage,
  DeveloperLoginPage,
  ForgotPasswordPage,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
} from "@/pages/AuthPages";
import {
  AccountSecurityPage,
  AdminWorkspacePage,
  CareersPortalPage,
  SuperadminWhiteLabelPage,
  WorkspaceDashboardPage,
  WorkspaceModulePage,
  WorkspaceSupportPage,
} from "@/pages/WorkspacePages";

const rootRoute = createRootRoute({
  component: () => <Outlet />,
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

const statusRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/status",
  component: StatusPage,
});

const developersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/developers",
  component: DevelopersPage,
});

const developerLoginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/developers/login",
  component: DeveloperLoginPage,
});

const docsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/docs",
  component: DocsPage,
});

const partnersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/partners",
  component: () => (
    <SimpleCmsSectionPage
      eyebrow="Partners"
      title="OneCore Partner Programme"
      intro="Certified implementation, accounting, POS hardware and technology integration partners."
      section="partners"
      path="/partners"
    />
  ),
});

const trustRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/trust",
  component: TrustPage,
});

const communityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/community",
  component: () => (
    <SimpleCmsSectionPage
      eyebrow="Community"
      title="OneCore User Community"
      intro="Product announcements, customer stories and ecosystem discussions."
      section="community"
      path="/community"
    />
  ),
});

const eventsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/events",
  component: () => (
    <SimpleCmsSectionPage
      eyebrow="Events"
      title="Events & Workshops"
      intro="Briefings, customer forums and platform engineering sessions."
      section="events"
      path="/events"
    />
  ),
});

const careersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers",
  component: () => (
    <SimpleCmsSectionPage
      eyebrow="Careers"
      title="Build the future of organizational software"
      intro="Join OneCore engineering, product, security and customer operations teams."
      section="careers"
      path="/careers"
    />
  ),
});

const careersPortalRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers/portal",
  component: CareersPortalPage,
});

const aboutRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/about",
  component: () => (
    <SimpleCmsSectionPage
      eyebrow="Company"
      title="About OneCore Technologies Ltd"
      intro="Powering Africa's organizations through unified, verifiable and resilient operational software."
      section="pages"
      path="/about"
    />
  ),
});

const termsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/terms",
  component: () => <LegalPage slug="terms" />,
});

const privacyRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/privacy",
  component: () => <LegalPage slug="privacy" />,
});

const cookiesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/cookies",
  component: () => <LegalPage slug="cookies" />,
});

const refundPolicyRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/refund-policy",
  component: () => <LegalPage slug="refund-policy" />,
});

const dpaRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/data-processing-agreement",
  component: () => <LegalPage slug="data-processing-agreement" />,
});

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  component: LoginPage,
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

const accountSecurityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/account/security",
  component: AccountSecurityPage,
});

const appRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app",
  component: WorkspaceDashboardPage,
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
  component: SuperadminWhiteLabelPage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  productsRoute,
  productSlugRoute,
  solutionsRoute,
  pricingRoute,
  searchRoute,
  supportRoute,
  statusRoute,
  developersRoute,
  developerLoginRoute,
  docsRoute,
  partnersRoute,
  trustRoute,
  communityRoute,
  eventsRoute,
  careersRoute,
  careersPortalRoute,
  aboutRoute,
  termsRoute,
  privacyRoute,
  cookiesRoute,
  refundPolicyRoute,
  dpaRoute,
  loginRoute,
  registerRoute,
  forgotPasswordRoute,
  resetPasswordRoute,
  accountSecurityRoute,
  appRoute,
  appSupportRoute,
  appModuleRoute,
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
