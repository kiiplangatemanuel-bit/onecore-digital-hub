import { ProductClientCentrePanel } from "@/components/superadmin/ProductClientCentrePanel";

/** Legacy tab alias: the workflow is now internal client intake and delivery tracking. */
export function ClientImplementationPanel({canManage}:{canManage:boolean}) {
  return <ProductClientCentrePanel canManage={canManage}/>;
}
