import type { ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { ArrowRight, PlugZap } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function PageHero({
  eyebrow,
  title,
  intro,
  children,
}: {
  eyebrow: string;
  title: ReactNode;
  intro?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <section className="surface-ink relative overflow-hidden border-b border-ink-border">
      <div className="grid-lines pointer-events-none absolute inset-0 opacity-40 [mask-image:linear-gradient(to_bottom,black,transparent)]" />
      <div className="container-page relative py-12 md:py-16 lg:py-20">
        <p className="eyebrow animate-rise text-primary">{eyebrow}</p>
        <h1 className="animate-rise mt-4 max-w-4xl text-4xl font-semibold leading-[1.08] tracking-tight md:text-5xl lg:text-6xl">
          {title}
        </h1>
        {intro && (
          <p className="animate-rise mt-5 max-w-2xl text-base text-ink-muted md:text-lg">{intro}</p>
        )}
        {children && <div className="animate-rise mt-8">{children}</div>}
      </div>
    </section>
  );
}

export function Section({
  eyebrow,
  title,
  intro,
  children,
  className,
}: {
  eyebrow?: string;
  title?: ReactNode;
  intro?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("container-page py-10 md:py-14 lg:py-16", className)}>
      {(eyebrow || title) && (
        <div className="mb-10 max-w-2xl">
          {eyebrow && <p className="eyebrow text-primary">{eyebrow}</p>}
          {title && <h2 className="mt-3 text-3xl font-semibold md:text-4xl">{title}</h2>}
          {intro && <p className="mt-4 text-muted-foreground">{intro}</p>}
        </div>
      )}
      {children}
    </section>
  );
}

export function CtaBand({ title, body }: { title: string; body: string }) {
  return (
    <section className="container-page pb-20">
      <div className="surface-ink relative overflow-hidden rounded-2xl px-6 py-12 md:px-12 md:py-16">
        <div className="grid-lines pointer-events-none absolute inset-0 opacity-30" />
        <div className="relative flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
          <div className="max-w-xl">
            <h2 className="text-2xl font-semibold md:text-3xl">{title}</h2>
            <p className="mt-3 text-ink-muted">{body}</p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Button variant="hero" size="lg" asChild>
              <Link to="/support">
                Talk to our team <ArrowRight />
              </Link>
            </Button>
            <Button variant="ink" size="lg" asChild>
              <Link to="/support">Talk to us</Link>
            </Button>
          </div>
        </div>
      </div>
    </section>
  );
}

/** Honest placeholder for content that depends on data not yet published. */
export function EmptyNotice({
  title,
  body,
  action,
}: {
  title: string;
  body: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-border/80 bg-card p-8 text-center shadow-elevated md:p-12">
      <h3 className="text-lg font-semibold">{title}</h3>
      <div className="mx-auto mt-2 max-w-md text-sm text-muted-foreground">{body}</div>
      {action && <div className="mt-6 flex justify-center">{action}</div>}
    </div>
  );
}

export function ApiPendingNotice({ feature }: { feature: string }) {
  return (
    <div
      role="status"
      className="flex gap-3 rounded-lg border border-warning/40 bg-warning/10 p-4 text-sm"
    >
      <PlugZap className="mt-0.5 size-4 shrink-0 text-warning" />
      <p>
        <span className="font-medium">{feature} isn't connected yet.</span>{" "}
        <span className="text-muted-foreground">
          This form will work once the website is connected to the service API.
        </span>
      </p>
    </div>
  );
}
