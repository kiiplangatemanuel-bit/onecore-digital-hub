import { useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Field, fieldErrors, type FieldErrors } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { registerSchema } from "@/lib/validation";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/register")({
  head: () => pageHead({ title: "Create an account", description: "Register your organisation with OneCore to manage services, billing and support in one workspace.", path: "/register" }),
  component: Register,
});

function Register() {
  const configured = isApiConfigured();
  const [errors, setErrors] = useState<FieldErrors>({});
  const mutation = useMutation({ mutationFn: api.register });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const parsed = registerSchema.safeParse({
      name: fd.get("name"),
      organization: fd.get("organization"),
      email: fd.get("email"),
      password: fd.get("password"),
    });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error.issues));
    setErrors({});
    mutation.mutate(parsed.data);
  };

  return (
    <AuthShell
      title="Get started"
      subtitle="Create your organisation's OneCore account."
      footer={<>Already have an account? <Link to="/login" className="font-medium text-primary hover:underline">Log in</Link></>}
    >
      {mutation.isSuccess ? (
        <div role="status" className="flex flex-col items-center rounded-xl border bg-card p-8 text-center">
          <CheckCircle2 className="size-10 text-success" />
          <p className="mt-4 text-lg font-semibold">Account request received</p>
          <p className="mt-1 text-sm text-muted-foreground">Check your email for next steps.</p>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-4">
          {!configured && <ApiPendingNotice feature="Registration" />}
          {mutation.isError && (
            <div role="alert" className="flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
              <AlertCircle className="mt-0.5 size-4 shrink-0" />{describeApiError(mutation.error)}
            </div>
          )}
          <Field id="name" label="Full name" autoComplete="name" error={errors["name"]} />
          <Field id="organization" label="Organisation" autoComplete="organization" error={errors["organization"]} />
          <Field id="email" label="Work email" type="email" autoComplete="email" error={errors["email"]} />
          <Field id="password" label="Password" type="password" autoComplete="new-password" error={errors["password"]} />
          <p className="text-xs text-muted-foreground">At least 10 characters, with letters and numbers.</p>
          <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured || mutation.isPending}>
            {mutation.isPending ? "Creating account…" : "Create account"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
