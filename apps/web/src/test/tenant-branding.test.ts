import { describe, expect, it } from "vitest";
import {
  isPlatformHostname,
  isTenantRouteAllowed,
  safeTenantLogoUrl,
} from "../lib/tenant-branding";

describe("tenant white-label host rules", () => {
  it("recognises OneCore, preview and local development hosts as platform hosts", () => {
    expect(isPlatformHostname("onecore.co.ke")).toBe(true);
    expect(isPlatformHostname("api.onecore.co.ke")).toBe(true);
    expect(isPlatformHostname("onecore-digital-hub.vercel.app")).toBe(true);
    expect(isPlatformHostname("localhost")).toBe(true);
  });

  it("recognises client-owned domains as tenant hosts", () => {
    expect(isPlatformHostname("portal.example.org")).toBe(false);
    expect(isPlatformHostname("staff.example.co.ke")).toBe(false);
  });

  it("allows only tenant website, authentication and workspace routes on client domains", () => {
    for (const path of [
      "/",
      "/login",
      "/forgot-password",
      "/verify-email",
      "/accept-invitation",
      "/app",
      "/app/education",
      "/account/security",
      "/files",
      "/support",
    ]) {
      expect(isTenantRouteAllowed(path)).toBe(true);
    }
    for (const path of [
      "/products",
      "/solutions",
      "/about",
      "/register",
      "/admin",
      "/superadmin-white-label",
      "/developers",
    ]) {
      expect(isTenantRouteAllowed(path)).toBe(false);
    }
  });

  it("accepts only HTTP(S) tenant logo URLs", () => {
    expect(safeTenantLogoUrl("https://cdn.example.org/logo.svg")).toBe(
      "https://cdn.example.org/logo.svg",
    );
    expect(safeTenantLogoUrl("javascript:alert(1)")).toBe("");
    expect(safeTenantLogoUrl("data:image/svg+xml,unsafe")).toBe("");
    expect(safeTenantLogoUrl(undefined)).toBe("");
  });
});
