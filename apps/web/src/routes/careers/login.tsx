import { createFileRoute } from "@tanstack/react-router";
import { LoginForm } from "../login";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/careers/login")({
  head: () =>
    pageHead({
      title: "Job applicant sign in",
      description: "Sign in to manage your OneCore job applications.",
      path: "/careers/login",
      noindex: true,
    }),
  component: () => <LoginForm applicantMode />,
});
