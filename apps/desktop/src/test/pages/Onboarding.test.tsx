/**
 * Unit tests for the Onboarding wizard - model-load mutation cache invalidation.
 */

import { type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Onboarding } from "@/pages/Onboarding";
import {
  HttpError,
  type DownloadJobResponse,
  type ModelInfoResponse,
  type WebSocketMessage,
} from "@/types/api";

interface MutationOptions {
  mutationFn: (arg: string) => Promise<unknown>;
  onSuccess?: () => void;
  onError?: (err: Error) => void;
}

const mockUseQuery = vi.fn();
const mockUseMutation = vi.fn();
const mockInvalidateQueries = vi.fn();
const mockPostSpeechLoad = vi.fn();
const mockDownloadModel = vi.fn();
const mockFetchDownloads = vi.fn();
const mockCancelDownload = vi.fn<(...args: unknown[]) => Promise<void>>(async () => {});
const mockNotifyError = vi.fn();
const mockNotifyInfo = vi.fn();

vi.mock("framer-motion", () => ({
  m: {
    div: ({ children, className }: { children?: ReactNode; className?: string }) => (
      <div className={className}>{children}</div>
    ),
  },
  AnimatePresence: ({ children }: { children?: ReactNode }) => <>{children}</>,
}));

vi.mock("@tanstack/react-query", () => ({
  useQuery: (...args: unknown[]) => mockUseQuery(...args) as unknown,
  useMutation: (...args: unknown[]) => mockUseMutation(...args) as unknown,
  useQueryClient: () => ({
    invalidateQueries: mockInvalidateQueries,
    setQueriesData: vi.fn(),
    getQueryData: vi.fn(),
  }),
}));

vi.mock("@/stores/connection", () => ({
  useConnectionStore: vi.fn((selector: (s: { backendUrl: string }) => unknown) =>
    selector({ backendUrl: "http://127.0.0.1:8741" }),
  ),
}));

vi.mock("@/services/http", () => ({
  fetchAudioDevices: vi.fn(),
  fetchSettings: vi.fn(),
  patchSettings: vi.fn(),
  fetchModels: vi.fn(),
  fetchDownloads: (...args: unknown[]) => mockFetchDownloads(...args) as unknown,
  downloadModel: (...args: unknown[]) => mockDownloadModel(...args) as unknown,
  cancelDownload: (...args: unknown[]) => mockCancelDownload(...args) as unknown,
  postSpeechLoad: (...args: unknown[]) => mockPostSpeechLoad(...args) as unknown,
}));

vi.mock("@/stores/notifications", () => ({
  notify: {
    error: (...args: unknown[]) => mockNotifyError(...args) as unknown,
    success: vi.fn(),
    info: (...args: unknown[]) => mockNotifyInfo(...args) as unknown,
    warning: vi.fn(),
  },
}));

let wsHandler: ((msg: WebSocketMessage) => void) | null = null;
let wsSubscription: string | null = null;

vi.mock("@/hooks/useWebSocketMessages", () => ({
  useWebSocketMessages: (type: string, handler: (msg: WebSocketMessage) => void) => {
    wsSubscription = type;
    wsHandler = handler;
  },
}));

function captureLoadModelOptions(): MutationOptions {
  const all = mockUseMutation.mock.calls.map(([opts]) => opts as MutationOptions);
  // loadModel is the only mutation whose mutationFn takes a model id argument.
  const found = all.find((opts) => opts.mutationFn.length === 1);
  if (!found) throw new Error("loadModel mutation not registered");
  return found;
}

function makeModel(overrides: Partial<ModelInfoResponse> = {}): ModelInfoResponse {
  return {
    id: "whisper-base",
    name: "Base",
    model_type: "whisper",
    path: "/models/base",
    size_bytes: 148_000_000,
    is_installed: true,
    is_active: false,
    description: "Balanced",
    tags: [],
    download_url: null,
    engine: "whisper",
    languages: null,
    is_default: false,
    compatibility: { level: "compatible", summary: "Compatible - runs on this PC", reasons: [] },
    ...overrides,
  };
}

function mockModels(
  models: ModelInfoResponse[] | undefined,
  error: Error | null = null,
  downloads: DownloadJobResponse[] = [],
): void {
  mockUseQuery.mockImplementation(({ queryKey }: { queryKey: string[] }) => {
    if (queryKey[0] === "models") {
      return { data: models, isLoading: false, error };
    }
    if (queryKey[0] === "audio-devices") {
      return { data: { devices: [], default_device_id: null }, isLoading: false, error: null };
    }
    if (queryKey[0] === "downloads") {
      return { data: downloads, isLoading: false, error: null };
    }
    return { data: undefined, isLoading: false, error: null };
  });
}

function makeDownloadJob(overrides: Partial<DownloadJobResponse> = {}): DownloadJobResponse {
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

async function goToModelStep(): Promise<void> {
  render(<Onboarding />);
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByText(/select an input device/i);
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  await screen.findByText(/start with phonon 2\.5 english/i);
}

beforeEach(() => {
  vi.clearAllMocks();
  wsHandler = null;
  wsSubscription = null;
  mockUseQuery.mockReturnValue({ data: undefined, isLoading: false });
  mockUseMutation.mockReturnValue({
    mutate: vi.fn(),
    mutateAsync: vi.fn().mockResolvedValue(undefined),
    isPending: false,
  });
});

describe("Onboarding - loadModel mutation", () => {
  it("renders the welcome step", () => {
    render(<Onboarding />);
    expect(screen.getByText(/welcome to ground control/i)).toBeInTheDocument();
  });

  it("loads the selected model via postSpeechLoad", async () => {
    render(<Onboarding />);
    await captureLoadModelOptions().mutationFn("base");
    expect(mockPostSpeechLoad).toHaveBeenCalledWith({ model_id: "base" }, "http://127.0.0.1:8741");
  });

  it("invalidates speech-status on success", () => {
    render(<Onboarding />);
    captureLoadModelOptions().onSuccess?.();
    expect(mockInvalidateQueries).toHaveBeenCalledWith({ queryKey: ["speech-status"] });
  });

  it("invalidates speech-status and surfaces the error on failure", () => {
    render(<Onboarding />);
    captureLoadModelOptions().onError?.(new Error("boom"));
    expect(mockInvalidateQueries).toHaveBeenCalledWith({ queryKey: ["speech-status"] });
    expect(mockNotifyError).toHaveBeenCalledWith("Could not load model", "boom");
  });

  it("treats a 409 as an already-loading model without an error toast", () => {
    render(<Onboarding />);
    captureLoadModelOptions().onError?.(new HttpError(409, "Conflict", "busy"));
    expect(mockInvalidateQueries).toHaveBeenCalledWith({ queryKey: ["speech-status"] });
    expect(mockNotifyInfo).toHaveBeenCalled();
    expect(mockNotifyError).not.toHaveBeenCalled();
  });

  it("still surfaces non-409 HTTP errors", () => {
    render(<Onboarding />);
    captureLoadModelOptions().onError?.(new HttpError(503, "Unavailable", "load failed"));
    expect(mockNotifyError).toHaveBeenCalledWith("Could not load model", "load failed");
  });
});

describe("Onboarding - model step", () => {
  it("preselects the API default model", async () => {
    mockModels([
      makeModel({ id: "whisper-tiny", name: "Tiny", size_bytes: 75_000_000 }),
      makeModel({ id: "phonon-2", name: "Phonon-2", engine: "phonon", is_default: true }),
    ]);
    await goToModelStep();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /phonon-2/i })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    });
    expect(screen.getByRole("button", { name: /tiny/i })).toHaveAttribute("aria-pressed", "false");
  });

  it("prefers Phonon 2.5 English during onboarding", async () => {
    const mutate = vi.fn();
    mockUseMutation.mockReturnValue({
      mutate,
      mutateAsync: vi.fn().mockResolvedValue(undefined),
      isPending: false,
      variables: undefined,
    });
    mockModels([
      makeModel({
        id: "whisper-base",
        name: "Whisper Base",
        is_installed: false,
        is_default: true,
      }),
      makeModel({
        id: "phonon-2.5-en",
        name: "Phonon 2.5 English",
        engine: "phonon",
        model_type: "phonon",
        is_installed: false,
        is_default: false,
      }),
    ]);
    await goToModelStep();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /phonon 2\.5 english/i })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    });
    await waitFor(() => {
      expect(mutate).toHaveBeenCalledWith("phonon-2.5-en", expect.anything());
    });
    expect(mutate).toHaveBeenCalledTimes(1);
  });

  it("falls back to the first installed model when none is the default", async () => {
    mockModels([
      makeModel({ id: "model-a", name: "Alpha", is_installed: false }),
      makeModel({ id: "model-b", name: "Bravo" }),
      makeModel({ id: "model-c", name: "Charlie" }),
    ]);
    await goToModelStep();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /bravo/i })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    });
    expect(screen.getByRole("button", { name: /charlie/i })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
  });

  it("loads the preselected default model on Continue", async () => {
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    mockUseMutation.mockReturnValue({ mutate: vi.fn(), mutateAsync, isPending: false });
    mockModels([
      makeModel({ id: "whisper-tiny", name: "Tiny" }),
      makeModel({ id: "phonon-2", name: "Phonon-2", engine: "phonon", is_default: true }),
    ]);
    await goToModelStep();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /phonon-2/i })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Continue" })).toBeEnabled();
    });
    mutateAsync.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => {
      expect(mutateAsync).toHaveBeenCalledWith("phonon-2");
    });
  });

  it("shows an error state when the model catalogue fails to load", async () => {
    mockModels(undefined, new Error("down"));
    render(<Onboarding />);
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByText(/select an input device/i);
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByText(/could not load model catalogue/i)).toBeInTheDocument();
  });
});

describe("Onboarding - on-demand model download", () => {
  it("starts downloading the auto-selected compatible model when it is missing", async () => {
    const mutate = vi.fn();
    mockUseMutation.mockReturnValue({
      mutate,
      mutateAsync: vi.fn().mockResolvedValue(undefined),
      isPending: false,
      variables: undefined,
    });
    mockModels([
      makeModel({
        id: "phonon-2",
        name: "Phonon-2",
        engine: "phonon",
        model_type: "phonon",
        is_installed: false,
        is_default: true,
      }),
    ]);
    await goToModelStep();
    await waitFor(() => {
      expect(mutate).toHaveBeenCalledWith("phonon-2", expect.anything());
    });
  });

  it("does not download a model that is already installed", async () => {
    const mutate = vi.fn();
    mockUseMutation.mockReturnValue({
      mutate,
      mutateAsync: vi.fn().mockResolvedValue(undefined),
      isPending: false,
      variables: undefined,
    });
    mockModels([makeModel({ is_installed: true, is_default: true })]);
    await goToModelStep();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /base/i })).toHaveAttribute("aria-pressed", "true");
    });
    expect(mutate).not.toHaveBeenCalled();
  });

  it("keeps Continue disabled until the chosen model is downloaded", async () => {
    mockModels([
      makeModel({ id: "whisper-base", name: "Base", is_installed: false, is_default: true }),
    ]);
    await goToModelStep();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /base/i })).toHaveAttribute("aria-pressed", "true");
    });
    expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled();
    expect(screen.getByText("Not downloaded")).toBeInTheDocument();
  });

  it("skips unsupported models when auto-selecting and disables their card", async () => {
    mockModels([
      makeModel({
        id: "phonon-2",
        name: "Phonon-2",
        engine: "phonon",
        model_type: "phonon",
        is_installed: false,
        is_default: true,
        compatibility: {
          level: "unsupported",
          summary: "Not compatible with this PC",
          reasons: ["The Phonon-2 worker is not installed on this PC."],
        },
      }),
      makeModel({ id: "whisper-tiny", name: "Tiny", size_bytes: 78_000_000 }),
    ]);
    await goToModelStep();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /tiny/i })).toHaveAttribute("aria-pressed", "true");
    });
    const phononCard = screen.getByRole("button", { name: /phonon-2/i });
    expect(phononCard).toBeDisabled();
    expect(screen.getByText("Not compatible")).toBeInTheDocument();
  });

  it("shows download progress for the selected model", async () => {
    mockModels(
      [makeModel({ id: "whisper-base", name: "Base", is_installed: false, is_default: true })],
      null,
      [makeDownloadJob({ downloaded_bytes: 74_000_000, total_bytes: 148_000_000 })],
    );
    await goToModelStep();
    await waitFor(() => {
      expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "50");
    });
    expect(screen.getByText("Downloading 50%")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled();
  });

  it("cancels another model's active download when switching selection", async () => {
    mockModels(
      [
        makeModel({
          id: "whisper-tiny",
          name: "Tiny",
          size_bytes: 78_000_000,
          is_installed: false,
          is_default: true,
        }),
        makeModel({ id: "whisper-base", name: "Base", size_bytes: 148_000_000 }),
      ],
      null,
      [makeDownloadJob({ id: "job-tiny", model_id: "whisper-tiny" })],
    );
    await goToModelStep();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /tiny/i })).toHaveAttribute("aria-pressed", "true");
    });
    fireEvent.click(screen.getByRole("button", { name: /base/i }));
    await waitFor(() => {
      expect(mockCancelDownload).toHaveBeenCalledWith("job-tiny", "http://127.0.0.1:8741");
    });
    expect(screen.getByRole("button", { name: /base/i })).toHaveAttribute("aria-pressed", "true");
  });

  it("lists every speech provider with logos and expands all TinyASR packs", async () => {
    mockModels([
      makeModel({
        id: "phonon-2.5-en",
        name: "Phonon 2.5 English",
        engine: "phonon",
        model_type: "phonon",
        is_default: true,
      }),
      makeModel({
        id: "phonon-nano",
        name: "Phonon Nano",
        engine: "phonon",
        model_type: "phonon",
      }),
      makeModel({
        id: "tinyasr-en-ru-uk",
        name: "TinyASR English, Russian & Ukrainian",
        engine: "tinyasr",
        model_type: "tinyasr",
      }),
      makeModel({
        id: "tinyasr-en-es-it-pt",
        name: "TinyASR Spanish, Italian & Portuguese",
        engine: "tinyasr",
        model_type: "tinyasr",
      }),
      makeModel({
        id: "tinyasr-fr-de",
        name: "TinyASR French & German",
        engine: "tinyasr",
        model_type: "tinyasr",
      }),
      makeModel({
        id: "tinyasr-hi-mr-ur",
        name: "TinyASR Hindi, Marathi & Urdu",
        engine: "tinyasr",
        model_type: "tinyasr",
      }),
      makeModel({
        id: "tinyasr-zh",
        name: "TinyASR Chinese",
        engine: "tinyasr",
        model_type: "tinyasr",
      }),
      makeModel({
        id: "tinyasr-ar",
        name: "TinyASR Arabic",
        engine: "tinyasr",
        model_type: "tinyasr",
      }),
      makeModel({
        id: "tinyasr-ja",
        name: "TinyASR Japanese",
        engine: "tinyasr",
        model_type: "tinyasr",
        languages: ["ja"],
      }),
      makeModel({ id: "whisper-base", name: "Whisper Base", engine: "whisper" }),
    ]);
    await goToModelStep();

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Fermion Research" })).toBeInTheDocument();
    });
    expect(screen.getByRole("heading", { name: "Telegram" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "OpenAI Whisper" })).toBeInTheDocument();
    expect(screen.queryByText("TinyASR Japanese")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Show all 7 TinyASR packs" }));

    expect(screen.getByText("TinyASR Japanese")).toBeInTheDocument();
  });

  it("download mutation calls downloadModel and reports failures", async () => {
    mockModels([
      makeModel({ id: "whisper-base", name: "Base", is_installed: false, is_default: true }),
    ]);
    await goToModelStep();
    const downloadOptions = mockUseMutation.mock.calls.at(-1)?.[0] as {
      mutationFn: (id: string) => Promise<unknown>;
      onError: (err: Error) => void;
    };
    await downloadOptions.mutationFn("whisper-base");
    expect(mockDownloadModel).toHaveBeenCalledWith("whisper-base", "http://127.0.0.1:8741");
    downloadOptions.onError(new Error("disk full"));
    expect(mockNotifyError).toHaveBeenCalledWith("Could not download model", "disk full");
  });

  it("refreshes models when a download completes over WebSocket", async () => {
    mockModels([
      makeModel({ id: "whisper-base", name: "Base", is_installed: false, is_default: true }),
    ]);
    await goToModelStep();
    expect(wsSubscription).toBe("*");
    wsHandler?.({ type: "download_complete", payload: { model_id: "whisper-base" } });
    expect(mockInvalidateQueries).toHaveBeenCalledWith({
      queryKey: ["models", "http://127.0.0.1:8741"],
    });
    expect(mockInvalidateQueries).toHaveBeenCalledWith({
      queryKey: ["downloads", "http://127.0.0.1:8741"],
    });
  });
});
