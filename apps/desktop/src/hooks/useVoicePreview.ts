/**
 * Hook that speaks a short Voice Agent voice sample, with the "engine still loading" path.
 */

import { useMutation } from "@tanstack/react-query";

import { describeError } from "@/components/voice-agent/agentFormat";
import { previewVoice, startVoiceEngine } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";
import { HttpError } from "@/types/api";

interface PreviewVariables {
  voice: string;
  speed: number;
}

/** Result of {@link useVoicePreview}. */
export interface VoicePreviewControls {
  /** Speak a sample of `voice` at `speed`. Errors are surfaced as notifications. */
  preview: (voice: string, speed: number) => void;
  /** Voice id whose preview request is in flight, else null. */
  pendingVoice: string | null;
}

/**
 * Preview Voice Agent voices.
 *
 * A 409 means the voice engine is still loading: the user is told so and the engine
 * is asked to start, so a second click a few seconds later works.
 *
 * @returns Preview trigger and the voice currently being previewed.
 */
export function useVoicePreview(): VoicePreviewControls {
  const backendUrl = useConnectionStore((s) => s.backendUrl);

  const mutation = useMutation({
    mutationFn: ({ voice, speed }: PreviewVariables) => previewVoice(voice, speed, backendUrl),
    onError: (error) => {
      if (error instanceof HttpError && error.status === 412) {
        notify.error("Voice model not installed", error.message);
        return;
      }
      if (error instanceof HttpError && error.status === 409) {
        notify.error(
          "Voice is still loading",
          "The voice engine is warming up. Try the preview again in a few seconds.",
        );
        startVoiceEngine(backendUrl).catch((startError: unknown) => {
          notify.error("Couldn't start the voice engine", describeError(startError));
        });
        return;
      }
      notify.error("Couldn't preview voice", describeError(error));
    },
  });

  return {
    preview: (voice, speed) => mutation.mutate({ voice, speed }),
    pendingVoice: mutation.isPending ? mutation.variables.voice : null,
  };
}
