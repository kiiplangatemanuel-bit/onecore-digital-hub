import { Link } from "@tanstack/react-router";
import { cn } from "@/lib/utils";

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" aria-hidden="true" className={cn("size-7", className)}>
      <rect x="1.5" y="1.5" width="37" height="37" rx="12" className="fill-current" />
      <path
        d="M20 13V9.5M25.5 16.8 29 14.8M25.5 23.2 29 25.2M20 27v3.5M14.5 23.2 11 25.2M14.5 16.8 11 14.8"
        className="fill-none stroke-background"
        strokeLinecap="round"
        strokeWidth="2"
      />
      <circle cx="20" cy="20" r="7" className="fill-primary stroke-background" strokeWidth="2" />
      <circle cx="20" cy="7.5" r="2" className="fill-background" />
      <circle cx="31.2" cy="14" r="2" className="fill-background" />
      <circle cx="31.2" cy="26" r="2" className="fill-background" />
      <circle cx="20" cy="32.5" r="2" className="fill-background" />
      <circle cx="8.8" cy="26" r="2" className="fill-background" />
      <circle cx="8.8" cy="14" r="2" className="fill-background" />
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
