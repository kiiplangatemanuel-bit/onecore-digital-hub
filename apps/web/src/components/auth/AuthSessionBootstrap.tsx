import { useEffect } from "react";
import { restoreSession } from "@/lib/api";

/** Restore a browser session from the HttpOnly refresh cookie once per app mount. */
export function AuthSessionBootstrap() {
  useEffect(() => {
    void restoreSession();
  }, []);

  return null;
}
