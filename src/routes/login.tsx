import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Field, fieldErrors, type FieldErrors } from "@/components/site/Field";
import { api, describeApiError, isApiConfigured } from "@/lib/api";
import { loginSchema } from "@/lib/validation";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/login")({
  head: () => pageHead({ title: "Workplace sign in", description: "Sign in to your OneCore workplace.", path: "/login" }),
  component: () => <LoginForm />,
});

const privilegedRoles = ["root_superadmin","platform_admin","cms_admin"];

export function LoginForm({ adminMode = false }: { adminMode?: boolean }) {
  const configured = isApiConfigured();
  const [errors,setErrors]=useState<FieldErrors>({});
  const [code,setCode]=useState("");
  const [roleRejected,setRoleRejected]=useState(false);
  const login=useMutation({mutationFn:(body:{email:string;password:string})=>api.login(body,adminMode?"admin":"workplace")});
  const challenge=useMutation({mutationFn:({token,value}:{token:string;value:string})=>api.completeMfaChallenge(token,value)});
  const signedIn=!!challenge.data?.access_token||!!login.data?.access_token&& !login.data.mfa_required&&!login.data.mfa_enrollment_required;
  const profile=useQuery({queryKey:["post-login-role",adminMode],queryFn:api.me,enabled:signedIn,retry:false});
  const role=profile.data?.platform_role?.toLowerCase()??"";
  const privileged=privilegedRoles.includes(role);

  useEffect(()=>{
    if(!profile.isSuccess)return;
    if((!adminMode&&privileged)||(adminMode&&!privileged)){
      api.logout();
      setRoleRejected(true);
    }
  },[profile.isSuccess,privileged,adminMode]);

  function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const data=new FormData(event.currentTarget);
    const parsed=loginSchema.safeParse({email:data.get("email"),password:data.get("password")});
    if(!parsed.success){setErrors(fieldErrors(parsed.error.issues));return;}
    setErrors({});
    setRoleRejected(false);
    login.mutate(parsed.data);
  }
  function submitMfa(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const challengeToken=login.data?.challenge_token;
    if(typeof challengeToken==="string"&&code.trim())challenge.mutate({token:challengeToken,value:code.trim()});
  }

  return <AuthShell
    title={adminMode?"Administrator sign in":"Workplace sign in"}
    subtitle={adminMode?"Use your privileged OneCore administrator account.":"Access your organization workspace."}
    footer={adminMode?<>Workplace account? <Link to="/login" className="font-medium text-primary hover:underline">Workplace sign in</Link></>:<>New to OneCore? <Link to="/register" className="font-medium text-primary hover:underline">Create an account</Link></>}
  >
    {!configured&&<ApiPendingNotice feature="Sign-in"/>}
    {(login.isError||challenge.isError)&&<div role="alert" className="mb-4 flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"><AlertCircle className="mt-0.5 size-4 shrink-0"/>{describeApiError(login.error??challenge.error)}</div>}
    {roleRejected?<div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive">
      {adminMode?"This account does not have a platform administrator role.":"Platform administrator accounts cannot use workplace sign-in. Use the dedicated administrator sign-in page."}
      <a href={adminMode?"/login":"/admin/login"} className="mt-3 block font-semibold underline">{adminMode?"Go to workplace sign in":"Go to administrator sign in"}</a>
    </div>:login.data?.mfa_required&&typeof login.data.challenge_token==="string"?<form onSubmit={submitMfa} className="space-y-4">
      <p className="text-sm text-muted-foreground">Enter the six-digit code from your authenticator app, or use a recovery code.</p>
      <Field id="mfa-code" label="Authenticator or recovery code" value={code} onChange={event=>setCode(event.target.value)} autoComplete="one-time-code"/>
      <Button type="submit" className="w-full" disabled={challenge.isPending||!code.trim()}>{challenge.isPending?"Verifying…":"Verify and continue"}</Button>
    </form>:login.data?.mfa_enrollment_required?<div role="status" className="rounded-lg border p-4 text-sm">Privileged accounts must enrol in multi-factor authentication before accessing OneCore.<a href="/mfa-setup" className="mt-3 block font-semibold text-primary underline">Set up MFA →</a></div>:signedIn?profile.isPending?<p role="status" className="rounded-lg border p-4 text-sm">Checking your account permissions…</p>:profile.isError?<p role="alert" className="rounded-lg border p-4 text-sm text-destructive">{describeApiError(profile.error)}</p>:privileged===adminMode?<div role="status" className="rounded-lg border border-success/40 bg-success/10 p-4 text-sm">Signed in successfully. Your secure session is ready.<a href={adminMode?"/superadmin":"/app"} className="mt-3 block font-semibold text-primary underline">{adminMode?"Open platform administration →":"Open your workspace →"}</a></div>:<p role="status" className="rounded-lg border p-4 text-sm">Checking account access…</p>:<form onSubmit={submit} noValidate className="space-y-4">
      <Field id="email" label="Work email" type="email" autoComplete="email" error={errors["email"]}/>
      <Field id="password" label="Password" type="password" autoComplete="current-password" error={errors["password"]}/>
      <p className="text-right text-sm"><a href="/forgot-password" className="text-primary hover:underline">Forgot password?</a></p>
      <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured||login.isPending}>{login.isPending?"Signing in…":"Log in"}</Button>
      <p className="text-center text-sm"><Link to="/support" className="text-muted-foreground hover:text-foreground">Trouble signing in? Contact support</Link></p>
      {!adminMode&&<p className="text-center text-sm"><a href="/admin/login" className="text-muted-foreground underline hover:text-foreground">Administrator sign in</a></p>}
    </form>}
  </AuthShell>;
}
