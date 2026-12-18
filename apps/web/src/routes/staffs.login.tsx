import { createFileRoute } from "@tanstack/react-router";
import { LoginForm } from "./login";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/staffs/login")({
  head: () => pageHead({
    title: "OneCore Staff sign in",
    description: "Secure sign in for authorized OneCore staff.",
    path: "/staffs/login",
    noindex: true,
  }),
  component: StaffLogin,
});

function StaffLogin() {
  // Staff use the existing platform-admin authentication audience and MFA flow.
  // The authenticated platform role is checked before granting access.
  return <LoginForm staffMode />;
}
