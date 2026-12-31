import { assetUrl } from "./constants";

export const PHONON_MODEL_URL =
  "https://huggingface.co/FermionResearch/Phonon-2/resolve/main/phonon-2.bps.tar.zst";
export const PHONON_MODEL_SIZE = 163_515_201;
export const PHONON_CACHE_NAME = "phonon-2-model-v1";

export type PhononEventName = "progress" | "live" | "error";

export interface PhononProgress {
  stage: string;
  done: number;
  total: number;
}

export interface PhononLiveEvent {
  partial?: string;
  finals: string[];
  segment_s?: number;
  decode_ms?: number;
  done?: boolean;
}

type PhononEvent = PhononProgress | PhononLiveEvent | { event: "error"; error: string };

interface PendingRequest {
  resolve: (value: unknown) => void;
  reject: (error: Error) => void;
}

/** Small promise RPC around the phonon-2-web module worker. */
export class PhononClient {
  private readonly worker: Worker;
  private readonly pending = new Map<number, PendingRequest>();
  private readonly listeners = new Map<PhononEventName, Set<(event: never) => void>>();
  private nextId = 1;

  constructor() {
    this.worker = new Worker(assetUrl("phonon/phonon-worker.js"), { type: "module" });
    this.worker.onmessage = (message: MessageEvent<Record<string, unknown>>) => {
      const data = message.data;
      if (typeof data.event === "string") {
        const handlers = this.listeners.get(data.event as PhononEventName);
        handlers?.forEach((handler) => handler(data as never));
        return;
      }

      const id = Number(data.id);
      const request = this.pending.get(id);
      if (!request) return;
      this.pending.delete(id);
      if (data.ok) request.resolve(data.result);
      else request.reject(new Error(String(data.error ?? "Phonon worker failed")));
    };
    this.worker.onerror = (event) => {
      for (const request of this.pending.values()) {
        request.reject(new Error(event.message || "Phonon worker crashed"));
      }
      this.pending.clear();
    };
  }

  on<T extends PhononEvent>(event: PhononEventName, handler: (payload: T) => void): () => void {
    const handlers = this.listeners.get(event) ?? new Set<(event: never) => void>();
    handlers.add(handler as (event: never) => void);
    this.listeners.set(event, handlers);
    return () => handlers.delete(handler as (event: never) => void);
  }

  rpc<T>(command: string, args: Record<string, unknown> = {}, transfer: Transferable[] = []): Promise<T> {
    const id = this.nextId++;
    return new Promise<T>((resolve, reject) => {
      this.pending.set(id, {
        resolve: (value) => resolve(value as T),
        reject,
      });
      this.worker.postMessage({ id, cmd: command, ...args }, transfer);
    });
  }

  dispose(): void {
    this.worker.terminate();
    this.pending.clear();
    this.listeners.clear();
  }
}

export async function isPhononModelCached(): Promise<boolean> {
  if (!("caches" in window)) return false;
  try {
    const cache = await caches.open(PHONON_CACHE_NAME);
    return Boolean(await cache.match(PHONON_MODEL_URL));
  } catch {
    return false;
  }
}

export interface ModelDownloadProgress {
  loaded: number;
  total: number;
  bytesPerSecond: number;
}

/** Fetch the weights explicitly, cache them when possible, and report progress. */
export async function fetchPhononModel(
  onProgress: (progress: ModelDownloadProgress) => void,
  signal?: AbortSignal,
): Promise<{ bytes: ArrayBuffer; cached: boolean }> {
  let cache: Cache | null = null;
  try {
    cache = await caches.open(PHONON_CACHE_NAME);
    const hit = await cache.match(PHONON_MODEL_URL);
    if (hit) {
      const bytes = await hit.arrayBuffer();
      onProgress({ loaded: bytes.byteLength, total: bytes.byteLength, bytesPerSecond: 0 });
      return { bytes, cached: true };
    }
  } catch {
    // Cache Storage is optional in private browsing and restricted contexts.
  }

  const response = await fetch(PHONON_MODEL_URL, { mode: "cors", signal });
  if (!response.ok) throw new Error(`Model download failed with HTTP ${response.status}`);
  if (!response.body) throw new Error("This browser cannot stream the model download.");

  const total = Number(response.headers.get("content-length")) || PHONON_MODEL_SIZE;
  const reader = response.body.getReader();
  const chunks: Uint8Array[] = [];
  const startedAt = performance.now();
  let loaded = 0;

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    if (!value) continue;
    chunks.push(value);
    loaded += value.byteLength;
    const elapsed = Math.max(0.001, (performance.now() - startedAt) / 1000);
    onProgress({ loaded, total, bytesPerSecond: loaded / elapsed });
  }

  const bytes = new Uint8Array(loaded);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }

  if (cache) {
    try {
      await cache.put(
        PHONON_MODEL_URL,
        new Response(bytes.slice(0), { headers: { "content-type": "application/octet-stream" } }),
      );
    } catch {
      // Cache Storage can be unavailable or constrained in private browsing.
    }
  }

  return { bytes: bytes.buffer, cached: false };
}

/** Convert any decoded audio file to the 16 kHz mono Float32 stream Phonon expects. */
export async function decodeAudioTo16k(file: Blob): Promise<Float32Array> {
  const data = await file.arrayBuffer();
  const context = new AudioContext();
  const decoded = await context.decodeAudioData(data);
  await context.close();

  const samples = Math.ceil(decoded.duration * 16_000);
  const offline = new OfflineAudioContext(1, Math.max(1, samples), 16_000);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start();
  const rendered = await offline.startRendering();
  return rendered.getChannelData(0).slice();
}

export interface PhononBootInfo {
  threads: number;
  build: string;
  isolated: boolean;
  webgpu: boolean;
  webgl: boolean;
}

export interface PhononLoadResult {
  ms: number;
  info: {
    weight_bytes: number;
    threads: number;
  };
}

export interface PhononAutoResult {
  choice: "cpu" | "webgpu" | "webgl";
  reason: string;
  speeds: Partial<Record<"cpu" | "webgpu" | "webgl", number>>;
}

export interface PhononTranscription {
  text: string;
  backend: "cpu" | "webgpu" | "webgl";
  timings_ms: {
    total: number;
    encoder: number;
    decoder: number;
  };
  windows: unknown[];
}
