import { Outlet, createRootRoute, createRoute, createRouter } from "@tanstack/react-router";
import { SuperadminWorkspace } from "@/components/superadmin/SuperadminWorkspace";
import {
  DevelopersPage,
  DocsPage,
  HomePage,
  LegalRoutePage,
  PricingPage,
  ProductDetailPage,
  ProductsPage,
  SearchPage,
  SimpleInfoPage,
  SolutionsPage,
  StatusPage,
  SupportPage,
} from "@/pages/PublicPages";
import {
  AccountSecurityPage,
  LoginPage,
  PasswordRecoveryPage,
  RegisterPage,
  WorkspacePage,
} from "@/pages/AuthAndWorkspacePages";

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

const developersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/developers",
  component: DevelopersPage,
});

const developersLoginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/developers/login",
  component: () => <LoginPage />,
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
    <SimpleInfoPage
      eyebrow="Company"
      title="About OneCore Technologies Ltd"
      intro="Powering organizations through connected, auditable and modular enterprise software."
      sections={["pages"]}
    />
  ),
});

const partnersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/partners",
  component: () => (
    <SimpleInfoPage
      eyebrow="Partner Ecosystem"
      title="OneCore Partners"
      intro="Reseller, implementation and technology integration partners across the OneCore ecosystem."
      sections={["partners"]}
    />
  ),
});

const trustRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/trust",
  component: () => (
    <SimpleInfoPage
      eyebrow="Trust & Security"
      title="Security, Privacy & Compliance"
      intro="Row-level tenant isolation, mandatory MFA for privileged access, encryption and auditability."
      sections={["trust"]}
    />
  ),
});

const communityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/community",
  component: () => (
    <SimpleInfoPage
      eyebrow="Community"
      title="OneCore User Community"
      intro="Product announcements, discussions, customer events and ecosystem highlights."
      sections={["community", "events", "news"]}
    />
  ),
});

const eventsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/events",
  component: () => (
    <SimpleInfoPage
      eyebrow="Events"
      title="Events & Webinars"
      intro="Upcoming product walkthroughs, training sessions and community gatherings."
      sections={["events"]}
    />
  ),
});

const careersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers",
  component: () => (
    <SimpleInfoPage
      eyebrow="Careers"
      title="Careers at OneCore"
      intro="Join our engineering, product, security and customer operations teams."
      sections={["careers"]}
    />
  ),
});

const careersPortalRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers/portal",
  component: () => <WorkspacePage section="careers" />,
});

const searchRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/search",
  component: SearchPage,
});

const termsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/terms",
  component: () => <LegalRoutePage fixedSlug="terms" />,
});

const privacyRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/privacy",
  component: () => <LegalRoutePage fixedSlug="privacy" />,
});

const cookiesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/cookies",
  component: () => <LegalRoutePage fixedSlug="cookies" />,
});

const legalSlugRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/legal/$slug",
  component: () => <LegalRoutePage />,
});

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  component: () => <LoginPage />,
});

const registerRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/register",
  component: RegisterPage,
});

const forgotPasswordRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/forgot-password",
  component: () => <PasswordRecoveryPage mode="forgot" />,
});

const resetPasswordRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/reset-password",
  component: () => <PasswordRecoveryPage mode="reset" />,
});

const accountSecurityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/account/security",
  component: AccountSecurityPage,
});

const appRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app",
  component: () => <WorkspacePage section="overview" />,
});

const appSupportRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app/support",
  component: () => <WorkspacePage section="support" />,
});

const appModuleRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app/$module",
  component: () => <WorkspacePage section="module" />,
});

const adminLoginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/admin/login",
  component: () => <LoginPage isAdmin />,
});

const adminRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/admin",
  component: SuperadminWorkspace,
});

const superadminRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/superadmin",
  component: SuperadminWorkspace,
});

const superadminWhiteLabelRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/superadmin-white-label",
  component: SuperadminWorkspace,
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
  termsRoute,
  privacyRoute,
  cookiesRoute,
  legalSlugRoute,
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

export const router = createRouter({
  routeTree,
  defaultNotFoundComponent: () => (
    <SimpleInfoPage
      eyebrow="404"
      title="Page not found"
      intro="The requested OneCore route does not exist."
      sections={[]}
    />
  ),
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
