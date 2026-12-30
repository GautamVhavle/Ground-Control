/** Minimal Voice Agent control surface. Uses the same five-bar meter as dictation. */

import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  AudioLines,
  BrainCircuit,
  Check,
  ClipboardCopy,
  Mic,
  Play,
  Power,
  Settings2,
} from "lucide-react";
import type * as React from "react";

import {
  engineStateLabel,
  engineStateTone,
  formatKeycap,
  splitHotkey,
} from "@/components/voice-agent/agentFormat";
import { VoiceBars, type VoiceBarsMode } from "@/components/voice/VoiceBars";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { useVoicePreview } from "@/hooks/useVoicePreview";
import { cn } from "@/lib/utils";
import { fetchSettings } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { useVoiceAgentStore, type AgentPhase } from "@/stores/voiceAgent";

export interface VoiceAgentCardProps {
  isActive: boolean;
  llmEnabled: boolean;
  activating: boolean;
  deactivating: boolean;
  hotkeyLabel: string;
  onActivate: () => void;
  onDeactivate: () => void;
  onOpenSettings: () => void;
  onEnableLlm: () => void;
  onManageVoiceModel: () => void;
}

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-[#101115]";
const HOTKEY_PLACEHOLDER = "your hotkey";

function barsMode(phase: AgentPhase): VoiceBarsMode {
  if (phase === "listening") return "recording";
  if (phase === "thinking") return "thinking";
  if (phase === "speaking") return "speaking";
  if (phase === "error") return "skipped";
  return "idle";
}

function phaseLabel(phase: AgentPhase): string {
  if (phase === "listening") return "Listening";
  if (phase === "thinking") return "Thinking";
  if (phase === "speaking") return "Speaking";
  if (phase === "error") return "Something went wrong";
  return "Ready when you are";
}

function Keycaps({ label }: { label: string }): React.JSX.Element {
  if (label === HOTKEY_PLACEHOLDER) return <span>{label}</span>;
  return (
    <span className="inline-flex items-center gap-1 align-middle">
      {splitHotkey(label).map((key, index) => (
        <span key={`${key}-${index}`} className="inline-flex items-center gap-1">
          {index > 0 && <span className="text-[10px] text-zinc-500">+</span>}
          <kbd className="inline-flex h-5 min-w-5 items-center justify-center rounded-[5px] border border-white/10 bg-white/[0.055] px-1.5 font-sans text-[10px] font-semibold text-zinc-200">
            {formatKeycap(key)}
          </kbd>
        </span>
      ))}
    </span>
  );
}

export function VoiceAgentCard({
  isActive,
  llmEnabled,
  activating,
  deactivating,
  hotkeyLabel,
  onActivate,
  onDeactivate,
  onOpenSettings,
  onEnableLlm,
  onManageVoiceModel,
}: VoiceAgentCardProps): React.JSX.Element {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const phase = useVoiceAgentStore((s) => s.phase);
  const level = useVoiceAgentStore((s) => s.level);
  const engineState = useVoiceAgentStore((s) => s.engineState);

  const settingsQuery = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
  });
  const agentSettings = settingsQuery.data?.voice_agent;
  const { preview, pendingVoice } = useVoicePreview();

  const previewing = pendingVoice !== null;
  const voiceUnavailable = engineState === "unavailable" || engineState === "error";
  const activateDisabled = activating || !llmEnabled || voiceUnavailable;
  const tone = engineStateTone(engineState);
  const toneClass = {
    ok: "bg-[#30D158]",
    busy: "bg-[#0A84FF]",
    neutral: "bg-zinc-500",
    warn: "bg-[#FFD60A]",
    bad: "bg-[#FF453A]",
  }[tone];

  return (
    <section
      aria-labelledby="voice-agent-card-title"
      data-phase={phase}
      className="settings-group overflow-hidden"
    >
      <div className="flex flex-col gap-5 p-5 sm:p-6 lg:flex-row lg:items-center">
        <div className="flex min-w-0 flex-1 items-center gap-5">
          <div className="grid h-[72px] w-[72px] shrink-0 place-items-center rounded-[18px] border border-white/[0.07] bg-white/[0.035]">
            <VoiceBars mode={barsMode(phase)} level={level} size={46} />
          </div>
          <div className="min-w-0">
            <p className="text-[11px] font-medium text-[#8e8e93]">{phaseLabel(phase)}</p>
            <h2
              id="voice-agent-card-title"
              className="mt-0.5 text-[22px] font-semibold tracking-[-0.025em] text-[#f5f5f7]"
            >
              Ground Control Voice Agent
            </h2>
            <p className="mt-1 text-[13px] text-zinc-300">
              Ask out loud. Get answers out loud.
            </p>
            <p className="mt-1 flex items-center gap-1.5 text-[11.5px] text-zinc-500">
              <ClipboardCopy className="h-3.5 w-3.5" aria-hidden />
              Your clipboard is the context.
            </p>
            <ul
              aria-label="Voice Agent status"
              className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[11px] text-zinc-400"
            >
              <li className="inline-flex items-center gap-1.5 rounded-full bg-white/[0.05] px-2 py-1">
                {engineState === "loading" ? (
                  <Spinner size={10} aria-hidden />
                ) : (
                  <span className={cn("h-1.5 w-1.5 rounded-full", toneClass)} aria-hidden />
                )}
                {engineStateLabel(engineState)}
              </li>
              <li className="inline-flex items-center gap-1.5 rounded-full bg-white/[0.05] px-2 py-1">
                <BrainCircuit className="h-3 w-3" aria-hidden />
                {llmEnabled ? "LLM on" : "LLM off"}
              </li>
              {settingsQuery.isError && (
                <li className="inline-flex items-center gap-1.5 rounded-full bg-[#FF453A]/10 px-2 py-1 text-[#ff6961]">
                  <AlertTriangle className="h-3 w-3" aria-hidden />
                  Voice settings unavailable
                </li>
              )}
            </ul>
          </div>
        </div>

        <div className="flex w-full shrink-0 flex-col gap-2 lg:w-[272px]">
          {isActive ? (
            <div className="grid grid-cols-[1fr_auto] gap-1.5">
              <span
                role="status"
                className="inline-flex h-10 items-center justify-center gap-2 rounded-[10px] bg-[#30D158]/[0.12] px-3 text-[13px] font-semibold text-[#30D158]"
              >
                <Check className="h-4 w-4" aria-hidden />
                Active
              </span>
              <Button
                variant="outline"
                onClick={onDeactivate}
                disabled={deactivating}
                aria-busy={deactivating}
                className={cn("h-10 rounded-[10px] px-3 text-xs", FOCUS_RING)}
              >
                {deactivating ? <Spinner size={14} aria-hidden /> : <Power className="h-3.5 w-3.5" aria-hidden />}
                Turn off
              </Button>
            </div>
          ) : (
            <Button
              onClick={onActivate}
              disabled={activateDisabled}
              aria-busy={activating}
              className={cn("h-10 w-full rounded-[10px] font-semibold", FOCUS_RING)}
            >
              {activating ? (
                <>
                  <Spinner size={15} aria-hidden />
                  Activating…
                </>
              ) : (
                <>
                  <AudioLines className="h-4 w-4" aria-hidden />
                  Activate
                </>
              )}
            </Button>
          )}

          <div className="grid grid-cols-2 gap-1.5">
            <Button
              variant="outline"
              onClick={onOpenSettings}
              className={cn("h-10 rounded-[10px] px-2.5 text-xs", FOCUS_RING)}
            >
              <Settings2 className="h-3.5 w-3.5" aria-hidden />
              Settings
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                if (agentSettings) preview(agentSettings.voice, agentSettings.speed);
              }}
              disabled={!agentSettings || previewing || voiceUnavailable}
              aria-busy={previewing || settingsQuery.isPending}
              className={cn("h-10 rounded-[10px] px-2.5 text-xs", FOCUS_RING)}
            >
              {previewing || settingsQuery.isPending ? (
                <Spinner size={14} aria-hidden />
              ) : (
                <Play className="h-3.5 w-3.5" aria-hidden />
              )}
              Preview voice
            </Button>
          </div>
        </div>
      </div>

      {!llmEnabled && (
        <div
          role="note"
          className="flex flex-wrap items-center gap-3 border-t border-white/[0.065] px-5 py-3 sm:px-6"
        >
          <AlertTriangle className="h-4 w-4 shrink-0 text-[#FFD60A]" aria-hidden />
          <p className="flex-1 text-xs text-zinc-300">Enable the LLM to use the Voice Agent</p>
          <Button
            variant="outline"
            size="sm"
            onClick={onEnableLlm}
            className={cn("h-8 rounded-lg", FOCUS_RING)}
          >
            Enable LLM
          </Button>
        </div>
      )}

      {voiceUnavailable && (
        <div
          role="note"
          className="flex flex-wrap items-center gap-3 border-t border-white/[0.065] px-5 py-3 sm:px-6"
        >
          <AlertTriangle className="h-4 w-4 shrink-0 text-[#FFD60A]" aria-hidden />
          <p className="flex-1 text-xs text-zinc-300">
            {engineState === "unavailable"
              ? "Download Kokoro-82M in Models to enable spoken answers."
              : "Kokoro-82M could not load. Verify the model in Models."}
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={onManageVoiceModel}
            className={cn("h-8 rounded-lg", FOCUS_RING)}
          >
            Open Models
          </Button>
        </div>
      )}

      <ol
        aria-label="How to use the Voice Agent"
        className="grid border-t border-white/[0.065] lg:grid-cols-3"
      >
        <li className="flex items-center gap-3 px-5 py-3 text-xs text-zinc-400 sm:px-6">
          <ClipboardCopy className="h-4 w-4 shrink-0 text-zinc-500" aria-hidden />
          Copy context first (optional)
        </li>
        <li className="flex items-center gap-3 border-t border-white/[0.065] px-5 py-3 text-xs text-zinc-400 sm:px-6 lg:border-l lg:border-t-0">
          <Mic className="h-4 w-4 shrink-0 text-zinc-500" aria-hidden />
          <span>
            Hold <Keycaps label={hotkeyLabel} /> and ask
          </span>
        </li>
        <li className="flex items-center gap-3 border-t border-white/[0.065] px-5 py-3 text-xs text-zinc-400 sm:px-6 lg:border-l lg:border-t-0">
          <AudioLines className="h-4 w-4 shrink-0 text-zinc-500" aria-hidden />
          Press again to interrupt
        </li>
      </ol>
    </section>
  );
}
