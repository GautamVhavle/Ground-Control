import type { EngineInfoResponse, ModelInfoResponse } from "@/types/api";
import { getLanguageName } from "@/lib/languages";

export type ModelTask = "speech" | "polish" | "ai" | "voice";
export type HardwareFilter = "all" | "metal" | "cuda" | "cpu-only";
export type ModelStatusFilter = "all" | "installed" | "compatible";
export type ModelSort = "recommended" | "smallest" | "name";

export const SPEECH_ENGINE_IDS = ["phonon", "tinyasr", "whisper"] as const;

export const TASK_ORDER: readonly ModelTask[] = ["speech", "polish", "ai", "voice"];

export const TASK_LABELS: Readonly<Record<ModelTask, string>> = {
  speech: "Speech",
  polish: "Polish",
  ai: "Local AI",
  voice: "Voice",
};

export const PROVIDER_ORDER: readonly string[] = [
  "Fermion Research",
  "Telegram",
  "OpenAI Whisper",
  "Qwen",
  "llama.cpp",
  "Kokoro",
  "Imported",
];

const PROVIDER_BY_ENGINE: Readonly<Record<string, string>> = {
  phonon: "Fermion Research",
  tinyasr: "Telegram",
  whisper: "OpenAI Whisper",
  correction: "Qwen",
  llama_cpp: "llama.cpp",
  voice: "Kokoro",
};

const ACCELERATORS_BY_ENGINE: Readonly<Record<string, readonly string[]>> = {
  phonon: ["Metal", "CPU"],
  tinyasr: ["CPU"],
  whisper: ["CPU", "CUDA"],
  correction: ["Metal", "CPU"],
  llama_cpp: ["CPU"],
  voice: ["CPU"],
};

const FEATURED_TINYASR_IDS: readonly string[] = [
  "tinyasr-en-ru-uk",
  "tinyasr-en-es-it-pt",
  "tinyasr-fr-de",
  "tinyasr-hi-mr-ur",
  "tinyasr-zh",
  "tinyasr-ar",
];

export interface ModelFilters {
  task: ModelTask;
  search: string;
  engine: string;
  provider: string;
  language: string;
  hardware: HardwareFilter;
  status: ModelStatusFilter;
  sort: ModelSort;
}

export interface ProviderGroup {
  provider: string;
  models: ModelInfoResponse[];
}

export function taskForModel(model: ModelInfoResponse): ModelTask | null {
  if (model.engine === "correction") return "polish";
  if (model.engine === "llama_cpp") return "ai";
  if (model.engine === "voice") return "voice";
  if ((SPEECH_ENGINE_IDS as readonly string[]).includes(model.engine)) return "speech";
  return null;
}

export function isSpeechModel(model: ModelInfoResponse): boolean {
  return (SPEECH_ENGINE_IDS as readonly string[]).includes(model.engine);
}

export function modelProvider(model: ModelInfoResponse): string {
  if (model.provider) return model.provider;
  if (model.tags.includes("imported")) return "Imported";
  return PROVIDER_BY_ENGINE[model.engine] ?? "Local";
}

export function engineAccelerators(
  model: ModelInfoResponse,
  engines: readonly EngineInfoResponse[],
): readonly string[] {
  return (
    engines.find((engine) => engine.id === model.engine)?.accelerators ??
    ACCELERATORS_BY_ENGINE[model.engine] ??
    []
  );
}

export function engineSupportsHardware(
  model: ModelInfoResponse,
  engines: readonly EngineInfoResponse[],
  hardware: HardwareFilter,
): boolean {
  if (hardware === "all") return true;
  const accelerators = engineAccelerators(model, engines);
  if (hardware === "metal") return accelerators.includes("Metal");
  if (hardware === "cuda") return accelerators.includes("CUDA");
  return accelerators.length === 1 && accelerators[0] === "CPU";
}

export function taskCounts(models: readonly ModelInfoResponse[]): Record<ModelTask, number> {
  const counts: Record<ModelTask, number> = { speech: 0, polish: 0, ai: 0, voice: 0 };
  for (const model of models) {
    const task = taskForModel(model);
    if (task) counts[task] += 1;
  }
  return counts;
}

export function baseLanguageCode(code: string): string {
  const normalized = code.replaceAll("_", "-").toLowerCase();
  if (normalized.startsWith("no-")) return "no";
  return normalized.split("-")[0] ?? normalized;
}

export function languageFamiliesForModels(
  models: readonly ModelInfoResponse[],
): Array<{ code: string; label: string }> {
  const codes = new Set<string>();
  for (const model of models) {
    for (const code of model.languages ?? []) codes.add(baseLanguageCode(code));
  }
  return [...codes]
    .map((code) => ({ code, label: getLanguageName(code) }))
    .sort((a, b) => a.label.localeCompare(b.label));
}

export function languageNamesForModel(model: ModelInfoResponse): string[] {
  const seen = new Set<string>();
  const names: string[] = [];
  for (const code of model.languages ?? []) {
    const name = getLanguageName(code);
    if (!seen.has(name)) {
      seen.add(name);
      names.push(name);
    }
  }
  return names;
}

export function formatLanguageSummary(model: ModelInfoResponse): string | null {
  const languages = model.languages ?? [];
  if (languages.length === 0) return null;
  const familyCodes = [...new Set(languages.map(baseLanguageCode))];
  const familyNames = familyCodes.map((code) => getLanguageName(code));
  if (familyNames.length === 1) {
    const name = familyNames[0] ?? "";
    return languages.length > 1 ? `${name} · ${languages.length} variants` : name;
  }
  const shown = familyNames.slice(0, 2).join(", ");
  const remaining = familyNames.length - 2;
  const variants = languages.length > familyNames.length ? ` · ${languages.length} variants` : "";
  return remaining > 0 ? `${shown} +${remaining}${variants}` : `${shown}${variants}`;
}

function searchableText(model: ModelInfoResponse, engines: readonly EngineInfoResponse[]): string {
  const engine = engines.find((item) => item.id === model.engine);
  const languageNames = (model.languages ?? []).flatMap((code) => [code, getLanguageName(code)]);
  return [
    model.name,
    model.description,
    model.id,
    model.engine,
    modelProvider(model),
    engine?.name ?? "",
    engine?.provider ?? "",
    ...model.tags,
    ...languageNames,
  ]
    .join(" ")
    .toLowerCase();
}

export function filterAndSortModels(
  models: readonly ModelInfoResponse[],
  engines: readonly EngineInfoResponse[],
  filters: ModelFilters,
): ModelInfoResponse[] {
  const query = filters.search.trim().toLowerCase();
  const filtered = models.filter((model) => {
    if (taskForModel(model) !== filters.task) return false;
    if (filters.engine !== "all" && model.engine !== filters.engine) return false;
    if (filters.provider !== "all" && modelProvider(model) !== filters.provider) return false;
    if (filters.language !== "all") {
      const languages = model.languages ?? [];
      if (!languages.some((code) => baseLanguageCode(code) === filters.language)) return false;
    }
    if (!engineSupportsHardware(model, engines, filters.hardware)) return false;
    if (filters.status === "installed" && !model.is_installed) return false;
    if (filters.status === "compatible" && model.compatibility?.level === "unsupported") {
      return false;
    }
    if (query && !searchableText(model, engines).includes(query)) return false;
    return true;
  });

  return filtered.sort((a, b) => {
    if (filters.sort === "smallest") {
      return a.size_bytes - b.size_bytes || a.name.localeCompare(b.name);
    }
    if (filters.sort === "name") return a.name.localeCompare(b.name);
    const defaultDelta = Number(b.is_default) - Number(a.is_default);
    if (defaultDelta !== 0) return defaultDelta;
    const recommendedDelta =
      Number(b.tags.includes("recommended")) - Number(a.tags.includes("recommended"));
    if (recommendedDelta !== 0) return recommendedDelta;
    const installedDelta = Number(b.is_installed) - Number(a.is_installed);
    if (installedDelta !== 0) return installedDelta;
    return a.name.localeCompare(b.name);
  });
}

export function groupModelsByProvider(models: readonly ModelInfoResponse[]): ProviderGroup[] {
  const groups = new Map<string, ModelInfoResponse[]>();
  for (const model of models) {
    const provider = modelProvider(model);
    const group = groups.get(provider) ?? [];
    group.push(model);
    groups.set(provider, group);
  }
  const rank = (provider: string): number => {
    const index = PROVIDER_ORDER.indexOf(provider);
    return index === -1 ? PROVIDER_ORDER.length : index;
  };
  return [...groups.entries()]
    .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
    .map(([provider, items]) => ({ provider, models: items }));
}

export function featuredTinyAsrPacks(models: readonly ModelInfoResponse[]): ModelInfoResponse[] {
  const byId = new Map(models.map((model) => [model.id, model]));
  const featured = FEATURED_TINYASR_IDS.flatMap((id) => {
    const model = byId.get(id);
    return model ? [model] : [];
  });
  const featuredIds = new Set(featured.map((model) => model.id));
  return [...featured, ...models.filter((model) => !featuredIds.has(model.id))];
}

export function selectedLanguageSupported(
  model: ModelInfoResponse,
  selectedLanguage: string | null | undefined,
): boolean {
  if (!selectedLanguage || selectedLanguage === "auto") return true;
  if (!model.languages || model.languages.length === 0) return true;
  const want = selectedLanguage.toLowerCase();
  return model.languages.some((code) => {
    const normalized = code.toLowerCase();
    return normalized === want || baseLanguageCode(normalized) === baseLanguageCode(want);
  });
}
