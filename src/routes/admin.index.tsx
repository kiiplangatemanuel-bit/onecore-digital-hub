import { createFileRoute } from "@tanstack/react-router";
import { Superadmin } from "./superadmin";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/admin/")({
  head: () => pageHead({ title: "Administration", description: "Restricted OneCore platform administration.", path: "/admin", noindex: true }),
  component: AdminWorkspace,
});

function AdminWorkspace() {
  return <Superadmin />;
}
