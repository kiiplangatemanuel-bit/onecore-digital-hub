import { createFileRoute, redirect } from "@tanstack/react-router";

/** OneCore Digital Hub is the company operations and marketing platform.
 * Customer-facing product workspaces run in their own deployed applications.
 * Retire legacy organization workspace URLs without deleting shared service APIs.
 */
export const Route = createFileRoute("/app")({
  beforeLoad: () => {
    throw redirect({ to: "/", replace: true });
  },
  head: () => ({ meta: [{ name: "robots", content: "noindex, nofollow" }] }),
});
