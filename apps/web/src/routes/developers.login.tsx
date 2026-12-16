import { createFileRoute } from "@tanstack/react-router";
import { LoginForm } from "./login";
import { pageHead } from "@/lib/site";
export const Route = createFileRoute("/developers/login")({
  head: () =>
    pageHead({
      title: "Developer sign in",
      description: "Sign in to the OneCore developer console.",
      path: "/developers/login",
      noindex: true,
    }),
  component: () => <LoginForm developerMode />,
});
