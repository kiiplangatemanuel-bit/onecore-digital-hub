import { Outlet, createRootRoute, createRoute, createRouter } from "@tanstack/react-router";
import { PublicAiLauncher } from "@/components/site/PublicAiLauncher";
import { HomePage } from "@/pages/HomePage";
import {
  DocsPage,
  LegalRoutePage,
  NotFoundPage,
  PricingPage,
  ProductDetailPage,
  ProductsPage,
  SearchPage,
  SimpleInfoPage,
  SolutionsPage,
  SupportPage,
} from "@/pages/PublicPages";
import {
  AccountSecurityPage,
  ForgotPasswordPage,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
} from "@/pages/AuthPages";
import { AdminWorkspacePage, AppDashboardPage, AppModulePage } from "@/pages/WorkspacePages";

const rootRoute = createRootRoute({
  component: () => (
    <>
      <Outlet />
      <PublicAiLauncher />
    </>
  ),
  notFoundComponent: NotFoundPage,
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
  component: () => {
    const { slug } = productSlugRoute.useParams();
    return <ProductDetailPage slug={slug} />;
  },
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

const supportRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/support",
  component: SupportPage,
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

const aboutRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/about",
  component: () => (
    <SimpleInfoPage
      eyebrow="OneCore · Company"
      title="Built for every organization"
      intro="OneCore Digital Hub connects finance, operations, industry workflows and governance on one accountable platform."
      path="/about"
      sections={["pages"]}
    />
  ),
});

const careersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers",
  component: () => (
    <SimpleInfoPage
      eyebrow="OneCore · Careers"
      title="Join the OneCore team"
      intro="Engineering, product, security and customer operations roles building reliable multi-tenant business infrastructure."
      path="/careers"
      sections={["careers"]}
    />
  ),
});

const careersPortalRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers/portal",
  component: () => (
    <SimpleInfoPage
      eyebrow="OneCore · Candidate Portal"
      title="My applications"
      intro="Review your submitted candidate applications and interview schedules."
      path="/careers/portal"
      sections={["careers"]}
    />
  ),
});

const partnersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/partners",
  component: () => (
    <SimpleInfoPage
      eyebrow="OneCore · Partners"
      title="Implementation & technology partners"
      intro="Work with OneCore to deploy industry solutions, hardware bridges and regional payment integrations."
      path="/partners"
      sections={["partners"]}
    />
  ),
});

const trustRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/trust",
  component: () => (
    <SimpleInfoPage
      eyebrow="OneCore · Trust & Security"
      title="Security, privacy and tenant isolation"
      intro="PostgreSQL row-level security, mandatory MFA for privileged roles, encrypted secrets and immutable audit trails."
      path="/trust"
      sections={["trust"]}
    />
  ),
});

const communityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/community",
  component: () => (
    <SimpleInfoPage
      eyebrow="OneCore · Community"
      title="Announcements & user community"
      intro="Product release notes, practitioner guides and customer highlights."
      path="/community"
      sections={["community", "news"]}
    />
  ),
});

const eventsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/events",
  component: () => (
    <SimpleInfoPage
      eyebrow="OneCore · Events"
      title="Workshops & product briefings"
      intro="Live implementation sessions, regulatory updates and customer training."
      path="/events"
      sections={["events"]}
    />
  ),
});

const legalSlugRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/legal/$slug",
  component: () => {
    const { slug } = legalSlugRoute.useParams();
    return <LegalRoutePage slug={slug} />;
  },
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

const accountSecurityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/account/security",
  component: AccountSecurityPage,
});

const appRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app",
  component: AppDashboardPage,
});

const appSupportRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app/support",
  component: () => <AppModulePage moduleKey="support" />,
});

const appModuleRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app/$module",
  component: () => {
    const { module } = appModuleRoute.useParams();
    return <AppModulePage moduleKey={module} />;
  },
});

const adminLoginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/admin/login",
  component: () => <LoginPage audience="admin" />,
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
  component: AdminWorkspacePage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  productsRoute,
  productSlugRoute,
  solutionsRoute,
  pricingRoute,
  supportRoute,
  docsRoute,
  searchRoute,
  aboutRoute,
  careersRoute,
  careersPortalRoute,
  partnersRoute,
  trustRoute,
  communityRoute,
  eventsRoute,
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
  defaultPreload: "intent",
  defaultNotFoundComponent: NotFoundPage,
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
