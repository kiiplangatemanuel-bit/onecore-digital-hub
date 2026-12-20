import type { CSSProperties, ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiRequest, getApiBaseUrl } from "@/lib/api";
import { Link } from "@tanstack/react-router";
import { ArrowRight, PlugZap } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type BackgroundSettings = { position?: string; fit?: "cover" | "contain" | "fill"; overlay?: number; scale?: number };
type PublicAppearance = { section_backgrounds?: Record<string, string>; section_background_settings?: Record<string, BackgroundSettings> };
function useSectionBackground(slot: string) {
  const query = useQuery({
    queryKey: ["public-site-appearance"],
    queryFn: () => apiRequest<PublicAppearance>("/public-site/appearance"),
    retry: false,
    staleTime: 0,
    refetchInterval: 3000,
    refetchOnWindowFocus: true,
  });
  const path = query.data?.section_backgrounds?.[slot];
  const settings = query.data?.section_background_settings?.[slot] ?? {};
  return {
    url: path && getApiBaseUrl() ? getApiBaseUrl() + path : null,
    imageStyle: {
      objectPosition: settings.position ?? "center",
      objectFit: settings.fit ?? "cover",
      transform: `scale(${Math.min(200, Math.max(50, settings.scale ?? 100)) / 100})`,
    } as CSSProperties,
    overlay: Math.min(90, Math.max(0, settings.overlay ?? 45)),
  };
}
function sectionSlot(title: ReactNode): string {
  if (typeof title !== "string") return "platform";
  const value = title.toLowerCase();
  if (value.includes("product")) return "products";
  if (value.includes("solution") || value.includes("industry")) return "solutions";
  if (value.includes("service")) return "services";
  if (value.includes("serve") || value.includes("sector")) return "sectors";
  if (value.includes("testimonial") || value.includes("client")) return "testimonials";
  if (value.includes("about")) return "about";
  if (value.includes("career")) return "careers";
  if (value.includes("trust") || value.includes("security")) return "trust";
  return "platform";
}

export function PageHero({ eyebrow, title, intro, children }: {
  eyebrow: string; title: ReactNode; intro?: ReactNode; children?: ReactNode;
}) {
  const background = useSectionBackground("hero");
  return (
    <section className="relative isolate overflow-hidden border-b border-ink-border bg-slate-950">
      {background.url && <img src={background.url} alt="" aria-hidden="true" style={background.imageStyle} className="pointer-events-none absolute inset-0 z-0 h-full w-full" />}
      {background.url && <div className="pointer-events-none absolute inset-0 z-10 bg-slate-950" style={{ opacity: background.overlay / 100 }} />}
      <div className="container-page relative z-20 flex min-h-[22rem] items-center justify-center py-14 text-center md:min-h-[30rem] md:py-20">
        <div className="w-full max-w-4xl rounded-2xl border border-white/20 bg-slate-950/75 p-6 shadow-2xl backdrop-blur-sm md:p-10">
          <p className="eyebrow animate-rise text-primary">{eyebrow}</p>
          <h1 className="animate-rise mt-4 text-4xl font-semibold leading-[1.08] tracking-tight text-white md:text-5xl lg:text-6xl">{title}</h1>
          {intro && <p className="animate-rise mx-auto mt-5 max-w-2xl text-base text-white/90 md:text-lg">{intro}</p>}
          {children && <div className="animate-rise mt-8 flex flex-wrap justify-center gap-3">{children}</div>}
        </div>
      </div>
    </section>
  );
}

export function Section({ eyebrow, title, intro, children, className }: {
  eyebrow?: string; title?: ReactNode; intro?: ReactNode; children: ReactNode; className?: string;
}) {
  const background = useSectionBackground(sectionSlot(title));
  return (
    <section className={cn("relative isolate overflow-hidden py-10 md:py-14 lg:py-16", className)}>
      {background.url && <img src={background.url} alt="" aria-hidden="true" style={background.imageStyle} className="pointer-events-none absolute inset-0 z-0 h-full w-full" />}
      {background.url && <div className="pointer-events-none absolute inset-0 z-10 bg-background" style={{ opacity: background.overlay / 100 }} />}
      <div className="container-page relative z-20">
        <div className={cn("rounded-2xl border border-border/70 p-5 shadow-elevated backdrop-blur-sm md:p-8", background.url ? "bg-background/85" : "bg-background")}>
          {(eyebrow || title) && <div className="mx-auto mb-8 max-w-3xl text-center">
            {eyebrow && <p className="eyebrow text-primary">{eyebrow}</p>}
            {title && <h2 className="mt-3 text-3xl font-semibold md:text-4xl">{title}</h2>}
            {intro && <p className="mt-4 text-muted-foreground">{intro}</p>}
          </div>}
          {children}
        </div>
      </div>
    </section>
  );
}

export function CtaBand({ title, body }: { title: string; body: string }) {
  const background = useSectionBackground("cta");
  return (
    <section className="relative isolate overflow-hidden py-10 md:py-14">
      {background.url && <img src={background.url} alt="" aria-hidden="true" style={background.imageStyle} className="pointer-events-none absolute inset-0 z-0 h-full w-full" />}
      {background.url && <div className="pointer-events-none absolute inset-0 z-10 bg-slate-950" style={{ opacity: background.overlay / 100 }} />}
      <div className="container-page relative z-20">
        <div className="relative overflow-hidden rounded-2xl border border-white/15 bg-slate-950/90 px-6 py-12 text-white shadow-2xl backdrop-blur-sm md:px-12 md:py-16">
          <div className="flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
            <div className="max-w-xl"><h2 className="text-2xl font-semibold md:text-3xl">{title}</h2><p className="mt-3 text-white/80">{body}</p></div>
            <div className="flex flex-wrap gap-3">
              <Button variant="hero" size="lg" asChild><Link to="/support">Talk to our team <ArrowRight /></Link></Button>
              <Button variant="ink" size="lg" asChild><Link to="/support">Talk to us</Link></Button>
            </div>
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
