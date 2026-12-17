import { Link } from "@tanstack/react-router";
import { cn } from "@/lib/utils";

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn("size-7", className)}>
      <rect x="1" y="1" width="30" height="30" rx="8" className="fill-current" />
      <circle cx="16" cy="16" r="9" className="fill-none stroke-background" strokeWidth="2.5" />
      <circle cx="16" cy="16" r="3.5" className="fill-primary" />
    </svg>
  );
}

export function Logo({
  className,
  tone = "default",
}: {
  className?: string;
  tone?: "default" | "ink";
}) {
  return (
    <Link
      to="/"
      className={cn("inline-flex items-center gap-2.5", className)}
      aria-label="OneCore home"
    >
      <LogoMark
        className={
          tone === "ink"
            ? "text-ink-foreground [&_.stroke-background]:stroke-ink"
            : "text-foreground"
        }
      />
      <span className="font-display text-lg font-semibold tracking-tight">
        One<span className="text-primary">Core</span>
      </span>
    </Link>
  );
}
