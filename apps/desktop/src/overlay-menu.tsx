/**
 * Entry point for the floating overlay context-menu window.
 *
 * Spawned by the Tauri `open_overlay_menu` command when the user
 * right-clicks the overlay indicator.  This runs in a separate,
 * always-on-top, decoration-less Tauri window.
 */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { OverlayMenu } from "@/pages/OverlayMenu";
import "./styles/overlay.css";

const rootEl = document.getElementById("root");
if (!rootEl) throw new Error("Root element #root not found in DOM");
createRoot(rootEl).render(
  <StrictMode>
    <OverlayMenu />
  </StrictMode>,
);
