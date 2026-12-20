import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { isPlatformHostname } from "@/lib/tenant-branding";

type PublicThemeSettings = {
  font_family?: string;
  heading_font?: string;
  body_size?: number;
  heading_scale?: number;
  primary?: string;
  secondary?: string;
  accent?: string;
  background?: string;
  surface?: string;
  text?: string;
  muted_text?: string;
  header_background?: string;
  footer_background?: string;
  border?: string;
};

const cssVariables: Record<keyof PublicThemeSettings, string> = {
  font_family: "--public-font-body",
  heading_font: "--public-font-heading",
  body_size: "--public-body-size",
  heading_scale: "--public-heading-scale",
  primary: "--primary",
  secondary: "--secondary",
  accent: "--accent",
  background: "--background",
  surface: "--card",
  text: "--foreground",
  muted_text: "--muted-foreground",
  header_background: "--public-header-background",
  footer_background: "--public-footer-background",
  border: "--border",
};

export function PublicTheme() {
  const appearance = useQuery({
    queryKey: ["public-site-appearance"],
    queryFn: () => apiRequest<{ theme?: PublicThemeSettings }>("/public-site/appearance"),
    enabled: typeof window === "undefined" || isPlatformHostname(window.location.hostname),
    retry: false,
    staleTime: 60_000,
  });

  useEffect(() => {
    if (!isPlatformHostname(window.location.hostname)) return;
    const root = document.documentElement;
    const previous = new Map<string, string>();
    const theme = appearance.data?.theme;
    if (!theme) return;
    for (const [key, cssName] of Object.entries(cssVariables) as [keyof PublicThemeSettings, string][]) {
      const value = theme[key];
      if (value === undefined || value === null || value === "") continue;
      previous.set(cssName, root.style.getPropertyValue(cssName));
      const cssValue =
        key === "font_family" || key === "heading_font"
          ? `"${String(value).replace(/["\\\\]/g, "")}", ui-sans-serif, system-ui, sans-serif`
          : key === "body_size"
            ? `${Number(value)}px`
            : String(value);
      root.style.setProperty(cssName, cssValue);
    }
    root.dataset.publicTheme = "active";
    return () => {
      for (const [name, value] of previous) {
        if (value) root.style.setProperty(name, value);
        else root.style.removeProperty(name);
      }
      delete root.dataset.publicTheme;
    };
  }, [appearance.data?.theme]);

  return null;
}
