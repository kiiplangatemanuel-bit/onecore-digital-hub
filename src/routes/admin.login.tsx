import { createFileRoute } from "@tanstack/react-router";
import { LoginForm } from "./login";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/admin/login")({
  head: () => pageHead({ title: "Administrator sign in", description: "Secure OneCore platform administrator sign in.", path: "/admin/login", noindex: true }),
  component: () => <LoginForm adminMode />,
});
