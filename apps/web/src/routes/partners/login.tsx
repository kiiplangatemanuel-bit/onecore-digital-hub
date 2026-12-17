import { createFileRoute } from "@tanstack/react-router";
import { LoginForm } from "../login";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/partners/login")({
  head: () =>
    pageHead({
      title: "Partner sign in",
      description: "Sign in to your OneCore partner account.",
      path: "/partners/login",
      noindex: true,
    }),
  component: () => <LoginForm partnerMode />,
});
