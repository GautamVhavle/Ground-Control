import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowUpRight,
  Copy,
  Cpu,
  Download,
  HardDrive,
  LayoutDashboard,
  Layers,
  LockKeyhole,
  Mic,
  Play,
  RefreshCw,
  Sparkles,
  Square,
  Volume2,
  X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { APP_VERSION, assetUrl, sitePath } from "../../lib/constants";
import {
  PHONON_MODEL_SIZE,
  PhononClient,
  decodeAudioTo16k,
  fetchPhononModel,
  isPhononModelCached,
} from "../../lib/phononDemo";
import type {
  ModelDownloadProgress,
  PhononAutoResult,
  PhononBootInfo,
  PhononLiveEvent,
  PhononLoadResult,
  PhononProgress,
  PhononTranscription,
} from "../../lib/phononDemo";
import { VoiceBars } from "../demo/VoiceBars";

type DemoPhase =
  | "starting"
  | "needs-model"
  | "downloading"
  | "loading"
  | "selecting"
  | "ready"
  | "error";

type BackendName = "cpu" | "webgpu" | "webgl";
type Feedback = "idle" | "done";

interface EngineState {
  boot: PhononBootInfo | null;
  backend: BackendName | null;
  backendReason: string;
  device: string;
  weightsMB: number;
  unpackMs: number;
}

interface LiveSession {
  stream: MediaStream;
  context: AudioContext;
  node: AudioWorkletNode;
}

interface LastRun {
  label: string;
  durationSeconds: number;
  totalMs: number;
  backend: BackendName;
  realtimeX: number;
}

const BACKEND_LABEL: Record<BackendName, string> = {
  cpu: "CPU",
  webgpu: "WebGPU",
  webgl: "WebGL",
};

const NAV_ITEMS: readonly { label: string; icon: LucideIcon; active?: boolean }[] = [
  { label: "Dashboard", icon: LayoutDashboard, active: true },
  { label: "Dictate", icon: Mic },
  { label: "Transformations", icon: Layers },
  { label: "Voice", icon: Volume2 },
  { label: "Models", icon: HardDrive },
];

function formatMB(bytes: number): string {
  const mb = bytes / 1_000_000;
  return `${mb.toFixed(mb < 10 ? 1 : 0)} MB`;
}

function formatMs(milliseconds: number): string {
  return milliseconds < 1000
    ? `${Math.round(milliseconds)} ms`
    : `${(milliseconds / 1000).toFixed(2)} s`;
}

function describeDevice(boot: PhononBootInfo | null): string {
  if (!boot) return "Checking this browser";
  const gpu =
    boot.webgpu ? "WebGPU available" : boot.webgl ? "WebGL 2 available" : "CPU rendering";
  return `${gpu} · ${boot.threads} CPU thread${boot.threads === 1 ? "" : "s"}`;
}

async function prepareCrossOriginIsolation(): Promise<void> {
  if (
    window.crossOriginIsolated ||
    !("serviceWorker" in navigator) ||
    sessionStorage.getItem("gc-phonon-isolation") === "attempted"
  ) {
    return;
  }

  try {
    await navigator.serviceWorker.register(assetUrl("sw.js"));
    const reload = () => {
      sessionStorage.setItem("gc-phonon-isolation", "attempted");
      window.location.reload();
    };

    if (navigator.serviceWorker.controller) {
      reload();
      return;
    }

    await new Promise<void>((resolve, reject) => {
      const timeout = window.setTimeout(() => reject(new Error("Isolation timed out")), 2500);
      navigator.serviceWorker.addEventListener(
        "controllerchange",
        () => {
          window.clearTimeout(timeout);
          reload();
          resolve();
        },
        { once: true },
      );
    });
  } catch {
    // A single-threaded engine remains fully functional.
  }
}

function TrafficLights() {
  return (
    <span className="flex items-center gap-[7px]" aria-hidden="true">
      <span className="h-[9px] w-[9px] rounded-full bg-[#ff5f57]" />
      <span className="h-[9px] w-[9px] rounded-full bg-[#febc2e]" />
      <span className="h-[9px] w-[9px] rounded-full bg-[#28c840]" />
    </span>
  );
}

function DemoShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-[#0a0c10] px-2 py-2 text-white sm:px-4 sm:py-4">
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 opacity-80"
        style={{
          background:
            "radial-gradient(ellipse 55% 45% at 58% 0%, rgba(10,132,255,0.16), transparent 72%), radial-gradient(ellipse 45% 40% at 15% 100%, rgba(100,210,255,0.06), transparent 75%)",
        }}
      />
      <div className="relative mx-auto max-w-[1180px]">
        <div className="overflow-hidden rounded-[1.6rem] border border-white/[0.09] bg-[#0e0f13] p-1.5 shadow-[0_45px_120px_-45px_rgba(0,0,0,0.95),inset_0_1px_0_rgba(255,255,255,0.06)] sm:rounded-[2rem] sm:p-2">
          <div className="overflow-hidden rounded-[1.25rem] border border-white/[0.055] bg-[#111318] sm:rounded-[1.55rem]">
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}

function Sidebar() {
  return (
    <aside className="hidden w-[184px] shrink-0 flex-col border-r border-white/[0.055] bg-white/[0.012] md:flex">
      <div className="flex h-[68px] items-center px-4">
        <TrafficLights />
      </div>
      <div className="flex items-center gap-2.5 px-4 pb-6">
        <img src={assetUrl("logo.png")} alt="" className="h-7 w-7 rounded-[8px] object-contain" />
        <div>
          <p className="text-[12px] font-semibold tracking-[-0.015em] text-[#f5f5f7]">
            Ground Control
          </p>
          <p className="mt-0.5 font-mono text-[7px] uppercase tracking-[0.14em] text-[#409cff]">
            Browser demo
          </p>
        </div>
      </div>

      <nav aria-label="Browser demo navigation" className="flex-1 space-y-0.5 px-2.5">
        {NAV_ITEMS.map((item) => (
          <div
            key={item.label}
            className={`flex h-9 items-center gap-2.5 rounded-[9px] px-2.5 text-[11.5px] font-medium ${
              item.active
                ? "bg-white/[0.065] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]"
                : "text-[#8e8e93]"
            }`}
          >
            <item.icon
              className={`h-[15px] w-[15px] ${item.active ? "text-[#409cff]" : ""}`}
              aria-hidden="true"
            />
            {item.label}
          </div>
        ))}
      </nav>

      <div className="border-t border-white/[0.055] p-3">
        <div className="rounded-[12px] border border-white/[0.06] bg-white/[0.025] p-3">
          <div className="flex items-center gap-2 text-[10px] font-medium text-zinc-300">
            <LockKeyhole className="h-3.5 w-3.5 text-[#64b5ff]" aria-hidden="true" />
            Local by design
          </div>
          <p className="mt-1.5 text-[9px] leading-4 text-zinc-500">
            Audio stays in this browser tab.
          </p>
        </div>
        <p className="mt-3 px-1 font-mono text-[7px] uppercase tracking-[0.13em] text-zinc-600">
          Ground Control v{APP_VERSION}
        </p>
      </div>
    </aside>
  );
}

function ModelIntro({
  boot,
  device,
  cached,
  onDownload,
}: {
  boot: PhononBootInfo | null;
  device: string;
  cached: boolean;
  onDownload: () => void;
}) {
  return (
    <div className="mx-auto max-w-3xl">
      <div className="relative overflow-hidden rounded-[22px] border border-white/[0.075] bg-white/[0.042] p-5 shadow-[inset_0_1px_0_rgba(255,255,255,0.05)] sm:p-8">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-[#0a84ff]/[0.12] blur-3xl"
        />
        <div className="relative flex flex-col gap-8 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-lg">
            <span className="grid h-11 w-11 place-items-center rounded-[13px] bg-[#0a84ff] text-white shadow-[0_12px_28px_-14px_rgba(10,132,255,0.9)]">
              <Download className="h-5 w-5" aria-hidden="true" />
            </span>
            <p className="mt-7 font-mono text-[9px] font-medium uppercase tracking-[0.17em] text-[#64b5ff]">
              One-time model download
            </p>
            <h2 className="mt-3 text-3xl font-semibold leading-[1.02] tracking-[-0.045em] text-white sm:text-4xl">
              Bring speech recognition into this tab.
            </h2>
            <p className="mt-4 text-sm leading-6 text-zinc-400">
              Ground Control’s browser demo uses the open-source Phonon-2 Web engine. Download the
              163 MB model once, then every word is transcribed on this device.
            </p>
          </div>

          <div className="w-full shrink-0 lg:w-[260px]">
            <div className="rounded-[16px] border border-white/[0.07] bg-black/20 p-4">
              <div className="flex items-center justify-between text-[11px]">
                <span className="text-zinc-500">Download</span>
                <span className="font-medium text-zinc-200">163 MB</span>
              </div>
              <div className="mt-3 flex items-center justify-between text-[11px]">
                <span className="text-zinc-500">Storage</span>
                <span className="font-medium text-zinc-200">Browser cache</span>
              </div>
              <div className="mt-3 flex items-center justify-between text-[11px]">
                <span className="text-zinc-500">Inference</span>
                <span className="font-medium text-[#7ec0ff]">On this device</span>
              </div>
            </div>
            <button
              type="button"
              onClick={onDownload}
              className="mt-3 inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-full bg-[#0a84ff] px-5 text-[13px] font-semibold text-white shadow-[0_14px_32px_-16px_rgba(10,132,255,0.9)] transition-all hover:-translate-y-0.5 hover:bg-[#2a94ff] active:translate-y-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#409cff] focus-visible:ring-offset-2 focus-visible:ring-offset-[#14161b]"
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              {cached ? "Load cached model" : "Download 163 MB model"}
            </button>
            <p className="mt-3 text-center text-[9px] leading-4 text-zinc-500">
              Audio never leaves this tab. The model is fetched from Hugging Face and cached by your
              browser.
            </p>
          </div>
        </div>

        <div className="relative mt-8 grid gap-2.5 border-t border-white/[0.06] pt-5 sm:grid-cols-3">
          {[
            ["Runtime", boot ? boot.build.replace("pkg-", "WASM · ") : "Checking…", Cpu],
            ["Device", device, Sparkles],
            ["Weights", "Phonon-2 · CC BY 4.0", HardDrive],
          ].map(([label, value, Icon]) => (
            <div key={String(label)} className="flex items-center gap-3 rounded-[13px] bg-white/[0.025] p-3">
              <Icon className="h-4 w-4 shrink-0 text-[#64b5ff]" aria-hidden="true" />
              <div className="min-w-0">
                <p className="font-mono text-[7px] uppercase tracking-[0.13em] text-zinc-500">
                  {label as string}
                </p>
                <p className="mt-0.5 truncate text-[10px] font-medium text-zinc-200">
                  {value as string}
                </p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function PreparingPanel({
  phase,
  download,
  unpack,
}: {
  phase: DemoPhase;
  download: ModelDownloadProgress;
  unpack: PhononProgress | null;
}) {
  const downloading = phase === "downloading";
  const fraction = downloading
    ? Math.min(1, download.loaded / Math.max(1, download.total))
    : unpack?.total
      ? Math.min(1, unpack.done / unpack.total)
      : 0.08;
  const title =
    phase === "downloading"
      ? download.loaded > 0
        ? "Downloading the model"
        : "Preparing the download"
      : phase === "loading"
        ? "Unpacking locally"
        : "Choosing the fastest engine";
  const detail = downloading
    ? `${formatMB(download.loaded)} of ${formatMB(download.total)}${download.bytesPerSecond ? ` · ${formatMB(download.bytesPerSecond)}/s` : ""}`
    : phase === "loading"
      ? unpack?.total
        ? `${unpack.stage} · ${Math.round((unpack.done / unpack.total) * 100)}%`
        : "Preparing the on-device runtime…"
      : "Probing WebGPU, WebGL 2, and CPU once for this device.";

  return (
    <div className="mx-auto flex min-h-[410px] max-w-2xl flex-col justify-center">
      <div className="rounded-[22px] border border-white/[0.075] bg-white/[0.042] p-6 shadow-[inset_0_1px_0_rgba(255,255,255,0.05)] sm:p-8">
        <div className="flex items-center gap-4">
          <span className="grid h-12 w-12 shrink-0 place-items-center rounded-[14px] bg-[#0a84ff]/15 text-[#64b5ff]">
            <span className="h-5 w-5 animate-spin rounded-full border-2 border-current border-t-transparent" />
          </span>
          <div>
            <p className="font-mono text-[9px] font-medium uppercase tracking-[0.16em] text-[#64b5ff]">
              {downloading ? "Downloading once" : "Local setup"}
            </p>
            <h2 className="mt-1 text-xl font-semibold tracking-[-0.03em] text-white">{title}</h2>
            <p className="mt-1 text-[12px] text-zinc-500">{detail}</p>
          </div>
        </div>

        <div className="mt-8">
          <div className="flex items-center justify-between font-mono text-[8px] uppercase tracking-[0.13em] text-zinc-500">
            <span>{downloading ? "Network" : phase === "loading" ? "Weights" : "Compute"}</span>
            <span>{fraction > 0 ? `${Math.round(fraction * 100)}%` : "Starting"}</span>
          </div>
          <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/[0.065]">
            <motion.div
              className="h-full rounded-full bg-gradient-to-r from-[#0a84ff] to-[#64d2ff]"
              animate={{ width: `${Math.max(4, fraction * 100)}%` }}
              transition={{ type: "spring", bounce: 0, duration: 0.4 }}
            />
          </div>
        </div>

        <div className="mt-7 flex items-start gap-3 rounded-[14px] border border-white/[0.06] bg-black/20 p-4">
          <LockKeyhole className="mt-0.5 h-4 w-4 shrink-0 text-[#64b5ff]" aria-hidden="true" />
          <p className="text-[11px] leading-5 text-zinc-400">
            The model is cached after this download. Future visits load it from browser storage. No
            audio is uploaded during transcription.
          </p>
        </div>
      </div>
    </div>
  );
}

function ReadyDashboard({
  listening,
  busySample,
  feedback,
  level,
  transcript,
  partial,
  lastRun,
  engine,
  micError,
  onToggleMic,
  onSample,
  onClear,
  onCopy,
}: {
  listening: boolean;
  busySample: boolean;
  feedback: Feedback;
  level: number;
  transcript: string;
  partial: string;
  lastRun: LastRun | null;
  engine: EngineState;
  micError: string | null;
  onToggleMic: () => void;
  onSample: () => void;
  onClear: () => void;
  onCopy: () => void;
}) {
  const barsMode = listening ? "recording" : busySample ? "processing" : feedback === "done" ? "done" : "idle";
  const title = listening
    ? "Listening"
    : busySample
      ? "Transcribing on your device"
      : feedback === "done"
        ? "Transcript ready"
        : "Ready to dictate";
  const detail = listening
    ? "Speak naturally. Pause briefly to finish a sentence."
    : busySample
      ? "Decoding and running Phonon-2 Web locally…"
      : feedback === "done"
        ? "Your words stayed in this browser tab."
        : "Use your microphone or try the built-in sample clip.";
  const hasText = Boolean(transcript || partial);

  return (
    <div className="grid gap-3">
      <section className="overflow-hidden rounded-[22px] border border-white/[0.075] bg-white/[0.042] shadow-[inset_0_1px_0_rgba(255,255,255,0.05)]">
        <div className="flex items-center gap-4 px-4 py-5 sm:px-6">
          <button
            type="button"
            onClick={onToggleMic}
            disabled={busySample}
            aria-label={listening ? "Stop microphone" : "Start microphone"}
            className={`grid h-12 w-16 shrink-0 place-items-center rounded-[15px] border transition-all active:scale-[0.97] disabled:opacity-40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#409cff] ${
              listening
                ? "border-[#0a84ff]/60 bg-[#0a84ff]/[0.17] shadow-[inset_0_1px_0_rgba(255,255,255,0.1),0_0_0_4px_rgba(10,132,255,0.08)]"
                : "border-white/[0.08] bg-black/25 hover:bg-white/[0.055]"
            }`}
          >
            <VoiceBars mode={barsMode} level={level} size={36} />
          </button>

          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <h2 className="text-[18px] font-semibold tracking-[-0.025em] text-white">{title}</h2>
              {listening && <span className="h-2 w-2 animate-pulse rounded-full bg-[#ff453a]" />}
            </div>
            <p className="mt-1 text-[12px] text-zinc-400">{detail}</p>
          </div>

          <div className="hidden items-center gap-2 sm:flex">
            <span className="rounded-full border border-[#0a84ff]/25 bg-[#0a84ff]/[0.08] px-3 py-1.5 text-[10px] font-medium text-[#64b5ff]">
              Phonon-2 Web
            </span>
            <span className="rounded-full border border-white/[0.07] bg-white/[0.03] px-3 py-1.5 font-mono text-[8px] uppercase tracking-[0.11em] text-zinc-400">
              {engine.backend ? BACKEND_LABEL[engine.backend] : "Auto"}
            </span>
          </div>
        </div>

        <div className="border-t border-white/[0.055] px-4 pb-5 pt-4 sm:px-6">
          <div className="mb-2.5 flex min-h-7 items-center justify-between gap-3">
            <h3 className="font-mono text-[9px] font-medium uppercase tracking-[0.16em] text-zinc-500">
              {listening ? "Live transcript" : "Transcript"}
            </h3>
            {hasText && (
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={onCopy}
                  className="inline-flex h-7 items-center gap-1.5 rounded-full px-2.5 text-[10px] text-zinc-400 hover:bg-white/[0.05] hover:text-white"
                >
                  <Copy className="h-3 w-3" aria-hidden="true" /> Copy
                </button>
                <button
                  type="button"
                  onClick={onClear}
                  className="inline-flex h-7 items-center rounded-full px-2.5 text-[10px] text-zinc-500 hover:bg-white/[0.05] hover:text-white"
                >
                  Clear
                </button>
              </div>
            )}
          </div>

          <div
            aria-live="polite"
            className="min-h-[148px] whitespace-pre-wrap break-words text-[17px] leading-8 tracking-[-0.01em] text-zinc-100 sm:min-h-[170px] sm:text-[19px]"
          >
            {transcript || partial ? (
              <>
                {transcript}
                {transcript && partial ? " " : ""}
                {partial && <span className="text-[#7ec0ff]">{partial}</span>}
                {listening && <span className="ml-1 inline-block h-5 w-[2px] animate-pulse bg-[#409cff] align-middle" />}
              </>
            ) : (
              <p className="max-w-md text-sm leading-6 text-zinc-500">
                {listening
                  ? "Start speaking. Partial words will appear here while the model listens."
                  : "Your local transcript will appear here. Try the sample clip if you do not want to use your microphone."}
              </p>
            )}
          </div>

          {lastRun && !listening && (
            <p className="mt-3 font-mono text-[8px] uppercase tracking-[0.1em] text-zinc-500">
              {lastRun.durationSeconds.toFixed(1)} s {lastRun.label} · {formatMs(lastRun.totalMs)} ·{" "}
              {lastRun.realtimeX.toFixed(1)}× realtime on {BACKEND_LABEL[lastRun.backend]}
            </p>
          )}
        </div>

        <div className="flex flex-col gap-2 border-t border-white/[0.055] bg-black/15 p-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={onToggleMic}
              disabled={busySample}
              className={`inline-flex min-h-10 items-center gap-2 rounded-full px-4 text-[11px] font-semibold transition-colors disabled:opacity-40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#409cff] ${
                listening
                  ? "bg-[#ff453a] text-white hover:bg-[#ff6257]"
                  : "bg-[#0a84ff] text-white shadow-[0_10px_24px_-14px_rgba(10,132,255,0.9)] hover:bg-[#2a94ff]"
              }`}
            >
              {listening ? <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" /> : <Mic className="h-3.5 w-3.5" aria-hidden="true" />}
              {listening ? "Stop listening" : "Use microphone"}
            </button>
            <button
              type="button"
              onClick={onSample}
              disabled={listening || busySample}
              className="inline-flex min-h-10 items-center gap-2 rounded-full border border-white/[0.08] bg-white/[0.04] px-4 text-[11px] font-medium text-zinc-300 transition-colors hover:bg-white/[0.075] hover:text-white disabled:opacity-40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#409cff]"
            >
              {busySample ? (
                <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" />
              ) : (
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              {busySample ? "Transcribing…" : "Try sample clip"}
            </button>
          </div>
          <p className="flex items-center gap-1.5 text-[9px] text-zinc-500">
            <LockKeyhole className="h-3 w-3 text-[#64b5ff]" aria-hidden="true" />
            Microphone audio stays in this tab
          </p>
        </div>
      </section>

      {micError && (
        <div className="rounded-[14px] border border-[#ff9f0a]/20 bg-[#ff9f0a]/[0.07] px-4 py-3 text-[11px] leading-5 text-[#ffd684]">
          {micError}
        </div>
      )}

      <div className="grid grid-cols-3 gap-2.5">
        {[
          ["Speech", "Phonon-2 Web", "On this device"],
          [
            "Compute",
            engine.backend ? BACKEND_LABEL[engine.backend] : "Auto",
            engine.backendReason || "Fastest available backend",
          ],
          ["Weights", `${engine.weightsMB.toFixed(0)} MB`, `Unpacked in ${formatMs(engine.unpackMs)}`],
        ].map(([label, value, status]) => (
          <div
            key={label}
            className="min-w-0 rounded-[15px] border border-white/[0.065] bg-white/[0.026] px-3.5 py-3"
          >
            <p className="font-mono text-[7px] uppercase tracking-[0.14em] text-zinc-500">{label}</p>
            <p className="mt-2 truncate text-[11px] font-medium text-zinc-200">{value}</p>
            <p className="mt-0.5 truncate text-[9px] text-zinc-500">{status}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

/** Standalone popup experience for the local Phonon-2 Web demo. */
export function BrowserDemoPage() {
  const [phase, setPhase] = useState<DemoPhase>("starting");
  const [cached, setCached] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [download, setDownload] = useState<ModelDownloadProgress>({
    loaded: 0,
    total: PHONON_MODEL_SIZE,
    bytesPerSecond: 0,
  });
  const [unpack, setUnpack] = useState<PhononProgress | null>(null);
  const [engine, setEngine] = useState<EngineState>({
    boot: null,
    backend: null,
    backendReason: "",
    device: "Checking this browser",
    weightsMB: 0,
    unpackMs: 0,
  });
  const [listening, setListening] = useState(false);
  const [busySample, setBusySample] = useState(false);
  const [feedback, setFeedback] = useState<Feedback>("idle");
  const [level, setLevel] = useState(0);
  const [transcript, setTranscript] = useState("");
  const [partial, setPartial] = useState("");
  const [lastRun, setLastRun] = useState<LastRun | null>(null);
  const [micError, setMicError] = useState<string | null>(null);

  const clientRef = useRef<PhononClient | null>(null);
  const liveRef = useRef<LiveSession | null>(null);

  useEffect(() => {
    let cancelled = false;
    let client: PhononClient | null = null;

    const boot = async () => {
      await prepareCrossOriginIsolation();
      if (cancelled) return;

      client = new PhononClient();
      clientRef.current = client;

      client.on<PhononProgress>("progress", (progress) => {
        setUnpack(progress);
      });
      client.on<PhononLiveEvent>("live", (event) => {
        if (event.finals?.length) {
          setTranscript((previous) =>
            [previous, ...event.finals]
              .filter(Boolean)
              .join(" ")
              .replace(/\s+/g, " ")
              .trim(),
          );
        }
        if (event.partial !== undefined) setPartial(event.partial);
        if (event.done) setPartial("");
      });
      client.on<{ event: "error"; error: string }>("error", (event) => {
        setMicError(event.error);
      });

      const bootInfo = await client.rpc<PhononBootInfo>("boot");
      await client.rpc<{ specs: Record<string, unknown> }>("specs", { disable: [] });
      const modelCached = await isPhononModelCached();
      if (cancelled) return;

      setCached(modelCached);
      setEngine((previous) => ({
        ...previous,
        boot: bootInfo,
        device: describeDevice(bootInfo),
      }));
      setPhase("needs-model");
    };

    void boot().catch((bootError: unknown) => {
      if (cancelled) return;
      setError(bootError instanceof Error ? bootError.message : String(bootError));
      setPhase("error");
    });

    return () => {
      cancelled = true;
      const live = liveRef.current;
      live?.stream.getTracks().forEach((track) => track.stop());
      void live?.context.close().catch(() => {});
      liveRef.current = null;
      client?.rpc("liveStop").catch(() => {});
      client?.dispose();
      clientRef.current = null;
    };
  }, []);

  const startModel = useCallback(async () => {
    const client = clientRef.current;
    if (!client || phase === "downloading" || phase === "loading" || phase === "selecting") return;

    setError(null);
    setPhase("downloading");
    setDownload({ loaded: 0, total: PHONON_MODEL_SIZE, bytesPerSecond: 0 });
    try {
      const model = await fetchPhononModel((progress) => setDownload(progress));
      setCached(true);
      setPhase("loading");
      setUnpack({ stage: "Preparing weights", done: 0, total: 0 });
      const loaded = await client.rpc<PhononLoadResult>(
        "load",
        { bytes: model.bytes },
        [model.bytes],
      );

      setPhase("selecting");
      let choice: BackendName = "cpu";
      let reason = "CPU compatibility mode";
      try {
        const selection = await client.rpc<PhononAutoResult>("auto", { disable: [] });
        choice = selection.choice;
        reason = selection.reason;
      } catch {
        await client.rpc("backend", { name: "cpu" });
      }

      setEngine((previous) => ({
        ...previous,
        backend: choice,
        backendReason: reason,
        weightsMB: loaded.info.weight_bytes / 1_000_000,
        unpackMs: loaded.ms,
      }));
      setPhase("ready");
      setFeedback("idle");
    } catch (modelError) {
      setError(modelError instanceof Error ? modelError.message : String(modelError));
      setPhase("error");
    }
  }, [phase]);

  const stopListening = useCallback(async () => {
    const live = liveRef.current;
    liveRef.current = null;
    setListening(false);
    setLevel(0);
    if (live) {
      live.stream.getTracks().forEach((track) => track.stop());
      live.node.disconnect();
      await live.context.close().catch(() => {});
    }
    try {
      await clientRef.current?.rpc("liveStop");
      setFeedback("done");
    } catch (stopError) {
      setMicError(stopError instanceof Error ? stopError.message : String(stopError));
    }
  }, []);

  const startListening = useCallback(async () => {
    const client = clientRef.current;
    if (!client) return;
    setMicError(null);
    setTranscript("");
    setPartial("");
    setLastRun(null);
    setFeedback("idle");

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: false,
          autoGainControl: true,
        },
      });
      const context = new AudioContext();
      await context.resume();
      await context.audioWorklet.addModule(assetUrl("phonon/mic-worklet.js"));
      const source = context.createMediaStreamSource(stream);
      const node = new AudioWorkletNode(context, "mic-resampler", {
        numberOfInputs: 1,
        numberOfOutputs: 0,
        channelCount: 1,
        channelCountMode: "explicit",
      });
      const channel = new MessageChannel();
      node.port.postMessage({ enginePort: channel.port1 }, [channel.port1]);
      await client.rpc("liveStart", { port: channel.port2 }, [channel.port2]);
      node.port.onmessage = (event: MessageEvent<{ rms?: number }>) => {
        const rms = typeof event.data.rms === "number" ? event.data.rms : 0;
        setLevel(Math.min(1, Math.sqrt(rms) * 2.2));
      };
      source.connect(node);
      liveRef.current = { stream, context, node };
      setListening(true);
    } catch (micFailure) {
      const message = micFailure instanceof Error ? micFailure.message : String(micFailure);
      setMicError(
        `Microphone unavailable: ${message}. You can still use the built-in sample clip below.`,
      );
      setListening(false);
    }
  }, []);

  const toggleMicrophone = useCallback(() => {
    if (listening) void stopListening();
    else void startListening();
  }, [listening, startListening, stopListening]);

  const runSample = useCallback(async () => {
    const client = clientRef.current;
    if (!client || busySample || listening) return;
    setBusySample(true);
    setMicError(null);
    setTranscript("");
    setPartial("");
    setLastRun(null);
    setFeedback("idle");
    try {
      const response = await fetch(assetUrl("phonon/samples/sample.wav"));
      if (!response.ok) throw new Error("The sample clip could not be loaded.");
      const audio = await decodeAudioTo16k(await response.blob());
      const seconds = audio.length / 16_000;
      const result = await client.rpc<PhononTranscription>(
        "transcribe",
        { audio: audio.buffer },
        [audio.buffer],
      );
      setTranscript(result.text || "No speech was detected in the sample.");
      setLastRun({
        label: "sample clip",
        durationSeconds: seconds,
        totalMs: result.timings_ms.total,
        backend: result.backend,
        realtimeX: seconds / (result.timings_ms.total / 1000),
      });
      setEngine((previous) => ({ ...previous, backend: result.backend }));
      setFeedback("done");
    } catch (sampleError) {
      setMicError(sampleError instanceof Error ? sampleError.message : String(sampleError));
    } finally {
      setBusySample(false);
    }
  }, [busySample, listening]);

  const copyTranscript = useCallback(() => {
    const text = [transcript, partial].filter(Boolean).join(" ").trim();
    if (text) void navigator.clipboard.writeText(text);
  }, [partial, transcript]);

  return (
    <DemoShell>
      <div className="grid min-h-[680px] md:grid-cols-[184px_minmax(0,1fr)]">
        <Sidebar />
        <div className="min-w-0">
          <header className="flex h-[68px] items-center justify-between gap-3 border-b border-white/[0.055] px-4 sm:px-6">
            <div className="flex items-center gap-3">
              <span className="md:hidden">
                <TrafficLights />
              </span>
              <div>
                <h1 className="text-[15px] font-semibold tracking-[-0.02em] text-[#f5f5f7] sm:text-[17px]">
                  Browser demo
                </h1>
                <p className="hidden text-[10px] text-zinc-500 sm:block">
                  Private speech recognition, running inside this tab
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <span className="hidden items-center gap-1.5 rounded-full border border-white/[0.07] bg-white/[0.03] px-2.5 py-1.5 font-mono text-[8px] uppercase tracking-[0.11em] text-zinc-400 sm:inline-flex">
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    phase === "ready" ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,199,89,0.65)]" : "bg-[#409cff]"
                  }`}
                />
                {phase === "ready" ? "Local engine ready" : "Private by design"}
              </span>
              <a
                href={sitePath()}
                aria-label="Close browser demo"
                onClick={(event) => {
                  if (window.opener) {
                    event.preventDefault();
                    window.close();
                  }
                }}
                className="grid h-9 w-9 place-items-center rounded-full border border-white/[0.07] bg-white/[0.03] text-zinc-400 hover:bg-white/[0.07] hover:text-white"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </a>
            </div>
          </header>

          <main className="p-3 sm:p-5">
            <AnimatePresence mode="wait">
              <motion.div
                key={phase}
                initial={{ opacity: 0, y: 8, filter: "blur(4px)" }}
                animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                exit={{ opacity: 0, y: -6, filter: "blur(3px)" }}
                transition={{ type: "spring", bounce: 0, duration: 0.38 }}
              >
                {phase === "starting" && (
                  <div className="flex min-h-[420px] flex-col items-center justify-center text-center">
                    <VoiceBars mode="processing" size={48} />
                    <p className="mt-5 text-[13px] font-medium text-zinc-200">Starting the browser engine…</p>
                    <p className="mt-1 text-[11px] text-zinc-500">No model is downloaded until you ask.</p>
                  </div>
                )}

                {phase === "needs-model" && (
                  <ModelIntro
                    boot={engine.boot}
                    device={engine.device}
                    cached={cached}
                    onDownload={startModel}
                  />
                )}

                {(phase === "downloading" || phase === "loading" || phase === "selecting") && (
                  <PreparingPanel phase={phase} download={download} unpack={unpack} />
                )}

                {phase === "ready" && (
                  <ReadyDashboard
                    listening={listening}
                    busySample={busySample}
                    feedback={feedback}
                    level={level}
                    transcript={transcript}
                    partial={partial}
                    lastRun={lastRun}
                    engine={engine}
                    micError={micError}
                    onToggleMic={toggleMicrophone}
                    onSample={() => void runSample()}
                    onClear={() => {
                      setTranscript("");
                      setPartial("");
                      setLastRun(null);
                      setFeedback("idle");
                    }}
                    onCopy={copyTranscript}
                  />
                )}

                {phase === "error" && (
                  <div className="mx-auto flex min-h-[410px] max-w-xl flex-col items-center justify-center text-center">
                    <span className="grid h-12 w-12 place-items-center rounded-full bg-[#ff453a]/10 text-[#ff6961]">
                      <RefreshCw className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <h2 className="mt-5 text-2xl font-semibold tracking-[-0.035em] text-white">
                      The browser engine could not start.
                    </h2>
                    <p className="mt-3 max-w-md text-sm leading-6 text-zinc-400">{error}</p>
                    <button
                      type="button"
                      onClick={() => window.location.reload()}
                      className="mt-6 inline-flex min-h-10 items-center gap-2 rounded-full bg-white px-4 text-[12px] font-semibold text-[#111318]"
                    >
                      <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> Try again
                    </button>
                  </div>
                )}
              </motion.div>
            </AnimatePresence>
          </main>

          <footer className="flex flex-col gap-2 border-t border-white/[0.055] px-4 py-3 text-[9px] leading-4 text-zinc-500 sm:flex-row sm:items-center sm:justify-between sm:px-6">
            <p>
              Browser engine:{" "}
              <a
                href="https://github.com/unvop/phonon-2-web"
                target="_blank"
                rel="noopener noreferrer"
                className="text-zinc-300 underline decoration-white/20 underline-offset-2 hover:text-white"
              >
                Phonon-2 Web
              </a>{" "}
              · Apache-2.0 · Weights:{" "}
              <a
                href="https://huggingface.co/FermionResearch/Phonon-2"
                target="_blank"
                rel="noopener noreferrer"
                className="text-zinc-300 underline decoration-white/20 underline-offset-2 hover:text-white"
              >
                Phonon-2 · CC BY 4.0
              </a>
            </p>
            <a
              href="https://github.com/GautamVhavle/Ground-Control"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-zinc-400 hover:text-white"
            >
              Ground Control on GitHub <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
            </a>
          </footer>
        </div>
      </div>
    </DemoShell>
  );
}
