/** Conversation workspace for text and spoken Voice Agent turns. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  AudioLines,
  Copy,
  MessageSquarePlus,
  RefreshCw,
  Send,
  Square,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type * as React from "react";

import { describeError, toPlainSpeechText } from "@/components/voice-agent/agentFormat";
import { VoiceBars } from "@/components/voice/VoiceBars";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import {
  askAgent,
  fetchConversation,
  replayAgent,
  resetConversation,
  stopAgent,
} from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";
import { useVoiceAgentStore } from "@/stores/voiceAgent";
import { cn } from "@/lib/utils";

interface VoiceAgentConversationProps {
  voiceHotkeyLabel: string;
}

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-[#101115]";

function LiveDots(): React.JSX.Element {
  return (
    <span className="inline-flex items-center gap-1" aria-label="Ground Control is thinking">
      {[0, 1, 2].map((index) => (
        <span
          key={index}
          className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#8b7cf6]"
          style={{ animationDelay: `${index * 140}ms` }}
        />
      ))}
    </span>
  );
}

/** Embedded, persistent conversation for the Voice Agent page. */
export function VoiceAgentConversation({
  voiceHotkeyLabel,
}: VoiceAgentConversationProps): React.JSX.Element {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  const phase = useVoiceAgentStore((s) => s.phase);
  const level = useVoiceAgentStore((s) => s.level);
  const question = useVoiceAgentStore((s) => s.question);
  const answer = useVoiceAgentStore((s) => s.answer);
  const contextSummary = useVoiceAgentStore((s) => s.contextSummary);
  const textOnly = useVoiceAgentStore((s) => s.textOnly);
  const lastError = useVoiceAgentStore((s) => s.lastError);
  const engineState = useVoiceAgentStore((s) => s.engineState);
  const clearError = useVoiceAgentStore((s) => s.clearError);
  const previousPhase = useRef(phase);

  const conversation = useQuery({
    queryKey: ["agent-conversation", backendUrl],
    queryFn: () => fetchConversation(backendUrl),
    refetchOnWindowFocus: true,
  });

  const busy = phase === "thinking" || phase === "speaking";
  const listening = phase === "listening";
  const statusLabel = listening
    ? "Listening"
    : phase === "thinking"
      ? "Thinking"
      : phase === "speaking"
        ? "Speaking"
        : phase === "error"
          ? "Needs attention"
          : engineState === "loading"
            ? "Loading voice"
            : engineState === "unavailable"
              ? "Voice model needed"
              : engineState === "error"
                ? "Voice unavailable"
                : engineState === "ready"
                  ? "Ready"
                  : "Voice idle";
  const statusVariant = phase === "error" || engineState === "error"
    ? "destructive"
    : busy || listening
      ? "default"
      : "secondary";

  const invalidateConversation = (): void => {
    void queryClient.invalidateQueries({ queryKey: ["agent-conversation", backendUrl] });
  };

  useEffect(() => {
    if (phase === "idle" && previousPhase.current !== "idle") {
      void queryClient.invalidateQueries({ queryKey: ["agent-conversation", backendUrl] });
    }
    previousPhase.current = phase;
  }, [backendUrl, phase, queryClient]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      block: "end",
      behavior: phase === "thinking" || phase === "speaking" ? "auto" : "smooth",
    });
  }, [phase, question, answer, conversation.data?.turns.length]);

  const ask = useMutation({
    mutationFn: (text: string) => askAgent(text, backendUrl),
    onMutate: (text) => {
      useVoiceAgentStore.setState({
        phase: "thinking",
        question: text,
        answer: "",
        level: 0,
        contextSummary: null,
        lastError: null,
        textOnly: false,
      });
    },
    onSuccess: () => {
      setDraft("");
      clearError();
    },
    onError: (error) => {
      const message = describeError(error);
      useVoiceAgentStore.setState({ phase: "error", lastError: message, level: 0 });
      notify.error("Could not send that message", message);
    },
  });

  const stop = useMutation({
    mutationFn: () => stopAgent(backendUrl),
    onSuccess: () => {
      useVoiceAgentStore.setState({ phase: "idle", level: 0 });
      invalidateConversation();
    },
    onError: (error) => notify.error("Could not stop the Voice Agent", describeError(error)),
  });

  const replay = useMutation({
    mutationFn: () => replayAgent(backendUrl),
    onError: (error) => notify.error("Could not replay the answer", describeError(error)),
  });

  const reset = useMutation({
    mutationFn: () => resetConversation(backendUrl),
    onSuccess: () => {
      invalidateConversation();
      notify.success("New conversation started");
    },
    onError: (error) => notify.error("Could not start a new conversation", describeError(error)),
  });

  const turns = conversation.data?.turns ?? [];
  const plainLiveAnswer = useMemo(() => toPlainSpeechText(answer), [answer]);
  const lastHistory = turns.at(-1);
  const liveAlreadySaved =
    lastHistory !== undefined &&
    lastHistory.question === question &&
    lastHistory.answer === answer;
  const showLiveQuestion = Boolean(question) && !liveAlreadySaved;
  const showLiveAnswer =
    !liveAlreadySaved && Boolean(answer || busy || textOnly || lastError);
  const empty =
    !conversation.isError &&
    turns.length === 0 &&
    !showLiveQuestion &&
    !showLiveAnswer &&
    !listening;

  const submit = (): void => {
    const text = draft.trim();
    if (!text || ask.isPending) return;
    ask.mutate(text);
  };

  const onKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>): void => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <section
      aria-label="Voice Agent conversation"
      className="settings-group mt-5 flex min-h-[400px] flex-col overflow-hidden"
    >
      <header className="flex flex-wrap items-center gap-3 border-b border-white/[0.065] px-5 py-4 sm:px-6">
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-medium uppercase tracking-[0.12em] text-zinc-500">
            Conversation
          </p>
          <h2 className="mt-0.5 text-[17px] font-semibold tracking-[-0.02em] text-zinc-100">
            Talk or type naturally
          </h2>
        </div>
        <Badge variant={statusVariant}>{statusLabel}</Badge>
        {turns.length > 0 && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => replay.mutate()}
            disabled={replay.isPending}
            className={cn("h-8 rounded-lg text-zinc-400 hover:text-zinc-100", FOCUS_RING)}
          >
            <RefreshCw className={cn("h-3.5 w-3.5", replay.isPending && "animate-spin")} />
            Replay last
          </Button>
        )}
        <Button
          variant="outline"
          size="sm"
          onClick={() => reset.mutate()}
          disabled={reset.isPending}
          className={cn("h-8 rounded-lg border-white/10 bg-white/[0.035]", FOCUS_RING)}
        >
          <MessageSquarePlus className="h-3.5 w-3.5" />
          New chat
        </Button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-6">
        {conversation.isError && turns.length === 0 && (
          <div
            role="alert"
            className="mx-auto flex max-w-md flex-col items-center rounded-2xl border border-[#ff6961]/20 bg-[#ff6961]/[0.06] px-5 py-6 text-center"
          >
            <AlertTriangle className="h-5 w-5 text-[#ff6961]" aria-hidden />
            <p className="mt-2 text-sm font-medium text-zinc-200">Conversation is unavailable</p>
            <p className="mt-1 text-xs text-zinc-500">{describeError(conversation.error)}</p>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void conversation.refetch()}
              className={cn("mt-3 h-8 rounded-lg", FOCUS_RING)}
            >
              Retry
            </Button>
          </div>
        )}
        {empty && (
          <div className="flex h-full min-h-[190px] flex-col items-center justify-center text-center">
            <VoiceBars mode="idle" level={0} size={34} />
            <p className="mt-4 text-sm font-medium text-zinc-200">Start a conversation</p>
            <p className="mt-1 max-w-sm text-xs leading-5 text-zinc-500">
              Hold <kbd className="rounded border border-white/10 bg-white/[0.05] px-1.5 py-0.5 font-sans text-[10px] text-zinc-300">{voiceHotkeyLabel}</kbd> to speak, or type below. Follow-up messages keep the current conversation in memory.
            </p>
          </div>
        )}

        <div className="mx-auto flex max-w-3xl flex-col gap-5">
          {turns.map((turn) => (
            <div key={turn.id} className="contents">
              <div className="flex justify-end">
                <div className="max-w-[86%] rounded-[18px] rounded-br-[6px] bg-[#0A84FF] px-4 py-2.5 text-[13px] leading-5 text-white shadow-[0_8px_24px_rgba(10,132,255,0.18)]">
                  {turn.question}
                </div>
              </div>
              <div className="flex justify-start">
                <div className="max-w-[90%]">
                  <div className="rounded-[18px] rounded-bl-[6px] border border-white/[0.07] bg-white/[0.045] px-4 py-3 text-[13px] leading-6 text-zinc-100 whitespace-pre-wrap">
                    {toPlainSpeechText(turn.answer)}
                  </div>
                  <div className="mt-1.5 flex items-center gap-2 px-1 text-[10px] text-zinc-600">
                    {turn.interrupted ? "Stopped early" : "Ground Control"}
                    <button
                      type="button"
                      onClick={() => {
                        void navigator.clipboard.writeText(turn.answer);
                        notify.success("Answer copied");
                      }}
                      className="inline-flex items-center gap-1 hover:text-zinc-300"
                    >
                      <Copy className="h-3 w-3" />
                      Copy
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ))}

          {showLiveQuestion && (
            <div className="flex justify-end">
              <div className="max-w-[86%] rounded-[18px] rounded-br-[6px] bg-[#0A84FF] px-4 py-2.5 text-[13px] leading-5 text-white">
                {question}
              </div>
            </div>
          )}

          {(listening || showLiveAnswer) && (
            <div className="flex justify-start">
              <div className="max-w-[90%]">
                {contextSummary && (
                  <div className="mb-2 inline-flex rounded-full border border-white/[0.07] bg-white/[0.035] px-2.5 py-1 text-[10px] text-zinc-500">
                    Context: {contextSummary}
                  </div>
                )}
                <div className="rounded-[18px] rounded-bl-[6px] border border-white/[0.07] bg-white/[0.045] px-4 py-3 text-[13px] leading-6 text-zinc-100 whitespace-pre-wrap">
                  {listening ? (
                    <span className="flex items-center gap-3 text-zinc-400">
                      <VoiceBars mode="recording" level={level} size={20} />
                      Listening...
                    </span>
                  ) : plainLiveAnswer ? (
                    <div>
                      <p>{plainLiveAnswer}</p>
                      {phase === "speaking" && (
                        <div className="mt-2">
                          <VoiceBars mode="speaking" level={level} size={22} />
                        </div>
                      )}
                    </div>
                  ) : phase === "thinking" ? (
                    <span className="flex items-center gap-2 text-zinc-400">
                      <LiveDots />
                      Thinking...
                    </span>
                  ) : lastError ? (
                    <span className="text-[#ff6961]">{lastError}</span>
                  ) : textOnly ? (
                    "Voice playback is unavailable, so this answer is shown as text."
                  ) : null}
                </div>
                {busy && (
                  <div className="mt-2 px-1">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => stop.mutate()}
                      disabled={stop.isPending}
                      className={cn("h-7 rounded-lg px-2 text-zinc-400", FOCUS_RING)}
                    >
                      <Square className="h-3 w-3 fill-current" />
                      Stop
                    </Button>
                  </div>
                )}
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      <footer className="border-t border-white/[0.065] bg-black/10 p-3 sm:p-4">
        <div className="mx-auto flex max-w-3xl items-end gap-2 rounded-[16px] border border-white/[0.09] bg-white/[0.045] p-2 shadow-[inset_0_1px_0_rgba(255,255,255,0.035)] focus-within:border-[#0A84FF]/60">
          <AudioLines className="mb-2 ml-1 h-4 w-4 shrink-0 text-zinc-500" aria-hidden />
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
            rows={1}
            placeholder="Message Ground Control..."
            aria-label="Message Ground Control"
            className="max-h-32 min-h-9 flex-1 resize-none bg-transparent px-1 py-2 text-[13px] leading-5 text-zinc-100 outline-none placeholder:text-zinc-600"
          />
          {busy ? (
            <Button
              size="icon"
              variant="ghost"
              onClick={() => stop.mutate()}
              disabled={stop.isPending}
              aria-label="Stop Voice Agent"
              className={cn("h-9 w-9 shrink-0 rounded-xl bg-white/[0.06]", FOCUS_RING)}
            >
              <Square className="h-3.5 w-3.5 fill-current" />
            </Button>
          ) : (
            <Button
              size="icon"
              onClick={submit}
              disabled={!draft.trim() || ask.isPending}
              aria-label="Send message"
              className={cn("h-9 w-9 shrink-0 rounded-xl", FOCUS_RING)}
            >
              {ask.isPending ? <Spinner size={14} /> : <Send className="h-4 w-4" />}
            </Button>
          )}
        </div>
        <p className="mx-auto mt-2 max-w-3xl px-2 text-[10px] text-zinc-600">
          Enter sends. Shift+Enter adds a new line. Voice answers play aloud when Kokoro is ready.
        </p>
      </footer>
    </section>
  );
}
