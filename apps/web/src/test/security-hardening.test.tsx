import { describe, expect, it, vi } from "vitest";
import { render } from "@testing-library/react";
import { ChartStyle } from "@/components/ui/chart";
import { api, getAccessToken, setAccessToken, subscribeAuthChange } from "@/lib/api";

describe("Phase 2 frontend security hardening", () => {
  it("stores bearer access tokens in memory only and purges legacy browser storage", () => {
    window.localStorage.setItem("onecore-access-token", "legacy-leaked-token");
    window.sessionStorage.setItem("onecore-access-token", "legacy-session-token");

    const listener = vi.fn();
    const unsubscribe = subscribeAuthChange(listener);

    expect(getAccessToken()).toBeNull();
    expect(window.localStorage.getItem("onecore-access-token")).toBeNull();
    expect(window.sessionStorage.getItem("onecore-access-token")).toBeNull();

    setAccessToken("in-memory-jwt-token");
    expect(getAccessToken()).toBe("in-memory-jwt-token");
    expect(window.localStorage.getItem("onecore-access-token")).toBeNull();
    expect(window.sessionStorage.getItem("onecore-access-token")).toBeNull();
    expect(listener).toHaveBeenCalledTimes(1);

    api.logout();
    expect(getAccessToken()).toBeNull();
    expect(listener).toHaveBeenCalledTimes(2);
    unsubscribe();
  });

  it("sanitizes chart IDs and rejects CSS or HTML breakout payloads in ChartStyle", () => {
    const { container } = render(
      <ChartStyle
        id='sales" onclick="alert(1)'
        config={{
          safe: { color: "#173b67" },
          "bad; } </style><script>alert(1)</script>": { color: "#ff0000" },
          injectedValue: { color: "red; } body { background: url(https://evil.example)" },
        }}
      />,
    );

    const styleEl = container.querySelector("style");
    expect(styleEl).not.toBeNull();
    const css = styleEl?.textContent || "";
    expect(css).toContain("--color-safe: #173b67;");
    expect(css).not.toContain("</style>");
    expect(css).not.toContain("<script>");
    expect(css).not.toContain("evil.example");
    expect(css).not.toContain('onclick="alert(1)"');
  });
});
