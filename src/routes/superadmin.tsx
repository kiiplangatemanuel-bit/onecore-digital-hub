import { createFileRoute } from "@tanstack/react-router";
import { useEffect } from "react";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/superadmin")({
  head: () =>
    pageHead({
      title: "OneCore administration",
      description: "Redirecting to the canonical platform administration workspace.",
      path: "/superadmin",
      noindex: true,
    }),
  component: LegacySuperadminRedirect,
});
function LegacySuperadminRedirect() {
  useEffect(() => {
    window.location.replace("/admin");
  }, []);
  return (
    <main className="mx-auto max-w-xl p-8 text-sm text-muted-foreground">
      Opening the OneCore Superadmin Control Centre…
    </main>
  );
}
