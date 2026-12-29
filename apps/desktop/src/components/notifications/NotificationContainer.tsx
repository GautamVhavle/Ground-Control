/** Fixed, centered toast stack that never takes space from the application layout. */

import { useNotificationsStore } from "@/stores/notifications";
import { NotificationToast } from "./NotificationToast";

/** Render active notifications without participating in any flex/grid layout. */
export function NotificationContainer() {
  const notifications = useNotificationsStore((s) => s.notifications);

  return (
    <div
      className="pointer-events-none fixed bottom-5 left-1/2 z-[100] flex w-auto max-w-[calc(100vw-2rem)] -translate-x-1/2 flex-col items-center gap-2"
      aria-label="Notifications"
    >
      {notifications.map((n) => (
        <NotificationToast key={n.id} notification={n} />
      ))}
    </div>
  );
}
