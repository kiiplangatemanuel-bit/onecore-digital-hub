import { createFileRoute } from "@tanstack/react-router";
import { LoginForm } from "./login";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/admin/login")({
  head: () =>
    pageHead({
      title: "Administrator sign in",
      description: "Secure OneCore platform administrator sign in.",
      path: "/admin/login",
      noindex: true,
    }),
  component: AdministratorLogin,
});

function AdministratorLogin() {
  // Reuses the canonical password + MFA challenge flow. Platform APIs still
  // enforce the administrator role and verified MFA on the server.
  return <LoginForm adminMode />;
}
