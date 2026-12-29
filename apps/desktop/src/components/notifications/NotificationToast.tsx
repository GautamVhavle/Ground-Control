/** Compact toast card with a single neutral glass treatment. */

import { useEffect } from "react";
import { AlertCircle, AlertTriangle, CheckCircle, Info, X } from "lucide-react";

import {
  useNotificationsStore,
  type Notification,
  type NotificationVariant,
} from "@/stores/notifications";

interface NotificationToastProps {
  notification: Notification;
}

const VARIANT_ICON: Record<NotificationVariant, React.ElementType> = {
  info: Info,
  success: CheckCircle,
  warning: AlertTriangle,
  error: AlertCircle,
};

const VARIANT_COLOR: Record<NotificationVariant, string> = {
  info: "text-white/80",
  success: "text-[#30D158]",
  warning: "text-amber-300",
  error: "text-rose-300",
};

/** One transient message; it fades vertically and never affects surrounding layout. */
export function NotificationToast({ notification }: NotificationToastProps) {
  const dismiss = useNotificationsStore((s) => s.dismiss);

  useEffect(() => {
    if (!notification.durationMs) return;
    const timer = window.setTimeout(() => dismiss(notification.id), notification.durationMs);
    return () => window.clearTimeout(timer);
  }, [notification.id, notification.durationMs, dismiss]);

  const Icon = VARIANT_ICON[notification.variant];

  return (
    <div
      className="toast-enter pointer-events-auto flex max-w-md items-start gap-2.5 rounded-xl border border-white/10 bg-[#101013f2] px-3.5 py-2.5 text-foreground shadow-[0_14px_36px_rgba(0,0,0,.5)]"
      role="alert"
      aria-live="polite"
    >
      <Icon className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${VARIANT_COLOR[notification.variant]}`} aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="text-[13px] font-medium leading-5">{notification.title}</p>
        {notification.message && (
          <p className="text-[11px] leading-4 text-muted-foreground">{notification.message}</p>
        )}
      </div>
      <button
        type="button"
        onClick={() => dismiss(notification.id)}
        className="-mr-1 mt-0.5 rounded p-0.5 text-muted-foreground/70 transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        aria-label="Dismiss notification"
      >
        <X className="h-3 w-3" />
      </button>
    </div>
  );
}
