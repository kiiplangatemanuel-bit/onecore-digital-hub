import { useEffect,useRef,useState,type FormEvent } from "react";
import { createFileRoute,Link } from "@tanstack/react-router";
import { useMutation,useQuery } from "@tanstack/react-query";
import { AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/site/AuthShell";
import { ApiPendingNotice } from "@/components/site/blocks";
import { Field,fieldErrors,type FieldErrors } from "@/components/site/Field";
import { api,describeApiError,isApiConfigured } from "@/lib/api";
import { loginSchema } from "@/lib/validation";
import { pageHead } from "@/lib/site";

export const Route=createFileRoute("/login")({
  head:()=>pageHead({title:"Workplace sign in",description:"Sign in to your OneCore workplace.",path:"/login"}),
  component:()=> <LoginForm/>,
});
const privilegedRoles=["root_superadmin","platform_admin","cms_admin"];

export function LoginForm({adminMode=false}:{adminMode?:boolean}){
  const configured=isApiConfigured();
  const [errors,setErrors]=useState<FieldErrors>({});
  const [code,setCode]=useState("");
  const [challengeNotice,setChallengeNotice]=useState("");
  const [challengeExpired,setChallengeExpired]=useState(false);
  const [roleRejected,setRoleRejected]=useState(false);
  const redirected=useRef(false);
  const login=useMutation({mutationFn:(body:{email:string;password:string})=>api.login(body,adminMode?"admin":"workplace")});
  const challenge=useMutation({
    mutationFn:({token,value}:{token:string;value:string})=>api.completeMfaChallenge(token,value),
    onError:error=>{
      const message=describeApiError(error);
      setChallengeNotice(message);
      if(/sign in again to request a new challenge/i.test(message)){setChallengeExpired(true);setCode("");login.reset();}
    },
  });
  const signedIn=!!challenge.data?.access_token||!!login.data?.access_token&&!login.data.mfa_required&&!login.data.mfa_enrollment_required;
  const profile=useQuery({queryKey:["post-login-profile",adminMode],queryFn:api.me,enabled:signedIn,retry:false});
  const role=profile.data?.platform_role?.toLowerCase()??"";
  const privileged=privilegedRoles.includes(role);
  useEffect(()=>{
    if(!profile.isSuccess||redirected.current)return;
    if(privileged!==adminMode){api.logout();setRoleRejected(true);return;}
    redirected.current=true;
    window.location.assign(adminMode?"/superadmin":"/app");
  },[profile.isSuccess,privileged,adminMode]);

  const onSubmit=(event:FormEvent<HTMLFormElement>)=>{
    event.preventDefault();
    const fd=new FormData(event.currentTarget);
    const parsed=loginSchema.safeParse({email:fd.get("email"),password:fd.get("password")});
    if(!parsed.success){setErrors(fieldErrors(parsed.error.issues));return;}
    setErrors({});setChallengeNotice("");setChallengeExpired(false);setRoleRejected(false);setCode("");redirected.current=false;
    challenge.reset();login.reset();login.mutate(parsed.data);
  };
  const onMfaSubmit=(event:FormEvent<HTMLFormElement>)=>{
    event.preventDefault();
    const token=login.data?.challenge_token;
    if(typeof token==="string"&&code.trim()){setChallengeNotice("");challenge.mutate({token,value:code.trim()});}
  };

  return <AuthShell
    title={adminMode?"Administrator sign in":"Workplace sign in"}
    subtitle={adminMode?"Use your privileged OneCore administrator account.":"Access your organization workspace."}
    footer={adminMode?<>Workplace account? <Link to="/login" className="font-medium text-primary hover:underline">Workplace sign in</Link></>:<>New to OneCore? <Link to="/register" className="font-medium text-primary hover:underline">Create an account</Link></>}
  >
    {!configured&&<ApiPendingNotice feature="Sign-in"/>}
    {(login.isError||challenge.isError||challengeNotice)&&<div role="alert" className="mb-4 flex gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive"><AlertCircle className="mt-0.5 size-4 shrink-0"/>{challengeNotice||describeApiError(login.error??challenge.error)}</div>}
    {roleRejected?<div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive">
      {adminMode?"This account does not have a platform administrator role.":"Platform administrators must use administrator sign-in."}
      <a href={adminMode?"/login":"/admin/login"} className="mt-3 block font-semibold underline">{adminMode?"Go to workplace sign in":"Go to administrator sign in"}</a>
    </div>:signedIn?<p role="status" className="rounded-lg border p-4 text-sm">Credentials verified. Checking your role and opening the correct workspace…</p>
    :challengeExpired?<form onSubmit={onSubmit} noValidate className="space-y-4">
      <p className="text-sm text-muted-foreground">Your previous MFA challenge is no longer valid. Enter your password again to receive a fresh challenge.</p>
      <Field id="email" label="Work email" type="email" autoComplete="email" error={errors["email"]}/>
      <Field id="password" label="Password" type="password" autoComplete="current-password" error={errors["password"]}/>
      <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured||login.isPending}>{login.isPending?"Signing in…":"Sign in and get a new code"}</Button>
    </form>:login.data?.mfa_required&&typeof login.data.challenge_token==="string"?<form onSubmit={onMfaSubmit} className="space-y-4">
      <p className="text-sm text-muted-foreground">Enter the six-digit code from your authenticator app, or use a recovery code.</p>
      <Field id="mfa-code" label="Authenticator or recovery code" value={code} onChange={event=>setCode(event.target.value)} autoComplete="one-time-code"/>
      <Button type="submit" className="w-full" disabled={challenge.isPending||!code.trim()}>{challenge.isPending?"Verifying…":"Verify and continue"}</Button>
    </form>:login.data?.mfa_enrollment_required?<div role="status" className="rounded-lg border p-4 text-sm">Privileged accounts must enrol in multi-factor authentication before accessing OneCore.<a href="/mfa-setup" className="mt-3 block font-semibold text-primary underline">Set up MFA →</a></div>:<form onSubmit={onSubmit} noValidate className="space-y-4">
      <Field id="email" label="Work email" type="email" autoComplete="email" error={errors["email"]}/>
      <Field id="password" label="Password" type="password" autoComplete="current-password" error={errors["password"]}/>
      <p className="text-right text-sm"><a href="/forgot-password" className="text-primary hover:underline">Forgot password?</a></p>
      <Button type="submit" variant="hero" size="lg" className="w-full" disabled={!configured||login.isPending}>{login.isPending?"Signing in…":"Log in"}</Button>
      <p className="text-center text-sm"><Link to="/support" className="text-muted-foreground hover:text-foreground">Trouble signing in? Contact support</Link></p>
      {!adminMode&&<p className="text-center text-sm"><a href="/admin/login" className="text-muted-foreground underline hover:text-foreground">Administrator sign in</a></p>}
    </form>}
  </AuthShell>;
}
