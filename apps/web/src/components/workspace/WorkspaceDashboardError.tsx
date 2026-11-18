import { Button } from "@/components/ui/button";

type Props = { message: string; retrying: boolean; onRetry: () => void };

export function WorkspaceDashboardError({ message, retrying, onRetry }: Props) {
  return (
    <div role="alert" className="rounded-xl border border-destructive/30 bg-card p-5 text-sm">
      <p className="text-destructive">{message}</p>
      <Button className="mt-3" variant="outline" size="sm" onClick={onRetry} disabled={retrying}>
        {retrying ? "Retrying dashboard…" : "Retry dashboard"}
      </Button>
    </div>
  );
}
