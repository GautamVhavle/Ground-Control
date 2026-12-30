/** Ask AI - spoken questions answered with clipboard, screenshot or file context. */

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  BrainCircuit,
  Check,
  ClipboardCopy,
  FileText,
  Image as ImageIcon,
  Mic,
  Sparkles,
} from "lucide-react";

import {
  fetchLLMModes,
  fetchLLMStatus,
  fetchSettings,
  setActiveLLMMode,
} from "@/services/http";
import { ASK_AI_MODE_ID } from "@/constants/builtin-modes";
import { VoiceBars } from "@/components/voice/VoiceBars";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";
import { LocalLlmConfirmDialog } from "@/components/llm/LocalLlmConfirmDialog";
import { isLocalBackendProvider } from "@/constants/providerPresets";
import { llmStatusRefetchInterval } from "@/lib/llmStatus";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { notify } from "@/stores/notifications";

const CONTEXT_ITEMS = [
  { icon: ClipboardCopy, label: "Copied text" },
  { icon: ImageIcon, label: "Screenshot" },
  { icon: FileText, label: "Files" },
] as const;

const STEPS = [
  { icon: ClipboardCopy, title: "Add context", detail: "Copy text, capture a screenshot or attach a file." },
  { icon: Mic, title: "Ask out loud", detail: "Hold Option, ask your question and release." },
  { icon: Sparkles, title: "Get the answer", detail: "The reply appears in your active app as plain text." },
] as const;

/** Dedicated Ask AI page. */
export function AskAI(): React.JSX.Element {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const navigate = useNavigationStore((s) => s.navigate);
  const queryClient = useQueryClient();
  const [confirmLocalOpen, setConfirmLocalOpen] = useState(false);

  const { data: modesData, isLoading: modesLoading } = useQuery({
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

  const activeModeId = modesData?.active_mode_id ?? "default";
  const isActive = activeModeId === ASK_AI_MODE_ID;
  const llmEnabled = llmStatus?.llm_enabled ?? settings?.llm.enabled ?? false;

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["llm-modes"] });
    void queryClient.invalidateQueries({ queryKey: ["settings"] });
  };

  const activate = useMutation({
    mutationFn: () => setActiveLLMMode(ASK_AI_MODE_ID, backendUrl),
    onSuccess: () => {
      notify.success("Ask AI is active", "Hold your shortcut and ask a question.");
      invalidate();
    },
    onError: (err: Error) => notify.error("Could not activate Ask AI", err.message),
  });

  const backToDictation = useMutation({
    mutationFn: () => setActiveLLMMode("default", backendUrl),
    onSuccess: () => {
      notify.success("Dictation is active again");
      invalidate();
    },
    onError: (err: Error) => notify.error("Could not switch modes", err.message),
  });

  const providerName = llmStatus?.display_name || "your configured LLM";
  const usesLocalModel = llmStatus?.is_local === true || isLocalBackendProvider(settings?.llm.provider);
  const requestActivation = () => {
    if (usesLocalModel) setConfirmLocalOpen(true);
    else activate.mutate();
  };

  return (
    <PageShell>
      <PageHeader
        title="Ask AI"
        description="Ask a question out loud. Ground Control answers in the app you are already using."
        actions={
          <button
            type="button"
            onClick={() => navigate("llms")}
            className="rounded-lg px-2 py-1.5 text-xs font-medium text-[#409cff] hover:bg-white/[0.045]"
          >
            AI settings
          </button>
        }
      />

      <section className="settings-group overflow-hidden" aria-labelledby="ask-ai-panel-title">
        <div className="flex flex-col gap-6 p-5 sm:p-6 lg:flex-row lg:items-center">
          <div className="flex min-w-0 flex-1 items-center gap-5">
            <div className="relative grid h-[72px] w-[72px] shrink-0 place-items-center overflow-hidden rounded-[18px] border border-white/[0.07] bg-white/[0.035]">
              <VoiceBars mode="idle" size={38} className="opacity-90" />
              <span className="absolute right-2 top-2 grid h-[17px] w-[17px] place-items-center rounded-full bg-[#0A84FF] text-white">
                <Sparkles className="h-2.5 w-2.5" aria-hidden />
              </span>
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2 id="ask-ai-panel-title" className="text-[17px] font-semibold tracking-[-0.015em]">
                  Spoken questions with context
                </h2>
                {isActive && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#30D158]/[0.11] px-2 py-0.5 text-[10px] font-medium text-[#30D158]">
                    <Check className="h-2.5 w-2.5" aria-hidden />
                    Active
                  </span>
                )}
              </div>
              <p className="mt-1 max-w-[490px] text-xs leading-5 text-zinc-400">
                Hold your shortcut, ask naturally and release. The answer is pasted as plain text.
                Nothing is read aloud.
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-1.5">
                {CONTEXT_ITEMS.map(({ icon: Icon, label }) => (
                  <span
                    key={label}
                    className="inline-flex items-center gap-1.5 rounded-md bg-white/[0.05] px-2 py-1 text-[10.5px] text-zinc-400"
                  >
                    <Icon className="h-3 w-3" aria-hidden />
                    {label}
                  </span>
                ))}
              </div>
            </div>
          </div>

          <div className="flex w-full shrink-0 flex-col gap-2 lg:w-[224px]">
            {isActive ? (
              <span
                role="status"
                className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-[10px] bg-[#0A84FF]/[0.12] text-[13px] font-semibold text-[#64b5ff]"
              >
                <Check className="h-4 w-4" aria-hidden />
                Ask AI is active
              </span>
            ) : llmEnabled ? (
              <Button
                onClick={requestActivation}
                disabled={activate.isPending || modesLoading}
                className="h-10 rounded-[10px] text-[13px] font-semibold"
              >
                {activate.isPending ? <Spinner size={14} aria-hidden /> : <Sparkles className="h-4 w-4" aria-hidden />}
                Use Ask AI
              </Button>
            ) : (
              <Button
                onClick={() => navigate("llms")}
                className="h-10 rounded-[10px] text-[13px] font-semibold"
              >
                <BrainCircuit className="h-4 w-4" aria-hidden />
                Connect an LLM
              </Button>
            )}
            {isActive && (
              <Button
                variant="outline"
                onClick={() => backToDictation.mutate()}
                disabled={backToDictation.isPending}
                className="h-10 rounded-[10px] text-xs"
              >
                <ArrowLeft className="h-3.5 w-3.5" aria-hidden />
                Switch to default dictation
              </Button>
            )}
            {llmEnabled && (
              <p className="text-center text-[10.5px] text-zinc-500">Connected to {providerName}</p>
            )}
          </div>
        </div>

        {!llmEnabled && (
          <div
            role="note"
            className="flex items-center gap-2.5 border-t border-white/[0.065] px-5 py-3 text-[11.5px] text-zinc-400 sm:px-6"
          >
            <BrainCircuit className="h-4 w-4 shrink-0 text-[#FFD60A]" aria-hidden />
            Ask AI needs an LLM. Add an OpenAI-compatible endpoint, Ollama, LM Studio or llama.cpp.
          </div>
        )}

        <ol className="grid border-t border-white/[0.065] lg:grid-cols-3" aria-label="How Ask AI works">
          {STEPS.map(({ icon: Icon, title, detail }, index) => (
            <li
              key={title}
              className={`flex items-start gap-3 px-5 py-4 sm:px-6 ${
                index > 0 ? "border-t border-white/[0.065] lg:border-l lg:border-t-0" : ""
              }`}
            >
              <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-md bg-white/[0.055] text-zinc-400">
                <Icon className="h-3.5 w-3.5" aria-hidden />
              </span>
              <div>
                <p className="text-xs font-medium text-zinc-200">{title}</p>
                <p className="mt-0.5 text-[11px] leading-[1.45] text-zinc-500">{detail}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <LocalLlmConfirmDialog
        open={confirmLocalOpen}
        onOpenChange={setConfirmLocalOpen}
        onConfirm={() => activate.mutate()}
        feature="Ask AI"
      />
    </PageShell>
  );
}
