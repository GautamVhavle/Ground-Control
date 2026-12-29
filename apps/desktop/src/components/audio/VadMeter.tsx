import { useCallback, useEffect, useState } from "react";
import { m, useMotionValue } from "framer-motion";

import { useWebSocketMessages } from "@/hooks/useWebSocketMessages";
import type { WebSocketMessage } from "@/types/api";

/** Settings for a self-contained voice activity meter. */
export interface VadMeterProps {
  label: string;
  labelSpacing?: "compact" | "normal";
  isMicTesting?: boolean;
}

/** Render live VAD updates without updating the page that contains the meter. */
export function VadMeter({ label, labelSpacing = "normal", isMicTesting }: VadMeterProps) {
  const level = useMotionValue(0);
  const [percent, setPercent] = useState(0);

  const handleMessage = useCallback((msg: WebSocketMessage) => {
    if (msg.type !== "vad_result") return;
    const payload = msg.payload as { probability?: number };
    const probability = payload.probability ?? 0;
    const clamped = Number.isFinite(probability) ? Math.min(1, Math.max(0, probability)) : 0;
    level.set(clamped);
    setPercent(Math.round(clamped * 100));
  }, [level]);
  useWebSocketMessages("vad_result", handleMessage);

  useEffect(() => {
    if (isMicTesting === false) {
      level.set(0);
      setPercent(0);
    }
  }, [isMicTesting, level]);

  const color = percent > 70 ? "bg-destructive" : percent > 40 ? "bg-yellow-400" : "bg-green-400";

  return (
    <>
      <div
        className="h-4 overflow-hidden rounded-full bg-muted"
        role="meter"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label}
      >
        <m.div className={`h-full w-full origin-left rounded-full ${color}`} style={{ scaleX: level }} />
      </div>
      <div className={`${labelSpacing === "compact" ? "mt-1" : "mt-1.5"} flex justify-between text-xs text-muted-foreground`}>
        <span>Silence</span>
        <span>{percent}%</span>
        <span>Active</span>
      </div>
    </>
  );
}