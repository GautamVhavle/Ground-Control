import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider } from "@tanstack/react-query";
import { LazyMotion, domAnimation } from "framer-motion";
import { App } from "./app";
import { isMacOS } from "@/lib/platform";
import { isTauri } from "@tauri-apps/api/core";
import { createQueryClient } from "@/lib/queryClient";
import "./styles/globals.css";

// Block the browser context menu (right-click) in production builds.
// Dev mode keeps it enabled so devtools are still accessible.
if (!import.meta.env.DEV) {
  document.addEventListener("contextmenu", (e) => e.preventDefault(), { capture: true });
}

document.documentElement.classList.toggle("native-glass", isMacOS() && isTauri());
const queryClient = createQueryClient();

const rootEl = document.getElementById("root");
if (!rootEl) throw new Error("Root element #root not found in DOM");
createRoot(rootEl).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <LazyMotion features={domAnimation} strict>
        <App />
      </LazyMotion>
    </QueryClientProvider>
  </StrictMode>,
);
