import { Button } from "@/components/ui/button";

type Props = { message: string; retrying: boolean; onRetry: () => void };

export function WorkspaceDashboardError({ message, retrying, onRetry }: Props) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/30 bg-card p-5 text-sm text-destructive"
    >
      <span>{message}</span>
      <Button variant="outline" size="sm" onClick={onRetry} disabled={retrying}>
        {retrying ? "Retrying…" : "Retry dashboard"}
      </Button>
    </div>
  );
}
