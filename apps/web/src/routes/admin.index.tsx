import { createFileRoute } from "@tanstack/react-router";
import { SuperadminWorkspace } from "@/components/superadmin/SuperadminWorkspace";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/admin/")({
  head: () =>
    pageHead({
      title: "Platform administration",
      description: "Restricted OneCore platform administration.",
      path: "/admin",
      noindex: true,
    }),
  component: SuperadminWorkspace,
});
