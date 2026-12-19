import { createFileRoute, redirect } from "@tanstack/react-router";
import { pageHead } from "@/lib/site";

/** Client accounts are not registered in OneCore Digital Hub. */
export const Route = createFileRoute("/register")({
  beforeLoad: () => {
    throw redirect({ to: "/support", replace: true });
  },
  head: () => pageHead({
    title: "Contact OneCore",
    description: "Contact OneCore to discuss a project or request a quotation.",
    path: "/register",
    noindex: true,
  }),
});