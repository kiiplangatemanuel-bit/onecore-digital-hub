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

export const Route = createFileRoute("/developers/register")({
  head: () => pageHead({title:"Create developer account",description:"Create an organization account to request OneCore developer API access.",path:"/developers/register",noindex:true}),
  component: DeveloperRegister,
});

function DeveloperRegister() {
  const configured = isApiConfigured();
  const [errors,setErrors] = useState<FieldErrors>({});
  const mutation = useMutation({mutationFn:api.register});
  const submit = (event:FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const fd = new FormData(event.currentTarget);
    const parsed = registerSchema.safeParse({name:fd.get("name"),organization:fd.get("organization"),email:fd.get("email"),password:fd.get("password")});
    if (!parsed.success) { setErrors(fieldErrors(parsed.error.issues)); return; }
    setErrors({});
    mutation.mutate(parsed.data);
  };
  return <AuthShell title="Create a developer account" subtitle="Register your organization for the OneCore developer programme. API credentials are issued only after developer access is reviewed and enabled."
    footer={<>Already registered? <Link to="/developers/login" className="font-medium text-primary hover:underline">Developer sign in</Link></>}>
    {!configured && <ApiPendingNotice feature="Developer registration"/>}
    {mutation.isSuccess ? <div role="status" className="flex flex-col items-center rounded-xl border bg-card p-8 text-center">
      <CheckCircle2 className="size-10 text-success"/><p className="mt-4 text-lg font-semibold">Check your email</p>
      <p className="mt-1 text-sm text-muted-foreground">{mutation.data.message}</p>
      <p className="mt-3 text-sm text-muted-foreground">After verifying your email, sign in here and request the Developer API module for your organization. Access is not granted automatically.</p>
      <Link to="/developers/login" className="mt-4 text-sm font-semibold text-primary underline">Continue to developer sign in</Link>
    </div> : <form onSubmit={submit} noValidate className="space-y-4">
      {mutation.isError && <div role="alert" className="flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"><AlertCircle className="mt-0.5 size-4 shrink-0"/>{describeApiError(mutation.error)}</div>}
      <Field id="name" label="Full name" autoComplete="name" error={errors["name"]}/>
      <Field id="organization" label="Developer organization or company" autoComplete="organization" error={errors["organization"]}/>
      <Field id="email" label="Developer work email" type="email" autoComplete="email" error={errors["email"]}/>
      <Field id="password" label="Password" type="password" autoComplete="new-password" error={errors["password"]}/>
      <p className="text-xs text-muted-foreground">At least 12 characters, including letters and numbers. Email verification is required. Creating an account does not automatically grant API credentials or customer data access.</p>
      <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured || mutation.isPending}>{mutation.isPending ? "Creating account…" : "Create developer account"}</Button>
    </form>}
  </AuthShell>;
}
