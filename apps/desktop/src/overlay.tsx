/**
 * Entry point for the floating overlay window.
 *
 * Renders a small, draggable, transparent indicator that shows
 * recording state. This runs in a separate Tauri window.
 */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { OverlayIndicator } from "@/components/overlay/OverlayIndicator";
import { DEFAULT_BACKEND_URL } from "@/services/http";
import { WebSocketClient, toWebSocketUrl } from "@/services/websocket";
import "./styles/overlay.css";

const rootEl = document.getElementById("root");
if (!rootEl) throw new Error("Root element #root not found in DOM");
// The overlay is its own JS context, so it owns its client instead of sharing the main window's.
const client = new WebSocketClient(toWebSocketUrl(DEFAULT_BACKEND_URL));
createRoot(rootEl).render(
  <StrictMode>
    <OverlayIndicator client={client} />
  </StrictMode>,
);
