/** Voice Agent - dedicated spoken assistant page, separate from dictation modes. */

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";

import { VoiceAgentCard } from "@/components/voice-agent/VoiceAgentCard";
import { VoiceAgentSettingsDialog } from "@/components/voice-agent/VoiceAgentSettingsDialog";
import { Button } from "@/components/ui/button";
import { fetchLLMModes, fetchLLMStatus, fetchSettings, setActiveLLMMode } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { notify } from "@/stores/notifications";
import { VOICE_AGENT_MODE_ID } from "@/stores/voiceAgent";
import { isMacOS } from "@/lib/platform";

/** Dedicated Voice Agent page. */
export function VoiceAgent(): React.JSX.Element {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const navigate = useNavigationStore((s) => s.navigate);
  const queryClient = useQueryClient();
  const [settingsOpen, setSettingsOpen] = useState(false);

  const { data: modesData } = useQuery({
    queryKey: ["llm-modes", backendUrl],
    queryFn: () => fetchLLMModes(backendUrl),
  });
  const { data: llmStatus } = useQuery({
    queryKey: ["llm-status", backendUrl],
    queryFn: () => fetchLLMStatus(backendUrl),
  });
  const { data: settings } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
  });

  const activeModeId = modesData?.active_mode_id ?? "default";
  const isActive = activeModeId === VOICE_AGENT_MODE_ID;
  const llmEnabled = llmStatus?.llm_enabled ?? settings?.llm.enabled ?? false;
  const hotkey = settings?.hotkeys.record_combination ?? (isMacOS() ? "alt" : "ctrl+space");

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["llm-modes"] });
    void queryClient.invalidateQueries({ queryKey: ["settings"] });
  };

  const activate = useMutation({
    mutationFn: () => setActiveLLMMode(VOICE_AGENT_MODE_ID, backendUrl),
    onSuccess: () => {
      notify.success("Voice Agent is active", "Hold your shortcut and ask out loud.");
      invalidate();
    },
    onError: (err: Error) => notify.error("Could not activate Voice Agent", err.message),
  });

  const backToDictation = useMutation({
    mutationFn: () => setActiveLLMMode("default", backendUrl),
    onSuccess: () => {
      notify.success("Dictation is active again");
      invalidate();
    },
    onError: (err: Error) => notify.error("Could not switch modes", err.message),
  });

  return (
    <div className="mx-auto flex w-full max-w-[900px] flex-col gap-5 py-4">
      <header className="flex items-center justify-between gap-4 px-1">
        <div>
          <h1 className="text-[22px] font-semibold tracking-[-0.025em]">Voice Agent</h1>
          <p className="mt-0.5 text-[13px] text-muted-foreground">
            Spoken answers, using your clipboard as context.
          </p>
        </div>
        {isActive && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => backToDictation.mutate()}
            disabled={backToDictation.isPending}
            className="h-8 shrink-0 rounded-lg"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Default dictation
          </Button>
        )}
      </header>

      <VoiceAgentCard
        isActive={isActive}
        llmEnabled={llmEnabled}
        activating={activate.isPending}
        hotkeyLabel={hotkey}
        onActivate={() => activate.mutate()}
        onOpenSettings={() => setSettingsOpen(true)}
        onEnableLlm={() => navigate("llms")}
      />

      <VoiceAgentSettingsDialog open={settingsOpen} onOpenChange={setSettingsOpen} />
    </div>
  );
}
