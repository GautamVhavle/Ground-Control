/**
 * Notification store - ephemeral toast queue with auto-dismiss.
 *
 * @module stores/notifications
 */

import { create } from "zustand";

export type NotificationVariant = "info" | "success" | "warning" | "error";

export interface Notification {
  /** Unique identifier */
  id: string;
  variant: NotificationVariant;
  title: string;
  message?: string;
  /** Auto-dismiss after this many ms. Undefined means manual dismiss only. */
  durationMs?: number;
}

interface NotificationsState {
  notifications: Notification[];
  /** Add a notification. Returns the generated id. */
  add: (n: Omit<Notification, "id">) => string;
  /** Remove a notification by id. */
  dismiss: (id: string) => void;
  /** Remove all notifications. */
  clear: () => void;
}

const MAX_VISIBLE = 5;

let _seq = 0;

export const useNotificationsStore = create<NotificationsState>((set) => ({
  notifications: [],

  add(n) {
    const id = `notif-${++_seq}`;
    set((state) => ({
      notifications: [...state.notifications.slice(-(MAX_VISIBLE - 1)), { ...n, id }],
    }));
    return id;
  },

  dismiss(id) {
    set((state) => ({
      notifications: state.notifications.filter((n) => n.id !== id),
    }));
  },

  clear() {
    set({ notifications: [] });
  },
}));

/**
 * Convenience helpers for common notification variants.
 * These call `useNotificationsStore.getState().add(...)` directly so they can
 * be used outside of React components (e.g. in services).
 */
export const notify = {
  info(title: string, message?: string, durationMs = 4000): string {
    return useNotificationsStore.getState().add({ variant: "info", title, message, durationMs });
  },
  success(title: string, message?: string, durationMs = 3000): string {
    return useNotificationsStore.getState().add({ variant: "success", title, message, durationMs });
  },
  warning(title: string, message?: string, durationMs = 5000): string {
    return useNotificationsStore.getState().add({ variant: "warning", title, message, durationMs });
  },
  error(title: string, message?: string, durationMs = 6000): string {
    return useNotificationsStore.getState().add({ variant: "error", title, message, durationMs });
  },
};

