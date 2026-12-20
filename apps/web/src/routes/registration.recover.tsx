import { createFileRoute, redirect } from "@tanstack/react-router";
import { pageHead } from "@/lib/site";

/** Customer organisation registration has been retired from OneCore Digital Hub. */
export const Route = createFileRoute("/registration/recover")({
  beforeLoad: () => {
    throw redirect({ to: "/support", replace: true });
  },
  head: () => pageHead({
    title: "Contact OneCore",
    description: "Contact OneCore for client project support and quotations.",
    path: "/registration/recover",
    noindex: true,
  }),
});
