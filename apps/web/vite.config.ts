import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { tanstackStart } from "@tanstack/react-start/plugin/vite";
import { nitro } from "nitro/vite";

export default defineConfig({
  // This app uses TanStack Start (SSR + server functions), not a plain Vite SPA.
  // Nitro supplies the production server output consumed by Vercel.
  // Do not let Nitro install its generic HTML-template renderer: it takes
  // precedence over TanStack Start's SSR catch-all and returns the empty
  // index.html shell for every document request.
  plugins: [
    tanstackStart(),
    nitro({ renderer: false }),
    react(),
    tailwindcss(),
  ],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    host: "0.0.0.0",
    port: 3000,
    allowedHosts: true,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
  },
});
