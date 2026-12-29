/**
 * ActionTip - tooltip wrapper for the Voice Agent's icon buttons.
 *
 * Brings its own `TooltipProvider` so the components work anywhere (and in tests)
 * without relying on an app-level provider.
 */

import type * as React from "react";

import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

/** Props of {@link ActionTip}. */
export interface ActionTipProps {
  /** Tooltip text. */
  label: string;
  /** Preferred side of the trigger the tooltip opens on. */
  side?: "top" | "bottom" | "left" | "right";
  /** The single focusable element that triggers the tooltip. */
  children: React.ReactElement;
}

/** Wrap a single focusable element with a tooltip (opens on hover and keyboard focus). */
export function ActionTip({ label, side = "top", children }: ActionTipProps): React.JSX.Element {
  return (
    <TooltipProvider delayDuration={250} skipDelayDuration={100}>
      <Tooltip>
        <TooltipTrigger asChild>{children}</TooltipTrigger>
        <TooltipContent side={side}>{label}</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}
