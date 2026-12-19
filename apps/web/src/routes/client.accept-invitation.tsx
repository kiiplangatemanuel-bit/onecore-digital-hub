import { useEffect, useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { apiRequest, getAccessToken } from "@/lib/api";
import { pageHead } from "@/lib/site";

export const Route=createFileRoute("/client/accept-invitation")({
  head:()=>pageHead({title:"Accept Project Invitation",description:"Activate secure OneCore client project access.",path:"/client/accept-invitation",noindex:true}),
  component:AcceptClientInvitation,
});

function AcceptClientInvitation(){
  const [token,setToken]=useState("");
  const [password,setPassword]=useState("");
  const [confirm,setConfirm]=useState("");
  const [message,setMessage]=useState("");
  const [error,setError]=useState("");
  const [existing,setExisting]=useState(false);
  const [busy,setBusy]=useState(false);
  useEffect(()=>{
    const value=new URLSearchParams(window.location.hash.slice(1)).get("token")||"";
    setToken(value);
    if(value&&getAccessToken()){
      setBusy(true);
      apiRequest("/corporate/client/invitations/accept",{method:"POST",body:{token:value}})
        .then(()=>{window.location.replace("/client/portal");})
        .catch(e=>{setBusy(false);setError(e instanceof Error?e.message:"Could not accept invitation.");});
    }
  },[]);
  async function activate(event:FormEvent){
    event.preventDefault();setError("");setMessage("");
    if(!token){setError("The invitation link is missing its secure token.");return;}
    if(password.length<12||!/[A-Za-z]/.test(password)||!/\d/.test(password)){setError("Use at least 12 characters, including a letter and a number.");return;}
    if(password!==confirm){setError("The passwords do not match.");return;}
    setBusy(true);
    try{
      await apiRequest("/corporate/client/invitations/activate",{method:"POST",body:{token,password}});
      setMessage("Your client account is activated. Sign in to view your project once the second representative has also accepted.");
    }catch(e){
      const text=e instanceof Error?e.message:"Could not activate the invitation.";
      if(text.toLowerCase().includes("existing account"))setExisting(true);
      setError(text);
    }finally{setBusy(false);}
  }
  const signInUrl="/client/login?next="+encodeURIComponent("/client/accept-invitation#token="+token);
  return <main className="grid min-h-screen place-items-center bg-slate-50 px-4 py-10 text-slate-900"><section className="w-full max-w-lg rounded-2xl border bg-white p-7 shadow-sm">
    <p className="text-xs font-bold uppercase tracking-[.2em] text-rose-700">OneCore · Client access</p>
    <h1 className="mt-2 text-2xl font-bold">Accept project invitation</h1>
    <p className="mt-2 text-sm text-slate-600">Create your individual sign-in to view approved progress for the project you were invited to.</p>
    {busy&&<p className="mt-5 rounded-lg bg-slate-50 p-3 text-sm">Activating your invitation…</p>}
    {message&&<div role="status" className="mt-5 rounded-lg bg-emerald-50 p-4 text-sm text-emerald-900">{message}<a className="mt-3 block font-semibold underline" href="/client/login">Continue to client sign in</a></div>}
    {error&&<div role="alert" className="mt-5 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</div>}
    {existing?<a className="mt-5 block rounded-lg bg-rose-700 px-4 py-3 text-center font-semibold text-white" href={signInUrl}>Sign in with invited email</a>:!message&&<form onSubmit={activate} className="mt-5 space-y-4">
      <label className="grid gap-1 text-sm"><span className="font-medium">Create password</span><input type="password" autoComplete="new-password" value={password} onChange={e=>setPassword(e.target.value)} required minLength={12} className="rounded-lg border p-3"/></label>
      <label className="grid gap-1 text-sm"><span className="font-medium">Confirm password</span><input type="password" autoComplete="new-password" value={confirm} onChange={e=>setConfirm(e.target.value)} required minLength={12} className="rounded-lg border p-3"/></label>
      <button disabled={busy||!token} className="w-full rounded-lg bg-rose-700 px-4 py-3 font-semibold text-white disabled:opacity-50">{busy?"Activating…":"Activate client access"}</button>
    </form>}
    <p className="mt-5 text-xs text-slate-500">Invitation links expire after seven days and can only be used once. If you were not expecting this invitation, do not continue.</p>
  </section></main>;
}
