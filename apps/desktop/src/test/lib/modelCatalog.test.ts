import { describe, expect, it } from "vitest";

import {
  baseLanguageCode,
  featuredTinyAsrPacks,
  filterAndSortModels,
  formatLanguageSummary,
  groupModelsByProvider,
  taskCounts,
  taskForModel,
} from "@/lib/modelCatalog";
import type { EngineInfoResponse, ModelInfoResponse } from "@/types/api";

function model(overrides: Partial<ModelInfoResponse>): ModelInfoResponse {
  return {
    id: "model",
    name: "Model",
    model_type: "phonon",
    path: "/tmp/model",
    size_bytes: 100,
    is_installed: false,
    is_active: false,
    description: "",
    tags: [],
    download_url: null,
    engine: "phonon",
    provider: "Fermion Research",
    languages: ["en"],
    is_default: false,
    compatibility: { level: "compatible", summary: "Compatible", reasons: [] },
    ...overrides,
  };
}

function engine(overrides: Partial<EngineInfoResponse>): EngineInfoResponse {
  return {
    id: "phonon",
    name: "Phonon",
    provider: "Fermion Research",
    runtime: "MLX",
    accelerators: ["Metal", "CPU"],
    hardware: "Metal GPU",
    description: "",
    model_types: ["phonon"],
    formats: [],
    source_kind: "directory",
    importable: true,
    downloadable: true,
    requires_worker: "phonon",
    available: true,
    ...overrides,
  };
}

const engines = [
  engine({}),
  engine({
    id: "tinyasr",
    name: "TinyASR",
    provider: "Telegram",
    accelerators: ["CPU"],
    hardware: "CPU only",
  }),
  engine({
    id: "whisper",
    name: "Whisper",
    provider: "OpenAI Whisper",
    accelerators: ["CPU", "CUDA"],
    hardware: "CPU or CUDA",
  }),
  engine({
    id: "voice",
    name: "Voice",
    provider: "Kokoro",
    accelerators: ["CPU"],
    hardware: "CPU",
  }),
];

const models = [
  model({
    id: "phonon-2.5-en",
    name: "Phonon 2.5 English",
    size_bytes: 177,
    is_default: true,
    is_installed: true,
    tags: ["default"],
  }),
  model({
    id: "tinyasr-hi-mr-ur",
    name: "TinyASR Hindi, Marathi & Urdu",
    model_type: "tinyasr",
    engine: "tinyasr",
    provider: "Telegram",
    languages: ["hi", "hi-Deva", "mr", "mr-Deva", "ur"],
    tags: ["tinyasr", "telegram"],
    size_bytes: 38,
  }),
  model({
    id: "tinyasr-ar",
    name: "TinyASR Arabic",
    model_type: "tinyasr",
    engine: "tinyasr",
    provider: "Telegram",
    languages: ["ar", "ar-EG", "ar-Gulf"],
    tags: ["tinyasr", "telegram"],
    size_bytes: 37,
  }),
  model({
    id: "whisper-large-v3-turbo",
    name: "Whisper Large v3 Turbo",
    model_type: "whisper",
    engine: "whisper",
    provider: "OpenAI Whisper",
    languages: ["en", "fr"],
    tags: ["recommended"],
    size_bytes: 1_621,
    is_installed: false,
  }),
  model({
    id: "kokoro-82m",
    name: "Kokoro-82M",
    model_type: "voice",
    engine: "voice",
    provider: "Kokoro",
    languages: null,
    size_bytes: 100,
  }),
  model({
    id: "tinyasr-en-ru-uk",
    name: "TinyASR English, Russian & Ukrainian",
    model_type: "tinyasr",
    engine: "tinyasr",
    provider: "Telegram",
    languages: ["en", "ru", "uk"],
    size_bytes: 40,
  }),
];

function modelAt(index: number): ModelInfoResponse {
  const value = models[index];
  if (!value) {
    throw new Error(`Missing test model at index ${index}`);
  }
  return value;
}

describe("model catalog helpers", () => {
  it("classifies models by task and counts each task", () => {
    expect(taskForModel(modelAt(0))).toBe("speech");
    expect(taskForModel(modelAt(1))).toBe("speech");
    expect(taskForModel(modelAt(4))).toBe("voice");
    expect(taskForModel(model({ engine: "correction", model_type: "correction" }))).toBe("polish");
    expect(taskForModel(model({ engine: "llama_cpp", model_type: "gguf" }))).toBe("ai");
    expect(taskForModel(model({ engine: "", model_type: "unknown" }))).toBeNull();
    expect(taskCounts(models)).toEqual({ speech: 5, polish: 0, ai: 0, voice: 1 });
  });

  it("normalizes language families and formats readable summaries", () => {
    expect(baseLanguageCode("sr-Latn")).toBe("sr");
    expect(baseLanguageCode("no-Bokmål")).toBe("no");
    expect(baseLanguageCode("zh-Hant")).toBe("zh");
    expect(baseLanguageCode("ar-EG")).toBe("ar");
    expect(formatLanguageSummary(modelAt(0))).toBe("English");
    expect(formatLanguageSummary(modelAt(1))).toBe("Hindi, Marathi +1 · 5 variants");
    expect(formatLanguageSummary(modelAt(2))).toBe("Arabic · 3 variants");
    expect(formatLanguageSummary(modelAt(4))).toBeNull();
  });

  it("filters by task, provider, language, hardware, status and search", () => {
    const base = {
      task: "speech" as const,
      search: "",
      engine: "all",
      provider: "all",
      language: "all",
      hardware: "all" as const,
      status: "all" as const,
      sort: "recommended" as const,
    };
    expect(filterAndSortModels(models, engines, base).map((item) => item.id)).toEqual([
      "phonon-2.5-en",
      "whisper-large-v3-turbo",
      "tinyasr-ar",
      "tinyasr-en-ru-uk",
      "tinyasr-hi-mr-ur",
    ]);
    expect(
      filterAndSortModels(models, engines, { ...base, search: "telegram" }).map((item) => item.id),
    ).toEqual(["tinyasr-ar", "tinyasr-en-ru-uk", "tinyasr-hi-mr-ur"]);
    expect(
      filterAndSortModels(models, engines, { ...base, language: "hi" }).map((item) => item.id),
    ).toEqual(["tinyasr-hi-mr-ur"]);
    expect(
      filterAndSortModels(models, engines, { ...base, hardware: "cpu-only" }).map(
        (item) => item.id,
      ),
    ).toEqual(["tinyasr-ar", "tinyasr-en-ru-uk", "tinyasr-hi-mr-ur"]);
    expect(
      filterAndSortModels(models, engines, { ...base, status: "installed" }).map((item) => item.id),
    ).toEqual(["phonon-2.5-en"]);
    expect(filterAndSortModels(models, engines, { ...base, sort: "smallest" })[0]?.id).toBe(
      "tinyasr-ar",
    );
  });

  it("groups provider order and keeps featured TinyASR packs first", () => {
    const groups = groupModelsByProvider(models);
    expect(groups.map((group) => group.provider)).toEqual([
      "Fermion Research",
      "Telegram",
      "OpenAI Whisper",
      "Kokoro",
    ]);
    const tiny = groupModelsByProvider(models).find((group) => group.provider === "Telegram");
    expect(tiny).toBeDefined();
    if (!tiny) {
      throw new Error("Expected Telegram provider group");
    }
    expect(featuredTinyAsrPacks(tiny.models).map((item) => item.id)).toEqual([
      "tinyasr-en-ru-uk",
      "tinyasr-hi-mr-ur",
      "tinyasr-ar",
    ]);
  });
});
