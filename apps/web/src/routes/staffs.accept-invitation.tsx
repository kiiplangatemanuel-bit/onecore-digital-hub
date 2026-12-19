import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { Field } from "@/components/site/Field";
import { apiRequest, describeApiError, isApiConfigured } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/staffs/accept-invitation")({
  head: () => pageHead({
    title: "Accept OneCore staff invitation",
    description: "Verify your staff invitation and create your secure OneCore staff password.",
    path: "/staffs/accept-invitation",
    noindex: true,
  }),
  component: AcceptPlatformStaffInvitation,
});

function AcceptPlatformStaffInvitation() {
  const configured = isApiConfigured();
  const [token, setToken] = useState(() => typeof window === "undefined" ? "" : new URLSearchParams(window.location.search).get("token") ?? "");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [message, setMessage] = useState("");
  const complete = useMutation({
    mutationFn: () => apiRequest<{ status: string; message: string; staff_login_url: string }>("/auth/complete-platform-staff-invitation", {
      method: "POST",
      body: { token: token.trim(), full_name: fullName.trim(), password },
    }),
    onSuccess: result => setMessage(result.message),
  });

  useEffect(() => {
    if (!token || typeof window === "undefined") return;
    const url = new URL(window.location.href);
    url.searchParams.delete("token");
    window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
  }, [token]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (password !== confirmPassword) {
      complete.reset();
      setMessage("The passwords do not match.");
      return;
    }
    if (password.length < 12 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
      setMessage("Use at least 12 characters, including a letter and a number.");
      return;
    }
    setMessage("");
    complete.mutate();
  }

  return (
    <AuthShell
      title="Activate your OneCore staff account"
      subtitle="Verify that this invitation belongs to you, then create your password to activate your assigned staff responsibilities."
      footer={<>Already activated? <Link to="/staffs/login" className="font-medium text-primary hover:underline">Go to Staff Portal sign in</Link>.</>}
    >
      {complete.isSuccess ? (
        <div role="status" className="space-y-4 rounded-xl border bg-card p-5 text-sm">
          <CheckCircle2 className="size-8 text-emerald-600" />
          <p>{complete.data.message}</p>
          <Button asChild className="w-full"><Link to="/staffs/login">Continue to Staff Portal</Link></Button>
        </div>
      ) : !token ? (
        <p role="alert" className="rounded-lg border border-destructive/40 p-4 text-sm text-destructive">This staff invitation link is missing its verification token. Contact the Superadmin to issue a new invitation.</p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {!configured && <p className="rounded-lg border p-3 text-sm text-muted-foreground">The OneCore API is not connected. Please try again when the service is available.</p>}
          {complete.isError && <p role="alert" className="text-sm text-destructive">{describeApiError(complete.error)}</p>}
          {message && <p role="alert" className="text-sm text-destructive">{message}</p>}
          <Field id="full-name" label="Your full name" value={fullName} onChange={event => setFullName(event.target.value)} autoComplete="name" />
          <Field id="staff-password" label="Create password (minimum 12 characters)" inputType="password" value={password} onChange={event => setPassword(event.target.value)} autoComplete="new-password" />
          <Field id="staff-password-confirm" label="Confirm password" inputType="password" value={confirmPassword} onChange={event => setConfirmPassword(event.target.value)} autoComplete="new-password" />
          <div className="rounded-lg bg-muted/40 p-3 text-xs text-muted-foreground"><ShieldCheck className="mr-1 inline size-4" /> Your account remains inactive until this invitation is verified. After activation, use the dedicated Staff Portal to sign in.</div>
          <Button type="submit" className="w-full" disabled={!configured || complete.isPending || !fullName.trim() || !password || !confirmPassword}>{complete.isPending ? "Verifying invitation…" : "Verify email & activate staff account"}</Button>
        </form>
      )}
    </AuthShell>
  );
}
