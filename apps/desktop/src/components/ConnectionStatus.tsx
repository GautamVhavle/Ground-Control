/**
 * Connection status indicator shown in the application shell.
 * Reflects the current WebSocket connection state from the Zustand store.
 */

import { type ConnectionStatus, useConnectionStore } from "@/stores/connection";

const STATUS_CONFIG: Record<ConnectionStatus, { label: string; dotClass: string }> = {
  connected: {
    label: "Connected",
    dotClass: "bg-green-500",
  },
  connecting: {
    label: "Connecting…",
    dotClass: "bg-yellow-500 animate-pulse",
  },
  disconnected: {
    label: "Disconnected",
    dotClass: "bg-zinc-500",
  },
  error: {
    label: "Error",
    dotClass: "bg-destructive animate-pulse",
  },
};

export function ConnectionStatus() {
  const status = useConnectionStore((s) => s.status);
  const { label, dotClass } = STATUS_CONFIG[status];

  return (
    <div
      className="flex items-center justify-between px-3 py-2"
      role="status"
      aria-label={`Backend ${label}`}
    >
      <span className="text-xs text-muted-foreground/50">Backend</span>
      <span className={`h-2 w-2 shrink-0 rounded-full ${dotClass}`} aria-hidden />
    </div>
  );
}
