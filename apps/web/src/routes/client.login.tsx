import { createFileRoute } from "@tanstack/react-router";
import { LoginForm } from "./login";
import { pageHead } from "@/lib/site";

export const Route = createFileRoute("/client/login")({
  head:()=>pageHead({title:"Client Project Sign In",description:"Secure sign in for authorised OneCore project representatives.",path:"/client/login",noindex:true}),
  component:()=> <LoginForm clientMode />,
});
