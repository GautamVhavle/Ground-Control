/**
 * Translation page - configure automatic output translation.
 *
 * When enabled (requires LLM), every transcription is translated into the
 * selected target language within the same LLM call as any active
 * transformation. Translation and transformation are fully independent toggles.
 */

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Brain,
  Layers,
  ChevronRight,
  Info,
  RotateCcw,
} from "lucide-react";

import { fetchSettings, patchSettings, fetchLLMStatus } from "@/services/http";
import { Switch } from "@/components/ui/switch";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { useConnectionStore } from "@/stores/connection";
import { useNavigationStore } from "@/stores/navigation";
import { notify } from "@/stores/notifications";
import type { LLMProviderStatusResponse } from "@/types/api";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";

// ---------------------------------------------------------------------------
// Supported translation target languages
// ---------------------------------------------------------------------------

interface Language {
  /** ISO 639-1 code. */
  code: string;
  /** Display name shown in the selector. */
  label: string;
  /** Native name shown alongside the display name. */
  native: string;
}

const TRANSLATION_LANGUAGES: Language[] = [
  { code: "af", label: "Afrikaans", native: "Afrikaans" },
  { code: "ar", label: "Arabic", native: "العربية" },
  { code: "zh", label: "Chinese (Simplified)", native: "中文 (简体)" },
  { code: "zh-TW", label: "Chinese (Traditional)", native: "中文 (繁體)" },
  { code: "cs", label: "Czech", native: "Čeština" },
  { code: "da", label: "Danish", native: "Dansk" },
  { code: "nl", label: "Dutch", native: "Nederlands" },
  { code: "en", label: "English", native: "English" },
  { code: "fi", label: "Finnish", native: "Suomi" },
  { code: "fr", label: "French", native: "Français" },
  { code: "de", label: "German", native: "Deutsch" },
  { code: "el", label: "Greek", native: "Ελληνικά" },
  { code: "he", label: "Hebrew", native: "עברית" },
  { code: "hi", label: "Hindi", native: "हिन्दी" },
  { code: "hu", label: "Hungarian", native: "Magyar" },
  { code: "id", label: "Indonesian", native: "Bahasa Indonesia" },
  { code: "it", label: "Italian", native: "Italiano" },
  { code: "ja", label: "Japanese", native: "日本語" },
  { code: "ko", label: "Korean", native: "한국어" },
  { code: "ms", label: "Malay", native: "Bahasa Melayu" },
  { code: "nb", label: "Norwegian", native: "Norsk" },
  { code: "pl", label: "Polish", native: "Polski" },
  { code: "pt", label: "Portuguese", native: "Português" },
  { code: "ro", label: "Romanian", native: "Română" },
  { code: "ru", label: "Russian", native: "Русский" },
  { code: "sk", label: "Slovak", native: "Slovenčina" },
  { code: "es", label: "Spanish", native: "Español" },
  { code: "sv", label: "Swedish", native: "Svenska" },
  { code: "th", label: "Thai", native: "ภาษาไทย" },
  { code: "tr", label: "Turkish", native: "Türkçe" },
  { code: "uk", label: "Ukrainian", native: "Українська" },
  { code: "vi", label: "Vietnamese", native: "Tiếng Việt" },
];

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function SettingRow({
  label,
  description,
  children,
}: {
  label: string;
  description?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-4 px-4 py-3">
      <div className="flex-1">
        <p className="text-[13px] font-medium text-foreground">{label}</p>
        {description && <p className="mt-0.5 text-[11px] text-muted-foreground">{description}</p>}
      </div>
      <div className="shrink-0">{children}</div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

/** Translation page - target language selection and enable/disable toggle. */
export function Translation() {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const navigate = useNavigationStore((s) => s.navigate);
  const queryClient = useQueryClient();

  const {
    data: settings,
    isLoading: settingsLoading,
    isError: settingsError,
    refetch: refetchSettings,
  } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
  });

  // Fetch live LLM status - is_available means the provider is initialized
  // and ready to serve requests (model loaded for local, key set for remote).
  const { data: llmStatus } = useQuery<LLMProviderStatusResponse>({
    queryKey: ["llm-status", backendUrl],
    queryFn: () => fetchLLMStatus(backendUrl),
    refetchInterval: 5000,
    retry: false,
  });

  const patchMutation = useMutation({
    mutationFn: (patch: Parameters<typeof patchSettings>[0]) => patchSettings(patch, backendUrl),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      void queryClient.invalidateQueries({ queryKey: ["llm-status"] });
    },
    onError: (err: Error) => notify.error("Failed to update translation settings", err.message),
  });

  if (settingsLoading) {
    return (
      <PageShell>
        <PageHeader title="Translation" description="Translate transcriptions into any language." />
        <div className="flex items-center gap-3 px-1 py-8">
          <Spinner size={16} />
          <p className="text-sm text-muted-foreground">Loading settings...</p>
        </div>
      </PageShell>
    );
  }

  if (settingsError || !settings) {
      return (
        <PageShell>
          <PageHeader title="Translation" description="Translate transcriptions into any language." />
          <section className="settings-group px-5 py-8 text-center" role="alert">
            <p className="text-sm font-medium text-foreground">Translation settings could not be loaded</p>
            <p className="mx-auto mt-1 max-w-sm text-xs leading-5 text-muted-foreground">
              Ground Control could not reach its settings service. Your existing configuration was not changed.
            </p>
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="mt-4 gap-1.5"
              onClick={() => void refetchSettings()}
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden />
              Try again
            </Button>
          </section>
        </PageShell>
      );
  }

  // LLM is ready when the provider reports it is available.
  const llmAvailable = llmStatus?.is_available ?? false;
  const translationEnabled = settings.llm.translation_enabled;

  return (
    <PageShell>
      <PageHeader
        title="Translation"
        description="Translate transcriptions into any language."
      />

      <section className="settings-group" aria-label="Translation settings">
        {!llmAvailable && (
          <div className="flex items-center gap-3 border-b border-white/[0.065] px-4 py-3">
            <span className="settings-icon" aria-hidden>
              <Brain className="h-4 w-4" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-[13px] font-medium">LLM not configured</p>
              <p className="text-[11px] text-zinc-500">Connect a provider to use translation.</p>
            </div>
            <Button
              size="sm"
              variant="outline"
              className="h-7 rounded-md px-2.5 text-[11px]"
              onClick={() => navigate("llms")}
            >
              Configure LLM
              <ChevronRight className="h-3 w-3" aria-hidden />
            </Button>
          </div>
        )}

        <SettingRow
          label="Enable translation"
          description="Translate every completed transcription automatically"
        >
          <Switch
            checked={translationEnabled}
            onCheckedChange={(v) => patchMutation.mutate({ llm: { translation_enabled: v } })}
            disabled={patchMutation.isPending}
            aria-label="Enable translation"
          />
        </SettingRow>

        <div className="settings-divider" />
        <SettingRow label="Target language" description="Your speech will be translated into this language">
          <Select
            value={settings.llm.translation_language}
            onValueChange={(code) => patchMutation.mutate({ llm: { translation_language: code } })}
            disabled={patchMutation.isPending}
          >
            <SelectTrigger className="h-8 w-44 rounded-lg border-white/[0.075] bg-white/[0.035] text-xs" aria-label="Target translation language">
              <SelectValue placeholder="Select a language" />
            </SelectTrigger>
            <SelectContent className="max-h-72">
              {TRANSLATION_LANGUAGES.map((lang) => (
                <SelectItem key={lang.code} value={lang.code} textValue={lang.label}>
                  <span>{lang.label}</span>
                  {lang.native !== lang.label && (
                    <span className="ml-2 text-[11px] text-zinc-500">{lang.native}</span>
                  )}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </SettingRow>

        <div className="border-t border-white/[0.065] px-4 py-3.5">
          <div className="flex items-start gap-3">
            <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-md bg-white/[0.05] text-zinc-500">
              <Info className="h-3.5 w-3.5" aria-hidden />
            </span>
            <div className="min-w-0">
              <p className="text-[11.5px] font-medium text-zinc-300">How translation works</p>
              <p className="mt-0.5 text-[11px] leading-[1.5] text-zinc-500">
                Translation uses the same LLM call as your active transformation, so there is no second request.
              </p>
            </div>
          </div>
          <div className="mt-3 flex items-start gap-3">
            <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-md bg-white/[0.05] text-zinc-500">
              <Layers className="h-3.5 w-3.5" aria-hidden />
            </span>
            <div className="min-w-0">
              <p className="text-[11.5px] font-medium text-zinc-300">Works alongside transformations</p>
              <p className="mt-0.5 text-[11px] leading-[1.5] text-zinc-500">
                The active tone is applied first, then translated. Manage{" "}
                <button
                  onClick={() => navigate("modes")}
                  className="rounded text-[#64b5ff] hover:underline focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-accent"
                >
                  Transformations
                </button>.
              </p>
            </div>
          </div>
        </div>
      </section>
    </PageShell>
  );
}

