import { createFileRoute } from "@tanstack/react-router";
import { StaffMessagesWorkspace } from "@/components/staff/StaffMessagesWorkspace";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/staffs/messages")({
  head: () => pageHead({
    title: "OneCore Staff Messages",
    description: "Private staff conversations and team messaging.",
    path: "/staffs/messages",
    noindex: true,
  }),
  component: StaffMessagesWorkspace,
});
