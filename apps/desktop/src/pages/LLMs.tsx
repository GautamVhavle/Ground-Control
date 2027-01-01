/** AI Provider - connect a hosted API, OpenCode Go, or a local model server. */

import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  Cpu,
  ExternalLink,
  Eye,
  EyeOff,
  PlugZap,
  RefreshCw,
  Save,
  Wand2,
  XCircle,
} from "lucide-react";

import { mergeWithBuiltinModes } from "@/constants/builtin-modes";
import {
  DEFAULT_PROVIDER_PRESET,
  PROVIDER_PRESETS,
  type ProviderPreset,
  providerPresetFor,
} from "@/constants/providerPresets";
import { llmStatusRefetchInterval } from "@/lib/llmStatus";
import {
  fetchLLMModes,
  fetchLLMStatus,
  fetchProviderModels,
  fetchSettings,
  generateLLM,
  initializeLLM,
  patchSettings,
  toggleLLM,
} from "@/services/http";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";
import { LocalPolishSelector } from "@/components/llm/LocalPolishSelector";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { useConnectionStore } from "@/stores/connection";
import { notify } from "@/stores/notifications";

const inputClass = "h-9 rounded-lg border-white/[0.075] bg-white/[0.035] text-xs";

function FieldRow({
  label,
  description,
  children,
}: {
  label: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-[11.5px] font-medium text-zinc-300">{label}</label>
      {description && <p className="text-[10.5px] leading-[1.4] text-zinc-500">{description}</p>}
      {children}
    </div>
  );
}

function SensitiveInput({
  value,
  onChange,
  placeholder,
  ariaLabel,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  ariaLabel: string;
}): React.JSX.Element {
  const [isVisible, setIsVisible] = useState(false);
  return (
    <div className="relative">
      <Input
        type={isVisible ? "text" : "password"}
        value={value}
        onChange={(event) => onChange(event.currentTarget.value)}
        placeholder={placeholder}
        aria-label={ariaLabel}
        autoComplete="off"
        className={cn(inputClass, "pr-10")}
      />
      <button
        type="button"
        onClick={() => setIsVisible((visible) => !visible)}
        aria-label={
          isVisible ? `Hide ${ariaLabel.toLowerCase()}` : `Show ${ariaLabel.toLowerCase()}`
        }
        title={isVisible ? "Hide value" : "Show value"}
        className="absolute right-1 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-md text-zinc-500 hover:text-zinc-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        {isVisible ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
      </button>
    </div>
  );
}

function ProviderLogo({
  preset,
  className,
}: {
  preset: ProviderPreset;
  className?: string;
}): React.JSX.Element {
  if (!preset.logo) return <Cpu className={cn("h-6 w-6", className)} aria-hidden />;
  return (
    <img
      src={preset.logo}
      alt=""
      draggable={false}
      className={cn("h-6 w-6 object-contain", className)}
    />
  );
}

export function LLMs(): React.JSX.Element {
  const backendUrl = useConnectionStore((state) => state.backendUrl);
  const queryClient = useQueryClient();
  const [testInput, setTestInput] = useState("");
  const [testInstruction, setTestInstruction] = useState("");
  const [testResult, setTestResult] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const [selectedKey, setSelectedKey] = useState("ollama");
  const [azureEndpoint, setAzureEndpoint] = useState("");
  const [azureDeployment, setAzureDeployment] = useState("");
  const [azureApiVersion, setAzureApiVersion] = useState("2024-12-01-preview");
  const [apiBaseUrl, setApiBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [apiModelName, setApiModelName] = useState("");
  const [localGgufPath, setLocalGgufPath] = useState("");

  const preset =
    PROVIDER_PRESETS.find((item) => item.key === selectedKey) ?? DEFAULT_PROVIDER_PRESET;
  const { data: llmStatus, isLoading: statusLoading } = useQuery({
    queryKey: ["llm-status", backendUrl],
    queryFn: () => fetchLLMStatus(backendUrl),
    refetchInterval: (query) => llmStatusRefetchInterval(query.state.data),
  });
  const { data: modesData, isLoading: modesLoading } = useQuery({
    queryKey: ["llm-modes", backendUrl],
    queryFn: () => fetchLLMModes(backendUrl),
    refetchInterval: 0,
  });
  const { data: settings, isLoading: settingsLoading } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
  });

  useEffect(() => {
    if (!settings) return;
    const llm = settings.llm;
    const matched = providerPresetFor(null, llm.provider || "ollama", llm.api_base_url);
    setSelectedKey(matched.key);
    setAzureEndpoint(llm.azure_endpoint ?? "");
    setAzureDeployment(llm.azure_deployment_name ?? "");
    setAzureApiVersion(llm.azure_api_version || "2024-12-01-preview");
    setApiBaseUrl(llm.api_base_url || matched.baseUrl);
    setApiKey(llm.api_key ?? "");
    setApiModelName(llm.api_model_name ?? "");
    setLocalGgufPath(llm.provider === "llama_cpp" ? (llm.active_model_id ?? "") : "");
  }, [settings]);

  const toggleMutation = useMutation({
    mutationFn: (enabled: boolean) => toggleLLM(enabled, backendUrl),
    onSuccess: (data) => {
      void queryClient.invalidateQueries({ queryKey: ["llm-status"] });
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      notify.success(data.llm_enabled ? "AI provider enabled" : "AI provider disabled");
    },
    onError: (error: Error) => notify.error("Failed to toggle AI provider", error.message),
  });

  const credentialsMutation = useMutation({
    mutationFn: async () => {
      const trimmedKey = apiKey.trim();
      const trimmedModel = apiModelName.trim();
      const needsApiKey = !preset.local && preset.backendProvider !== "llama_cpp";
      if (needsApiKey && !trimmedKey) {
        throw new Error(`Enter your ${preset.name} API key before saving credentials.`);
      }
      if (preset.backendProvider === "opencode_go" && !trimmedModel) {
        throw new Error("Fetch the OpenCode Go models and choose one before saving credentials.");
      }
      const patch =
        preset.backendProvider === "azure_openai"
          ? {
              llm: {
                provider: preset.backendProvider,
                azure_endpoint: azureEndpoint.trim() || null,
                api_key: trimmedKey || null,
                azure_deployment_name: azureDeployment.trim() || null,
                api_model_name: trimmedModel || null,
                azure_api_version: azureApiVersion || "2024-12-01-preview",
              },
            }
          : preset.backendProvider === "llama_cpp"
            ? {
                llm: {
                  provider: preset.backendProvider,
                  active_model_id: localGgufPath.trim() || null,
                },
              }
            : {
                llm: {
                  provider: preset.backendProvider,
                  api_base_url:
                    (preset.requiresUrl === false
                      ? preset.baseUrl
                      : apiBaseUrl || preset.baseUrl
                    ).trim() || null,
                  api_key: preset.local ? null : trimmedKey || null,
                  api_model_name: trimmedModel || null,
                },
              };
      const saved = await patchSettings(patch, backendUrl);
      try {
        const connection = await initializeLLM(backendUrl);
        return { saved, connection, connectionError: null };
      } catch (error) {
        return {
          saved,
          connection: null,
          connectionError: error instanceof Error ? error.message : String(error),
        };
      }
    },
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      void queryClient.invalidateQueries({ queryKey: ["llm-status"] });
      if (result.connection?.is_available) {
        notify.success("Provider connected", `${preset.name} is ready to use`);
      } else {
        notify.error(
          "Credentials saved, but connection failed",
          result.connectionError ?? "Check the API key, model and endpoint.",
        );
      }
    },
    onError: (error: Error) => notify.error("Failed to save credentials", error.message),
  });

  const initMutation = useMutation({
    mutationFn: () => initializeLLM(backendUrl),
    onSuccess: (data) => {
      void queryClient.invalidateQueries({ queryKey: ["llm-status"] });
      if (data.is_available) notify.success("AI provider connected");
      else notify.error("Connection failed", "Check your credentials and endpoint");
    },
    onError: (error: Error) => notify.error("Connection failed", error.message),
  });

  const providerModelsMutation = useMutation({
    mutationFn: () => {
      const trimmedKey = apiKey.trim();
      if (!preset.local && !trimmedKey) {
        throw new Error(`Enter your ${preset.name} API key before fetching models.`);
      }
      return fetchProviderModels(
        {
          provider_id: preset.backendProvider,
          api_base_url:
            (preset.requiresUrl === false ? preset.baseUrl : apiBaseUrl || preset.baseUrl) || null,
          api_key: preset.local ? null : trimmedKey || null,
        },
        backendUrl,
      );
    },
    onSuccess: (data) => {
      if (data.models.length === 0) notify.info("No chat models were returned by this provider");
      else {
        notify.success(
          `${data.models.length} models available`,
          "Choose a model, then save credentials to connect.",
        );
      }
    },
    onError: (error: Error) => notify.error("Could not fetch models", error.message),
  });

  const generateMutation = useMutation({
    mutationFn: () => {
      const allModes = mergeWithBuiltinModes(modesData?.modes, modesData?.active_mode_id);
      const active = allModes.find((mode) => mode.is_active);
      let fullPrompt: string;
      if (active?.id === "ask_ai") {
        fullPrompt = active.prompt_template
          .replace("{text}", testInput)
          .replace("{instruction}", testInstruction);
      } else if (active) {
        fullPrompt = active.prompt_template.replace("{text}", testInput);
      } else {
        fullPrompt = testInput;
      }
      return generateLLM({ prompt: fullPrompt }, backendUrl);
    },
    onSuccess: (data) => setTestResult(data.text),
    onError: (error: Error) => notify.error("Generation failed", error.message),
  });

  function selectPreset(next: ProviderPreset): void {
    setSelectedKey(next.key);
    if (next.backendProvider !== "azure_openai") {
      setApiBaseUrl(next.baseUrl);
      setApiModelName("");
      setApiKey("");
    }
    providerModelsMutation.reset();
  }

  const handleCopyResult = (): void => {
    if (!testResult) return;
    void navigator.clipboard.writeText(testResult).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };

  const isLoading = statusLoading || settingsLoading || modesLoading;
  const isAvailable = llmStatus?.is_available ?? false;
  const isEnabled = llmStatus?.llm_enabled ?? false;
  const mergedModes = mergeWithBuiltinModes(modesData?.modes, modesData?.active_mode_id);
  const activeMode = mergedModes.find((mode) => mode.is_active);
  const isAskAI = activeMode?.id === "ask_ai";
  const fetchedModels = providerModelsMutation.data?.models ?? [];
  const fixedBaseUrl =
    preset.backendProvider === "opencode_go" || preset.backendProvider === "anthropic";

  return (
    <PageShell>
      <PageHeader
        title="AI Provider"
        description="Choose the local LLM used for polishing, then optionally connect a cloud or local provider for Ask AI, Voice Agent and translation."
      />
      <LocalPolishSelector backendUrl={backendUrl} />
      {preset.local && (
        <div
          role="note"
          className="flex items-start gap-2.5 rounded-xl border border-amber-400/15 bg-amber-400/[0.055] px-3.5 py-3 text-xs leading-5 text-amber-100/80"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden />
          <p>
            <strong className="font-semibold text-amber-100">
              Local models are best for polishing.
            </strong>{" "}
            Ask AI and Voice Agent will ask you to confirm every time because local models can be
            less accurate on complex questions. Use a cloud provider for higher-quality answers.
          </p>
        </div>
      )}

      {isLoading ? (
        <div className="flex items-center gap-3 py-10 text-sm text-muted-foreground">
          <Spinner size={16} />
          Loading...
        </div>
      ) : (
        <>
          <section className="settings-group" aria-label="AI provider settings">
            <div className="settings-row">
              <span
                className="settings-icon"
                data-tone={isAvailable ? "accent" : undefined}
                aria-hidden
              >
                <PlugZap className="h-[15px] w-[15px]" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="settings-title">Enable cloud or server AI</p>
                <p className="settings-description">
                  {isAvailable
                    ? "Runs Ask AI, Voice Agent, translation and transformation modes."
                    : "Save credentials and test the connection before enabling."}
                </p>
              </div>
              <span
                className={cn(
                  "inline-flex items-center gap-1 rounded-full px-2 py-1 text-[10px] font-medium",
                  isAvailable
                    ? "bg-[#30D158]/[0.11] text-[#30D158]"
                    : "bg-white/[0.055] text-zinc-400",
                )}
              >
                {isAvailable ? (
                  <CheckCircle2 className="h-3 w-3" aria-hidden />
                ) : (
                  <XCircle className="h-3 w-3" aria-hidden />
                )}
                {isAvailable ? "Connected" : "Not connected"}
              </span>
              <Switch
                checked={isEnabled}
                onCheckedChange={(checked) => toggleMutation.mutate(checked)}
                disabled={toggleMutation.isPending || (!isAvailable && !isEnabled)}
                aria-label="Enable LLM correction"
              />
            </div>
            {activeMode && (
              <>
                <div className="settings-divider" />
                <div className="flex items-center gap-3 px-4 py-3">
                  <span className="text-[11px] text-zinc-500">Shortcut mode</span>
                  <span className="text-[12px] font-medium text-zinc-200">{activeMode.name}</span>
                  {isAskAI && (
                    <span className="rounded bg-[#0A84FF]/[0.12] px-1.5 py-0.5 text-[9px] font-medium text-[#64b5ff]">
                      Ask AI
                    </span>
                  )}
                </div>
              </>
            )}
          </section>

          <section aria-labelledby="provider-picker-heading">
            <div className="mb-2 flex items-baseline justify-between px-1">
              <h2 id="provider-picker-heading" className="section-label !mb-0">
                PROVIDERS
              </h2>
              <span className="text-[10.5px] text-zinc-500">Official endpoints and logos</span>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
              {PROVIDER_PRESETS.map((item) => {
                const active = item.key === selectedKey;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => selectPreset(item)}
                    aria-pressed={active}
                    className={cn(
                      "group flex min-h-[64px] items-center gap-3 rounded-[12px] border px-3 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                      active
                        ? "border-[#0A84FF]/45 bg-[#0A84FF]/[0.12]"
                        : "border-white/[0.07] bg-white/[0.03] hover:border-white/[0.14] hover:bg-white/[0.055]",
                    )}
                  >
                    <span
                      className={cn(
                        "flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] border",
                        active
                          ? "border-[#0A84FF]/25 bg-[#0A84FF]/10"
                          : "border-white/[0.06] bg-black/15",
                      )}
                    >
                      <ProviderLogo preset={item} className="h-[21px] w-[21px]" />
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate text-[11.5px] font-medium text-zinc-200">
                        {item.name}
                      </span>
                      <span className="block truncate text-[9.5px] text-zinc-500">
                        {item.local
                          ? "Local server"
                          : item.key === "opencode-go"
                            ? "Subscription"
                            : "API key"}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
            {providerModelsMutation.isError && (
              <p className="mt-1.5 px-1 text-[10.5px] text-zinc-500">
                The live model list is unavailable. You can still enter a model ID manually.
              </p>
            )}
          </section>

          <section className="settings-group" aria-label={`${preset.name} settings`}>
            <div className="flex items-start gap-3 border-b border-white/[0.065] px-4 py-4">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[11px] border border-white/[0.08] bg-white/[0.035]">
                <ProviderLogo preset={preset} />
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-[13px] font-semibold text-zinc-100">{preset.name}</p>
                <p className="mt-0.5 text-[11px] leading-[1.45] text-zinc-500">
                  {preset.description}
                </p>
              </div>
              {preset.apiKeyUrl && (
                <a
                  href={preset.apiKeyUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-1 text-[10.5px] font-medium text-[#64b5ff] hover:bg-[#0A84FF]/10"
                >
                  {preset.backendProvider === "opencode_go" ? "Get Go key" : "Get API key"}
                  <ExternalLink className="h-3 w-3" aria-hidden />
                </a>
              )}
            </div>

            <div className="grid gap-4 px-4 py-4">
              {preset.backendProvider === "azure_openai" && (
                <>
                  <FieldRow label="Endpoint" description="Your Azure OpenAI resource endpoint URL">
                    <Input
                      type="url"
                      value={azureEndpoint}
                      onChange={(event) => setAzureEndpoint(event.currentTarget.value)}
                      placeholder="https://my-resource.openai.azure.com/"
                      aria-label="Azure endpoint"
                      className={inputClass}
                    />
                  </FieldRow>
                  <FieldRow label="API key">
                    <SensitiveInput
                      value={apiKey}
                      onChange={setApiKey}
                      placeholder="Azure API key"
                      ariaLabel="Azure API key"
                    />
                  </FieldRow>
                  <div className="grid grid-cols-2 gap-3">
                    <FieldRow label="Deployment name" description="Your Azure deployment">
                      <Input
                        value={azureDeployment}
                        onChange={(event) => setAzureDeployment(event.currentTarget.value)}
                        placeholder="gpt-4o"
                        aria-label="Azure deployment name"
                        className={inputClass}
                      />
                    </FieldRow>
                    <FieldRow label="Model name" description="Optional display name">
                      <Input
                        value={apiModelName}
                        onChange={(event) => setApiModelName(event.currentTarget.value)}
                        placeholder="gpt-4o"
                        aria-label="Azure model name"
                        className={inputClass}
                      />
                    </FieldRow>
                  </div>
                  <FieldRow label="API version">
                    <Input
                      value={azureApiVersion}
                      onChange={(event) => setAzureApiVersion(event.currentTarget.value)}
                      placeholder="2024-12-01-preview"
                      aria-label="Azure API version"
                      className={inputClass}
                    />
                  </FieldRow>
                </>
              )}

              {preset.backendProvider === "llama_cpp" && (
                <FieldRow
                  label="GGUF model path"
                  description="Absolute path to a local GGUF file. It is linked in place and never copied."
                >
                  <Input
                    value={localGgufPath}
                    onChange={(event) => setLocalGgufPath(event.currentTarget.value)}
                    placeholder="/Users/you/Models/model.gguf"
                    aria-label="GGUF model path"
                    className={inputClass}
                  />
                </FieldRow>
              )}

              {preset.backendProvider !== "azure_openai" &&
                preset.backendProvider !== "llama_cpp" && (
                  <>
                    {!preset.local && (
                      <FieldRow
                        label={`${preset.name} API key`}
                        description={
                          preset.backendProvider === "opencode_go"
                            ? "Use a personal or service-account Go key from OpenCode Console. The public model list does not verify the key."
                            : "Stored locally on this Mac and never included in diagnostics."
                        }
                      >
                        <SensitiveInput
                          value={apiKey}
                          onChange={setApiKey}
                          placeholder={
                            preset.backendProvider === "opencode_go"
                              ? "OpenCode Go API key"
                              : "API key"
                          }
                          ariaLabel={`${preset.name} API key`}
                        />
                      </FieldRow>
                    )}
                    {preset.baseUrl !== "" && (
                      <FieldRow
                        label="Base URL"
                        description={
                          fixedBaseUrl
                            ? "Official endpoint for this provider."
                            : "Use the verified endpoint or replace it for a compatible proxy."
                        }
                      >
                        <Input
                          type="url"
                          value={apiBaseUrl || preset.baseUrl}
                          onChange={(event) => setApiBaseUrl(event.currentTarget.value)}
                          readOnly={fixedBaseUrl}
                          aria-label="API base URL"
                          className={cn(inputClass, fixedBaseUrl && "cursor-default text-zinc-400")}
                        />
                      </FieldRow>
                    )}
                    <FieldRow
                      label="Model"
                      description={
                        preset.backendProvider === "opencode_go"
                          ? "Fetch the live catalog with your Go key, choose a model, then save credentials to connect."
                          : "Fetch the live list or type an exact model ID."
                      }
                    >
                      <div className="flex gap-2">
                        <Input
                          value={apiModelName}
                          onChange={(event) => setApiModelName(event.currentTarget.value)}
                          placeholder={
                            preset.backendProvider === "opencode_go"
                              ? "Select an OpenCode Go model"
                              : "Model ID"
                          }
                          aria-label="Model name"
                          className={cn(inputClass, "flex-1")}
                        />
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => providerModelsMutation.mutate()}
                          disabled={
                            providerModelsMutation.isPending ||
                            (preset.baseUrl === "" && !apiBaseUrl)
                          }
                          className="h-9 shrink-0 rounded-lg px-3 text-xs"
                        >
                          {providerModelsMutation.isPending ? (
                            <Spinner size={12} aria-hidden />
                          ) : (
                            <RefreshCw className="h-3.5 w-3.5" aria-hidden />
                          )}
                          Fetch models
                        </Button>
                      </div>
                      {fetchedModels.length > 0 && (
                        <select
                          aria-label="Available models"
                          value={
                            fetchedModels.some((model) => model.id === apiModelName)
                              ? apiModelName
                              : ""
                          }
                          onChange={(event) => setApiModelName(event.currentTarget.value)}
                          className="mt-1 h-9 w-full rounded-lg border border-white/[0.075] bg-[#17171b] px-2.5 text-xs text-zinc-200 outline-none focus:ring-2 focus:ring-accent"
                        >
                          <option value="">Choose from {fetchedModels.length} live models</option>
                          {fetchedModels.map((model) => (
                            <option key={model.id} value={model.id}>
                              {model.name}
                            </option>
                          ))}
                        </select>
                      )}
                    </FieldRow>
                  </>
                )}
            </div>

            <div className="flex flex-wrap items-center gap-2 border-t border-white/[0.065] bg-black/[0.045] px-4 py-3.5">
              <Button
                onClick={() => credentialsMutation.mutate()}
                disabled={credentialsMutation.isPending}
                className="h-8 rounded-lg px-3 text-xs"
              >
                {credentialsMutation.isPending ? (
                  <Spinner size={13} aria-hidden />
                ) : (
                  <Save className="h-3.5 w-3.5" aria-hidden />
                )}
                Save credentials
              </Button>
              <Button
                variant="outline"
                onClick={() => initMutation.mutate()}
                disabled={initMutation.isPending}
                className="h-8 rounded-lg px-3 text-xs"
              >
                {initMutation.isPending ? (
                  <Spinner size={13} aria-hidden />
                ) : (
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden />
                )}
                Test connection
              </Button>
              <span className="ml-auto text-[10px] text-zinc-600">
                Save new credentials before testing.
              </span>
            </div>
          </section>

          <details className="settings-group group">
            <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-3 [&::-webkit-details-marker]:hidden">
              <span className="settings-icon" aria-hidden>
                <Wand2 className="h-[15px] w-[15px]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="settings-title block">Test active mode</span>
                <span className="settings-description block">
                  Preview {activeMode?.name ?? "the current mode"} without recording
                </span>
              </span>
              <span className="text-[10px] text-zinc-500 transition-transform group-open:rotate-180">
                ⌄
              </span>
            </summary>
            <div className="grid gap-4 border-t border-white/[0.065] px-4 py-4">
              <FieldRow
                label={isAskAI ? "Context (optional)" : "Raw transcription"}
                description={
                  isAskAI
                    ? "In real use, this comes from your clipboard"
                    : "Paste speech-to-text output here"
                }
              >
                <Textarea
                  value={testInput}
                  onChange={(event) => setTestInput(event.currentTarget.value)}
                  rows={3}
                  placeholder={
                    isAskAI
                      ? "Paste reference text or code..."
                      : "e.g. the meeting is on thursday sorry friday at three o'clock"
                  }
                  aria-label={isAskAI ? "Context input for Ask AI" : "Raw transcription input"}
                  className="min-h-20 rounded-lg border-white/[0.075] bg-white/[0.035] text-xs"
                />
              </FieldRow>
              {isAskAI && (
                <FieldRow label="Voice question" description="What you would ask out loud">
                  <Textarea
                    value={testInstruction}
                    onChange={(event) => setTestInstruction(event.currentTarget.value)}
                    rows={2}
                    placeholder="e.g. Summarise this in three points"
                    aria-label="Voice question for Ask AI mode"
                    className="min-h-16 rounded-lg border-white/[0.075] bg-white/[0.035] text-xs"
                  />
                </FieldRow>
              )}
              <div className="flex items-center gap-3">
                <Button
                  onClick={() => generateMutation.mutate()}
                  disabled={
                    (isAskAI ? !testInstruction.trim() : !testInput.trim()) ||
                    generateMutation.isPending ||
                    !isEnabled
                  }
                  className="h-8 rounded-lg px-3 text-xs"
                >
                  {generateMutation.isPending ? (
                    <Spinner size={13} aria-hidden />
                  ) : (
                    <Wand2 className="h-3.5 w-3.5" aria-hidden />
                  )}
                  Run{isAskAI ? " Ask AI" : " correction"}
                </Button>
                {!isEnabled && (
                  <span className="text-[10.5px] text-zinc-500">
                    Enable the provider above to run a test.
                  </span>
                )}
              </div>
              {testResult !== null && (
                <div>
                  <div className="mb-1.5 flex items-center justify-between">
                    <span className="text-[10.5px] font-medium text-zinc-400">Output</span>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-6 gap-1 rounded-md px-2 text-[10px]"
                      onClick={handleCopyResult}
                      aria-label="Copy output"
                    >
                      {copied ? (
                        <CheckCircle2 className="h-3 w-3 text-[#30D158]" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                      {copied ? "Copied" : "Copy"}
                    </Button>
                  </div>
                  <div className="whitespace-pre-wrap rounded-lg bg-black/20 px-3 py-2.5 text-xs leading-5 text-zinc-200">
                    {testResult}
                  </div>
                </div>
              )}
            </div>
          </details>
        </>
      )}
    </PageShell>
  );
}
