/**
 * Unit tests for the SpeechModels page component.
 */

import { type ReactNode } from "react";
import { describe, expect, it, beforeEach, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { SpeechModels } from "@/pages/SpeechModels";
import { deleteModel, downloadModel, postSpeechLoad } from "@/services/http";
import type {
  DownloadJobResponse,
  AppleFoundationStatusResponse,
  EngineInfoResponse,
  ModelInfoResponse,
  SpeechEngineStatus,
  WebSocketMessage,
} from "@/types/api";

// ---------------------------------------------------------------------------
// Mocks - framer-motion
// ---------------------------------------------------------------------------

vi.mock("framer-motion", () => ({
  m: {
    div: ({
      children,
      className,
    }: {
      children?: ReactNode;
      className?: string;
      [k: string]: unknown;
    }) => <div className={className}>{children}</div>,
  },
  AnimatePresence: ({ children }: { children?: ReactNode }) => <>{children}</>,
}));

// ---------------------------------------------------------------------------
// Mocks - TanStack Query
// ---------------------------------------------------------------------------

const mockUseQuery = vi.fn();
const mockUseMutation = vi.fn();
const mockUseQueryClient = vi.fn();

vi.mock("@tanstack/react-query", () => ({
  useQuery: (...args: unknown[]) => mockUseQuery(...args) as unknown,
  useMutation: (...args: unknown[]) => mockUseMutation(...args) as unknown,
  useQueryClient: () => mockUseQueryClient() as unknown,
}));

// ---------------------------------------------------------------------------
// Mocks - connection store
// ---------------------------------------------------------------------------

const fakeConnection = {
  status: "connected" as "connected" | "disconnected" | "connecting" | "error",
  backendUrl: "http://127.0.0.1:8741",
};

vi.mock("@/stores/connection", () => ({
  useConnectionStore: vi.fn((selector?: (s: typeof fakeConnection) => unknown) =>
    selector ? selector(fakeConnection) : fakeConnection,
  ),
}));

// ---------------------------------------------------------------------------
// Mocks - HTTP services and notifications
// ---------------------------------------------------------------------------

vi.mock("@/services/http", () => ({
  fetchAppleFoundationStatus: vi.fn(),
  fetchCorrectionStatus: vi.fn(),
  fetchModels: vi.fn(),
  fetchSpeechStatus: vi.fn(),
  fetchDiskUsage: vi.fn(),
  fetchDownloads: vi.fn(),
  postSpeechLoad: vi.fn(),
  postSpeechUnload: vi.fn(),
  downloadModel: vi.fn(),
  deleteModel: vi.fn(),
  patchSettings: vi.fn(),
}));

let wsHandler: ((msg: WebSocketMessage) => void) | null = null;

vi.mock("@/hooks/useWebSocketMessages", () => ({
  useWebSocketMessages: (_type: string, handler: (msg: WebSocketMessage) => void) => {
    wsHandler = handler;
  },
}));

const mockNotifyError = vi.fn();
const mockNotifySuccess = vi.fn();

vi.mock("@/stores/notifications", () => ({
  notify: {
    error: (...args: unknown[]) => mockNotifyError(...args) as unknown,
    success: (...args: unknown[]) => mockNotifySuccess(...args) as unknown,
    info: vi.fn(),
    warning: vi.fn(),
  },
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

function makeModel(overrides: Partial<ModelInfoResponse> = {}): ModelInfoResponse {
  return {
    id: "whisper-base",
    name: "base",
    model_type: "whisper",
    path: "/models/base.bin",
    size_bytes: 148_000_000,
    is_installed: true,
    is_active: false,
    description: "Balanced speed and accuracy",
    tags: ["recommended"],
    download_url: null,
    engine: "whisper",
    languages: null,
    is_default: false,
    compatibility: { level: "compatible", summary: "Compatible - runs on this PC", reasons: [] },
    ...overrides,
  };
}

function makePhononModel(overrides: Partial<ModelInfoResponse> = {}): ModelInfoResponse {
  return makeModel({
    id: "phonon-2",
    name: "Phonon-2",
    model_type: "phonon",
    description: "Fast English transcription",
    tags: ["phonon", "default", "recommended", "english-only", "cpu"],
    engine: "phonon",
    languages: ["en"],
    is_default: true,
    ...overrides,
  });
}

function makeEngine(overrides: Partial<EngineInfoResponse> = {}): EngineInfoResponse {
  return {
    id: "phonon",
    name: "Phonon",
    runtime: "MLX on Apple Silicon, CPU elsewhere",
    description: "Phonon models",
    model_types: ["phonon"],
    formats: ["Phonon directory"],
    source_kind: "directory",
    importable: true,
    downloadable: true,
    requires_worker: "phonon",
    available: true,
    ...overrides,
  };
}

const BASE_STATUS: SpeechEngineStatus = {
  is_loaded: false,
  is_loading: false,
  model_id: null,
  engine: null,
  display_name: null,
  languages: null,
  model_size: null,
  device: null,
  compute_type: null,
  fallback_from: null,
  language_supported: true,
};

const LOADED_BASE_STATUS: SpeechEngineStatus = {
  ...BASE_STATUS,
  is_loaded: true,
  model_id: "whisper-base",
  engine: "whisper",
  display_name: "base",
  model_size: "base",
  device: "cpu",
  compute_type: "int8",
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function setupQueries({
  models = [] as ModelInfoResponse[],
  speechStatus = BASE_STATUS,
  downloads = [] as DownloadJobResponse[],
  appleStatus = null as AppleFoundationStatusResponse | null,
  engines = [] as EngineInfoResponse[],
  isLoading = false,
}: {
  models?: ModelInfoResponse[];
  speechStatus?: SpeechEngineStatus | null;
  downloads?: DownloadJobResponse[];
  appleStatus?: AppleFoundationStatusResponse | null;
  engines?: EngineInfoResponse[];
  isLoading?: boolean;
} = {}): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) => {
    if (queryKey[0] === "models") return { data: models, isLoading };
    if (queryKey[0] === "speech-status") return { data: speechStatus, isLoading };
    if (queryKey[0] === "downloads") return { data: downloads, isLoading: false };
    if (queryKey[0] === "apple-foundation-status") return { data: appleStatus, isLoading: false };
    if (queryKey[0] === "model-engines") return { data: engines, isLoading: false };
    return { data: undefined, isLoading: false };
  });
  mockUseMutation.mockReturnValue({ mutate: vi.fn(), isPending: false, variables: undefined });
  mockUseQueryClient.mockReturnValue({
    invalidateQueries: vi.fn(),
    getQueryData: vi.fn(),
  });
}

function makeJob(overrides: Partial<DownloadJobResponse> = {}): DownloadJobResponse {
  return {
    id: "job-1",
    url: "https://example.com/model.bin",
    filename: "Whisper Base: model.bin",
    state: "downloading",
    total_bytes: 148_000_000,
    downloaded_bytes: 74_000_000,
    progress: 0.5,
    error_message: null,
    model_id: "whisper-base",
    ...overrides,
  };
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

beforeEach(() => {
  vi.clearAllMocks();
  setupQueries();
});

describe("SpeechModels - heading", () => {
  it("renders the Models heading", () => {
    setupQueries();
    render(<SpeechModels />);
    expect(screen.getByRole("heading", { name: /^models$/i })).toBeInTheDocument();
  });
});

describe("SpeechModels - engine overview", () => {
  it("distinguishes installed engines from runtimes with no model installed", () => {
    setupQueries({
      models: [makePhononModel()],
      engines: [
        makeEngine(),
        makeEngine({ id: "whisper", name: "Whisper", runtime: "faster-whisper / CTranslate2" }),
      ],
    });
    render(<SpeechModels />);

    const phonon = screen.getByTitle(/MLX on Apple Silicon/);
    const whisper = screen.getByTitle(/faster-whisper/);
    expect(within(phonon).getByText("Installed")).toBeInTheDocument();
    expect(within(whisper).getByText("Supported")).toBeInTheDocument();
    expect(within(whisper).queryByText("Installed")).toBeNull();
  });

  it("labels a missing runtime as unavailable", () => {
    setupQueries({ engines: [makeEngine({ available: false })] });
    render(<SpeechModels />);

    const engine = screen.getByTitle(/MLX on Apple Silicon/);
    expect(within(engine).getByText("Unavailable")).toBeInTheDocument();
  });
});

describe("SpeechModels - loading state", () => {
  it("shows loading spinner while fetching", () => {
    setupQueries({ isLoading: true });
    render(<SpeechModels />);
    expect(screen.getByText(/loading models/i)).toBeInTheDocument();
  });

  it("does not show empty state while loading", () => {
    setupQueries({ isLoading: true });
    render(<SpeechModels />);
    expect(screen.queryByText(/no speech models found/i)).not.toBeInTheDocument();
  });
});

describe("SpeechModels - empty state", () => {
  it("shows 'No speech models found' when list is empty", () => {
    setupQueries({ models: [] });
    render(<SpeechModels />);
    expect(screen.getByText(/no speech models found/i)).toBeInTheDocument();
  });
});

describe("SpeechModels - with models", () => {
  it("renders a model card with the model name", () => {
    setupQueries({ models: [makeModel({ name: "base" })] });
    render(<SpeechModels />);
    expect(screen.getByText("base")).toBeInTheDocument();
  });

  it("renders model description", () => {
    setupQueries({ models: [makeModel({ description: "Fast and lightweight" })] });
    render(<SpeechModels />);
    expect(screen.getByText("Fast and lightweight")).toBeInTheDocument();
  });

  it("renders a Load button for an inactive model", () => {
    setupQueries({ models: [makeModel()] });
    render(<SpeechModels />);
    expect(screen.getByRole("button", { name: /load/i })).toBeInTheDocument();
  });

  it("renders an Unload button for the active model", () => {
    setupQueries({
      models: [makeModel({ name: "base" })],
      speechStatus: LOADED_BASE_STATUS,
    });
    render(<SpeechModels />);
    expect(screen.getByRole("button", { name: /unload/i })).toBeInTheDocument();
  });

  it("shows 'Active' badge when model is loaded", () => {
    setupQueries({
      models: [makeModel({ name: "base" })],
      speechStatus: LOADED_BASE_STATUS,
    });
    render(<SpeechModels />);
    expect(screen.getByText("Active")).toBeInTheDocument();
  });

  it("shows Downloaded badge for installed non-active model", () => {
    setupQueries({ models: [makeModel({ name: "base" })] });
    render(<SpeechModels />);
    expect(screen.getByText("Downloaded")).toBeInTheDocument();
  });

  it("renders multiple model cards", () => {
    setupQueries({
      models: [
        makeModel({ id: "whisper-tiny", name: "tiny", description: "Tiny model" }),
        makeModel({ id: "whisper-large", name: "large", description: "Large model" }),
      ],
    });
    render(<SpeechModels />);
    expect(screen.getByText("tiny")).toBeInTheDocument();
    expect(screen.getByText("large")).toBeInTheDocument();
  });

  it("shows loaded model badge in header when engine has a model loaded", () => {
    setupQueries({
      models: [makeModel({ name: "base" })],
      speechStatus: LOADED_BASE_STATUS,
    });
    render(<SpeechModels />);
    expect(screen.getByText(/base loaded/i)).toBeInTheDocument();
  });

  it("renders whisper and phonon models and filters out non-speech models", () => {
    setupQueries({
      models: [
        makeModel({ id: "gguf-1", name: "gguf-model", model_type: "gguf", engine: "" }),
        makeModel({ id: "whisper-base", name: "base" }),
        makePhononModel(),
      ],
    });
    render(<SpeechModels />);
    expect(screen.getByText("base")).toBeInTheDocument();
    expect(screen.getByText("Phonon-2")).toBeInTheDocument();
    expect(screen.queryByText("gguf-model")).not.toBeInTheDocument();
  });

  it("offers Download for a compatible model that is not installed", () => {
    setupQueries({
      models: [makeModel({ is_installed: false })],
    });
    render(<SpeechModels />);
    expect(screen.getByRole("button", { name: "Download base" })).toBeEnabled();
    expect(screen.queryByText("Compatible")).not.toBeInTheDocument();
  });
});

describe("SpeechModels - provider logos", () => {
  it("renders the original Fermion Research mark on a light tile for Phonon", () => {
    setupQueries({ models: [makePhononModel()] });
    const { container } = render(<SpeechModels />);
    const logo = container.querySelector('[data-model-logo="Fermion Research"]');
    expect(logo).toHaveAttribute("src", "/models/fermion-research.svg");
    expect(logo?.closest(".settings-icon")).toHaveStyle({ backgroundColor: "#f5f5f7" });
  });

  it("renders the original OpenAI mark for Whisper models", () => {
    setupQueries({ models: [makeModel()] });
    const { container } = render(<SpeechModels />);
    const logo = container.querySelector('[data-model-logo="OpenAI Whisper"]');
    expect(logo).toHaveAttribute("src", "/models/openai-whisper.svg");
  });

  it("keeps the Lucide fallback for model runtimes without a provider mark", () => {
    setupQueries({ models: [makeModel({ engine: "voice", model_type: "voice" })] });
    const { container } = render(<SpeechModels />);
    expect(container.querySelector("[data-model-logo]")).toBeNull();
    expect(screen.getByText("base")).toBeInTheDocument();
  });
});


describe("SpeechModels - Phonon card", () => {
  it("renders only the useful Phonon badges on a default model", () => {
    setupQueries({ models: [makePhononModel()] });
    render(<SpeechModels />);
    expect(screen.getByText("Phonon-2")).toBeInTheDocument();
    expect(screen.getByText("Default")).toBeInTheDocument();
    expect(screen.getByText("English only")).toBeInTheDocument();
    expect(screen.queryByText("Recommended")).not.toBeInTheDocument();
    expect(screen.queryByText("CPU")).not.toBeInTheDocument();
  });

  it("does not render the Phonon-only badges on a Whisper card", () => {
    setupQueries({ models: [makeModel({ tags: ["whisper"] })] });
    render(<SpeechModels />);
    expect(screen.queryByText("Default")).not.toBeInTheDocument();
    expect(screen.queryByText("Recommended")).not.toBeInTheDocument();
    expect(screen.queryByText("English only")).not.toBeInTheDocument();
    expect(screen.queryByText("CPU")).not.toBeInTheDocument();
  });

  it("does not render low-value tag chips on model cards", () => {
    setupQueries({ models: [makePhononModel()] });
    render(<SpeechModels />);
    expect(screen.queryByText("english-only")).not.toBeInTheDocument();
    expect(screen.queryByText("phonon")).not.toBeInTheDocument();
  });

  it("clicking Load starts loading phonon-2", () => {
    const mutate = vi.fn();
    setupQueries({ models: [makePhononModel()] });
    mockUseMutation.mockReturnValue({ mutate, isPending: false, variables: undefined });
    render(<SpeechModels />);
    fireEvent.click(screen.getByRole("button", { name: "Load Phonon-2" }));
    expect(mutate).toHaveBeenCalledWith("phonon-2");
  });

  it("the load mutation posts the model id to the backend", async () => {
    setupQueries({ models: [makePhononModel()] });
    render(<SpeechModels />);
    const options = mockUseMutation.mock.calls[0]?.[0] as {
      mutationFn: (id: string) => Promise<unknown>;
    };
    await options.mutationFn("phonon-2");
    expect(postSpeechLoad).toHaveBeenCalledWith(
      { model_id: "phonon-2" },
      "http://127.0.0.1:8741",
    );
  });
});

describe("SpeechModels - load error", () => {
  it("surfaces a failed load as an error notification", () => {
    setupQueries({ models: [makePhononModel()] });
    render(<SpeechModels />);
    const options = mockUseMutation.mock.calls[0]?.[0] as { onError: (err: Error) => void };
    options.onError(new Error("not installed"));
    expect(mockNotifyError).toHaveBeenCalledWith("Failed to load model", "not installed");
  });
});

describe("SpeechModels - active detection", () => {
  const loadedPhonon: SpeechEngineStatus = {
    ...BASE_STATUS,
    is_loaded: true,
    model_id: "phonon-2",
    engine: "phonon",
    display_name: "Phonon-2",
    languages: ["en"],
  };

  it("marks only the model matching status.model_id as active", () => {
    setupQueries({
      models: [makePhononModel(), makeModel({ tags: ["whisper"] })],
      speechStatus: loadedPhonon,
    });
    render(<SpeechModels />);
    expect(screen.getAllByText("Active")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Unload Phonon-2" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Load base" })).toBeInTheDocument();
  });

  it("shows the loaded display name in the header", () => {
    setupQueries({ models: [makePhononModel()], speechStatus: loadedPhonon });
    render(<SpeechModels />);
    expect(screen.getByText("Phonon-2 loaded")).toBeInTheDocument();
  });

  it("marks nothing active when nothing is loaded", () => {
    setupQueries({ models: [makePhononModel()] });
    render(<SpeechModels />);
    expect(screen.queryByText("Active")).not.toBeInTheDocument();
  });

  it("does not mark a model active when the loaded id differs", () => {
    setupQueries({
      models: [makePhononModel()],
      speechStatus: { ...loadedPhonon, model_id: "whisper-base", engine: "whisper" },
    });
    render(<SpeechModels />);
    expect(screen.queryByText("Active")).not.toBeInTheDocument();
  });
});

describe("SpeechModels - English-only warning", () => {
  const loadedPhonon: SpeechEngineStatus = {
    ...BASE_STATUS,
    is_loaded: true,
    model_id: "phonon-2",
    engine: "phonon",
    display_name: "Phonon-2",
    languages: ["en"],
  };

  it("warns on the active card when the language is unsupported", () => {
    setupQueries({
      models: [makePhononModel()],
      speechStatus: { ...loadedPhonon, language_supported: false },
    });
    render(<SpeechModels />);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Phonon-2 transcribes English only. Choose Whisper for other languages.",
    );
  });

  it("shows no warning when the language is supported", () => {
    setupQueries({ models: [makePhononModel()], speechStatus: loadedPhonon });
    render(<SpeechModels />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("does not show the warning on inactive cards", () => {
    setupQueries({
      models: [makePhononModel(), makeModel()],
      speechStatus: { ...loadedPhonon, language_supported: false },
    });
    render(<SpeechModels />);
    expect(screen.getAllByRole("status")).toHaveLength(1);
  });

  it("lists several supported languages readably", () => {
    setupQueries({
      models: [makePhononModel({ languages: ["en", "de"] })],
      speechStatus: { ...loadedPhonon, languages: ["en", "de"], language_supported: false },
    });
    render(<SpeechModels />);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Phonon-2 transcribes English and German only.",
    );
  });
});

describe("SpeechModels - model loaded event", () => {
  function emitLoaded(fallbackFrom: string | null): void {
    wsHandler?.({
      type: "speech_model_loaded",
      payload: { model_id: "whisper-small", fallback_from: fallbackFrom },
    });
  }

  it("shows the success toast for a normal load", () => {
    render(<SpeechModels />);
    emitLoaded(null);
    expect(mockNotifySuccess).toHaveBeenCalledWith("Model loaded", "Speech engine is ready");
  });

  it("skips the success toast for a fallback load", () => {
    render(<SpeechModels />);
    emitLoaded("phonon-2");
    expect(mockNotifySuccess).not.toHaveBeenCalled();
  });
});

describe("SpeechModels - background startup load", () => {
  it("shows a loading banner when the engine reports it is loading", () => {
    setupQueries({
      models: [makeModel()],
      speechStatus: { ...BASE_STATUS, is_loading: true },
    });
    render(<SpeechModels />);
    expect(screen.getByText(/loading speech model/i)).toBeInTheDocument();
  });

  it("shows no banner when the engine is idle", () => {
    setupQueries({ models: [makeModel()] });
    render(<SpeechModels />);
    expect(screen.queryByText(/loading speech model/i)).not.toBeInTheDocument();
  });
});

describe("SpeechModels - compatibility", () => {
  it("shows Not compatible with reasons and disables Download", () => {
    setupQueries({
      models: [
        makeModel({
          is_installed: false,
          compatibility: {
            level: "unsupported",
            summary: "Not compatible with this PC",
            reasons: ["The Phonon-2 worker is not installed on this PC."],
          },
        }),
      ],
    });
    render(<SpeechModels />);
    expect(screen.getByText("Not compatible")).toBeInTheDocument();
    expect(screen.getByText("Not compatible with this PC")).toBeInTheDocument();
    expect(
      screen.getByText("The Phonon-2 worker is not installed on this PC."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download base" })).toBeDisabled();
  });

  it("shows Limited with warnings for below-recommendation hardware", () => {
    setupQueries({
      models: [
        makeModel({
          is_installed: false,
          compatibility: {
            level: "limited",
            summary: "Compatible, with limits",
            reasons: ["Recommends 2 GB RAM; this PC has less, so transcription may be slower."],
          },
        }),
      ],
    });
    render(<SpeechModels />);
    expect(screen.getByText("Limited")).toBeInTheDocument();
    expect(screen.getByText("Compatible, with limits")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download base" })).toBeEnabled();
  });

  it("omits compatibility details for non-catalog models", () => {
    setupQueries({ models: [makeModel({ compatibility: null })] });
    render(<SpeechModels />);
    expect(screen.queryByText("Compatible")).not.toBeInTheDocument();
    expect(screen.queryByText("Not compatible")).not.toBeInTheDocument();
  });
});

describe("SpeechModels - on-demand download", () => {
  it("clicking Download starts a download for that model", () => {
    const mutate = vi.fn();
    setupQueries({ models: [makeModel({ is_installed: false })] });
    mockUseMutation.mockReturnValue({ mutate, isPending: false, variables: undefined });
    render(<SpeechModels />);
    fireEvent.click(screen.getByRole("button", { name: "Download base" }));
    expect(mutate).toHaveBeenCalledWith("whisper-base");
  });

  it("download mutation calls downloadModel with the model id", async () => {
    setupQueries({ models: [makeModel({ is_installed: false })] });
    render(<SpeechModels />);
    const options = mockUseMutation.mock.calls[2]?.[0] as {
      mutationFn: (id: string) => Promise<unknown>;
    };
    await options.mutationFn("whisper-base");
    expect(downloadModel).toHaveBeenCalledWith("whisper-base", "http://127.0.0.1:8741");
  });

  it("surfaces download errors as notifications", () => {
    setupQueries({ models: [makeModel({ is_installed: false })] });
    render(<SpeechModels />);
    const options = mockUseMutation.mock.calls[2]?.[0] as { onError: (err: Error) => void };
    options.onError(new Error("not compatible with this PC"));
    expect(mockNotifyError).toHaveBeenCalledWith(
      "Download failed",
      "not compatible with this PC",
    );
  });

  it("shows aggregate progress while files are downloading", () => {
    setupQueries({
      models: [makeModel({ is_installed: false })],
      downloads: [
        makeJob({ id: "j1", total_bytes: 100, downloaded_bytes: 25 }),
        makeJob({ id: "j2", total_bytes: 100, downloaded_bytes: 25 }),
      ],
    });
    render(<SpeechModels />);
    expect(screen.getByText(/downloading… 25%/i)).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "25");
    expect(screen.getByRole("button", { name: "Download base" })).toBeDisabled();
  });

  it("shows the failure reason and a retry action", () => {
    setupQueries({
      models: [makeModel({ is_installed: false })],
      downloads: [makeJob({ state: "failed", error_message: "network down" })],
    });
    render(<SpeechModels />);
    expect(screen.getByText("Download failed: network down")).toBeInTheDocument();
    expect(screen.getByText("Retry download")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download base" })).toBeEnabled();
  });

  it("refreshes models and downloads when a download completes", () => {
    const invalidateQueries = vi.fn();
    setupQueries({ models: [makeModel({ is_installed: false })] });
    mockUseQueryClient.mockReturnValue({ invalidateQueries, getQueryData: vi.fn() });
    render(<SpeechModels />);
    wsHandler?.({ type: "download_complete", payload: { model_id: "whisper-base" } });
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["models", "http://127.0.0.1:8741"],
    });
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["downloads", "http://127.0.0.1:8741"],
    });
  });
});

describe("SpeechModels - delete", () => {
  it("clicking Delete removes the downloaded model", () => {
    const mutate = vi.fn();
    setupQueries({ models: [makeModel()] });
    mockUseMutation.mockReturnValue({ mutate, isPending: false, variables: undefined });
    render(<SpeechModels />);
    fireEvent.click(screen.getByRole("button", { name: "Delete base" }));
    expect(mutate).toHaveBeenCalledWith("whisper-base");
  });

  it("delete mutation calls deleteModel and notifies on success", async () => {
    setupQueries({ models: [makeModel()] });
    render(<SpeechModels />);
    const options = mockUseMutation.mock.calls[3]?.[0] as {
      mutationFn: (id: string) => Promise<unknown>;
      onSuccess: () => void;
      onError: (err: Error) => void;
    };
    await options.mutationFn("whisper-base");
    expect(deleteModel).toHaveBeenCalledWith("whisper-base", "http://127.0.0.1:8741");
    options.onSuccess();
    expect(mockNotifySuccess).toHaveBeenCalledWith(
      "Model removed",
      "You can download it again any time",
    );
    options.onError(new Error("in use"));
    expect(mockNotifyError).toHaveBeenCalledWith("Failed to delete model", "in use");
  });

  it("disables Delete for the active model", () => {
    setupQueries({
      models: [makeModel({ name: "base" })],
      speechStatus: LOADED_BASE_STATUS,
    });
    render(<SpeechModels />);
    expect(screen.getByRole("button", { name: "Delete base" })).toBeDisabled();
  });
});

describe("SpeechModels - voice model", () => {
  it("lists the voice model separately with Download and no Load action", () => {
    setupQueries({
      models: [
        makeModel({
          id: "kokoro-82m",
          name: "Kokoro-82M",
          model_type: "voice",
          engine: "voice",
          is_installed: false,
        }),
      ],
    });
    render(<SpeechModels />);
    expect(screen.getByRole("heading", { name: "Voice" })).toBeInTheDocument();
    expect(screen.getByText("Kokoro-82M")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download Kokoro-82M" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load Kokoro-82M" })).not.toBeInTheDocument();
  });

  it("shows Delete but no Load/Unload for an installed voice model", () => {
    setupQueries({
      models: [
        makeModel({
          id: "kokoro-82m",
          name: "Kokoro-82M",
          model_type: "voice",
          engine: "voice",
          is_installed: true,
        }),
      ],
    });
    render(<SpeechModels />);
    expect(screen.getByRole("button", { name: "Delete Kokoro-82M" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load Kokoro-82M" })).not.toBeInTheDocument();
  });
});
