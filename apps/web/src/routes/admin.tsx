import { createFileRoute, Outlet } from "@tanstack/react-router";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/admin")({
  head: () => pageHead({ title: "Administration", description: "Restricted OneCore platform administration.", path: "/admin", noindex: true }),
  component: () => <Outlet />,
});
