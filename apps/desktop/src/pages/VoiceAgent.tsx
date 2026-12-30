/** Voice Agent - dedicated spoken assistant page, separate from dictation modes. */

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { VoiceAgentCard } from "@/components/voice-agent/VoiceAgentCard";
import { VoiceAgentConversation } from "@/components/voice-agent/VoiceAgentConversation";
import { VoiceAgentSettingsDialog } from "@/components/voice-agent/VoiceAgentSettingsDialog";
import { LocalLlmConfirmDialog } from "@/components/llm/LocalLlmConfirmDialog";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";
import {
  fetchAgentStatus,
  fetchLLMModes,
  fetchLLMStatus,
  fetchSettings,
  setActiveLLMMode,
} from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { notify } from "@/stores/notifications";
import { VOICE_AGENT_MODE_ID, useVoiceAgentStore } from "@/stores/voiceAgent";
import { formatHotkeyLabel, isMacOS } from "@/lib/platform";
import { isLocalBackendProvider } from "@/constants/providerPresets";
import { llmStatusRefetchInterval } from "@/lib/llmStatus";

/** Dedicated Voice Agent page. */
export function VoiceAgent(): React.JSX.Element {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const navigate = useNavigationStore((s) => s.navigate);
  const queryClient = useQueryClient();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [confirmLocalOpen, setConfirmLocalOpen] = useState(false);
  const applyAgentStatus = useVoiceAgentStore((s) => s.applyStatus);

  const { data: modesData } = useQuery({
    queryKey: ["llm-modes", backendUrl],
    queryFn: () => fetchLLMModes(backendUrl),
  });
  const { data: llmStatus } = useQuery({
    queryKey: ["llm-status", backendUrl],
    queryFn: () => fetchLLMStatus(backendUrl),
    refetchInterval: (query) => llmStatusRefetchInterval(query.state.data),
    refetchIntervalInBackground: true,
  });
  const { data: settings } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
  });
  const { data: agentStatus } = useQuery({
    queryKey: ["agent-status", backendUrl],
    queryFn: () => fetchAgentStatus(backendUrl),
  });

  useEffect(() => {
    if (agentStatus) applyAgentStatus(agentStatus);
  }, [agentStatus, applyAgentStatus]);

  const activeModeId = modesData?.active_mode_id ?? "default";
  const isActive = activeModeId === VOICE_AGENT_MODE_ID;
  const llmEnabled = llmStatus?.llm_enabled ?? settings?.llm.enabled ?? false;
  const hotkey = settings?.hotkeys.record_combination ?? (isMacOS() ? "alt" : "ctrl+space");
  const voiceHotkey = settings?.hotkeys.voice_agent_combination ?? hotkey;
  const usesLocalModel = llmStatus
    ? llmStatus.is_local
    : isLocalBackendProvider(settings?.llm.provider);

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["llm-modes"] });
    void queryClient.invalidateQueries({ queryKey: ["settings"] });
  };

  const activate = useMutation({
    mutationFn: () => setActiveLLMMode(VOICE_AGENT_MODE_ID, backendUrl),
    onSuccess: (data) => {
      queryClient.setQueryData(["llm-modes", backendUrl], data);
      notify.success("Voice Agent is active", "Hold your shortcut and ask out loud.");
      invalidate();
    },
    onError: (err: Error) => notify.error("Could not activate Voice Agent", err.message),
  });

  const backToDictation = useMutation({
    mutationFn: () => setActiveLLMMode("default", backendUrl),
    onSuccess: (data) => {
      queryClient.setQueryData(["llm-modes", backendUrl], data);
      notify.success("Dictation is active again");
      invalidate();
    },
    onError: (err: Error) => notify.error("Could not switch modes", err.message),
  });

  return (
    <PageShell>
      <PageHeader
        title="Voice Agent"
        description="Spoken answers, using your clipboard as context."
      />

      <VoiceAgentCard
        isActive={isActive}
        llmEnabled={llmEnabled}
        activating={activate.isPending}
        deactivating={backToDictation.isPending}
        hotkeyLabel={voiceHotkey}
        onActivate={() => (usesLocalModel ? setConfirmLocalOpen(true) : activate.mutate())}
        onDeactivate={() => backToDictation.mutate()}
        onOpenSettings={() => setSettingsOpen(true)}
        onEnableLlm={() => navigate("llms")}
        onManageVoiceModel={() => navigate("speech-models")}
      />

      <VoiceAgentConversation
        voiceHotkeyLabel={
          voiceHotkey ? formatHotkeyLabel(voiceHotkey) : "your shortcut"
        }
      />

      <VoiceAgentSettingsDialog open={settingsOpen} onOpenChange={setSettingsOpen} />
      <LocalLlmConfirmDialog
        open={confirmLocalOpen}
        onOpenChange={setConfirmLocalOpen}
        onConfirm={() => activate.mutate()}
        feature="Voice Agent"
      />
    </PageShell>
  );
}
