import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "@tanstack/react-router";
import { initAuthSession } from "./lib/api";
import { router } from "./router";
import "./styles.css";

if (typeof window !== "undefined") {
  void initAuthSession();
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
);
