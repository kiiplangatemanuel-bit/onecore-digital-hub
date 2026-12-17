import type { ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";
import hero from "@/assets/hero-infrastructure.jpg";

export function AuthShell({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer: ReactNode;
}) {
  return (
    <div className="grid min-h-screen bg-background lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div className="relative flex flex-col px-5 py-6 md:px-10 lg:px-14">
        <div className="flex items-center justify-between">
          <Logo />
          <ThemeToggle />
        </div>
        <main
          id="main"
          className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-12"
        >
          <div className="rounded-2xl border border-border/80 bg-card p-6 shadow-elevated sm:p-8">
            <p className="eyebrow mb-3 text-primary">Secure OneCore access</p>
            <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
            <p className="mt-2 text-sm text-muted-foreground">{subtitle}</p>
            <div className="mt-8">{children}</div>
            <div className="mt-8 border-t border-border/70 pt-5 text-sm text-muted-foreground">
              {footer}
            </div>
          </div>
        </main>
        <p className="text-xs text-muted-foreground">
          <Link to="/" className="hover:text-foreground">
            ← Back to OneCore
          </Link>
        </p>
      </div>
      <div className="surface-ink relative hidden min-h-full overflow-hidden lg:block">
        <img
          src={hero}
          alt=""
          width={1600}
          height={1104}
          className="absolute inset-0 h-full w-full object-cover opacity-70"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-ink via-ink/40 to-transparent" />
        <div className="absolute bottom-0 max-w-2xl p-12 xl:p-16">
          <p className="eyebrow text-primary">OneCore workspace</p>
          <p className="mt-3 max-w-md font-display text-3xl font-semibold leading-tight">
            Services, billing, team access and support — in one place.
          </p>
        </div>
      </div>
    </div>
  );
}
