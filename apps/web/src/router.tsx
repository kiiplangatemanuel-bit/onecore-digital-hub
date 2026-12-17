import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Outlet, createRootRoute, createRoute, createRouter } from "@tanstack/react-router";
import { Toaster } from "sonner";
import { ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage } from "@/pages/AuthPages";
import { HomePage } from "@/pages/HomePage";
import {
  DocsPage,
  InfoSectionPage,
  LegalDocumentRoutePage,
  NotFoundPage,
  PricingPage,
  ProductDetailPage,
  ProductsPage,
  SearchPage,
  SolutionsPage,
  SupportPage,
} from "@/pages/PublicPages";
import {
  AccountSecurityPage,
  AdminPage,
  WhiteLabelAdminPage,
  WorkspaceDashboardPage,
  WorkspaceModulePage,
} from "@/pages/WorkspacePages";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

const rootRoute = createRootRoute({
  component: () => (
    <QueryClientProvider client={queryClient}>
      <Outlet />
      <Toaster richColors position="top-right" />
    </QueryClientProvider>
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
      intro="Unified business, financial and institutional operations engineered for reliability."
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
      eyebrow="Security & Compliance"
      title="Trust & Security Centre"
      intro="Row-level tenant isolation, mandatory MFA for privileged access and immutable audit logging."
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
      title="OneCore Partner Programme"
      intro="Collaborate with OneCore as an implementation, technology or referral partner."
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
      intro="Connect with finance leaders, operators, developers and system administrators."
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
      title="Webinars, Briefings & Releases"
      intro="Upcoming product walkthroughs, regulatory compliance sessions and live workshops."
      sectionKey="events"
      path="/events"
    />
  ),
});

const careersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/careers",
  component: () => (
    <InfoSectionPage
      eyebrow="Careers"
      title="Build the Future of Connected Operations"
      intro="Join engineering, product, security and customer delivery teams at OneCore."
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
      eyebrow="Applicant Portal"
      title="My Applications"
      intro="Track your active applications and interview milestones."
      sectionKey="careers"
      path="/careers/portal"
    />
  ),
});

const legalSlugRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/legal/$slug",
  component: () => <LegalDocumentRoutePage />,
});

const privacyRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/privacy",
  component: () => <LegalDocumentRoutePage slug="privacy" />,
});

const termsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/terms",
  component: () => <LegalDocumentRoutePage slug="terms" />,
});

const cookiesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/cookies",
  component: () => <LegalDocumentRoutePage slug="cookies" />,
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
  component: WorkspaceDashboardPage,
});

const appSupportRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/app/support",
  component: WorkspaceModulePage,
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
  component: () => <LoginPage isAdmin />,
});

const adminRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/admin",
  component: AdminPage,
});

const superadminRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/superadmin",
  component: AdminPage,
});

const superadminWhiteLabelRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/superadmin-white-label",
  component: WhiteLabelAdminPage,
});

export const routeTree = rootRoute.addChildren([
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
  careersRoute,
  careersPortalRoute,
  legalSlugRoute,
  privacyRoute,
  termsRoute,
  cookiesRoute,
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

export const router = createRouter({
  routeTree,
  defaultPreload: "intent",
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
