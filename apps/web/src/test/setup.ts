import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => {
  cleanup();
});

if (typeof window !== "undefined" && !window.scrollTo) {
  window.scrollTo = () => {};
}
if (typeof window !== "undefined") {
  window.scrollTo = () => {};
}
