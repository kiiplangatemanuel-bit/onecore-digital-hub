import { StartClient } from "@tanstack/react-start/client";
import { StrictMode } from "react";
import { hydrateRoot } from "react-dom/client";

// TanStack Start owns the document shell and renders it on the server.
// Hydrate that same document instead of mounting a second, nested SPA root.
hydrateRoot(
  document,
  <StrictMode>
    <StartClient />
  </StrictMode>,
);
