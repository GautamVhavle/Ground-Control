/**
 * About page - product identity and system diagnostics.
 */

import { useQuery } from "@tanstack/react-query";
import { m, type Variants } from "framer-motion";
import {
  Shield,
  Cpu,
  MemoryStick,
  MonitorCog,
  WifiOff,
  BrainCircuit,
  Gauge,
  Server,
  ExternalLink,
  Clock,
  Scale,
} from "lucide-react";

import { useAppVersion } from "@/hooks/useAppVersion";
import { fetchHealth, fetchSystemInfo } from "@/services/http";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Progress } from "@/components/ui/progress";
import { Spinner } from "@/components/ui/spinner";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";
import { GithubMark } from "@/components/GithubMark";
import { LOGO_SRC } from "@/lib/assets";
import { useConnectionStore } from "@/stores/connection";
import type { SystemInfoResponse } from "@/types/api";

const CARD_VARIANTS: Variants = {
  hidden: { opacity: 0, y: 12 },
  visible: (i: number) => ({
    opacity: 1,
    y: 0,
    transition: { delay: i * 0.06, duration: 0.25, ease: "easeOut" },
  }),
};

/** One third-party component credited in the Licences & attributions section. */
interface LicenceEntry {
  /** Component name. */
  name: string;
  /** SPDX-style licence label shown as a badge. */
  licence: string;
  /** Attribution and modification notice. */
  notice: string;
  /** External links; the first one is the component's home. */
  links: readonly { label: string; href: string }[];
}

/** Project and third-party components shipped with the app; keep in sync with THIRD_PARTY_NOTICES.txt. */
const LICENCE_ENTRIES: readonly LicenceEntry[] = [
  {
    name: "Ground Control",
    licence: "MIT",
    notice:
      "The Ground Control application and its source code are free and open source under the MIT License.",
    links: [
      {
        label: "MIT License",
        href: "https://github.com/GautamVhavle/Ground-Control/blob/main/LICENSE",
      },
    ],
  },
  {
    name: "Phonon 2.5 English and Phonon-2",
    licence: "CC-BY-4.0",
    notice:
      "By Fermion Research, derived from NVIDIA parakeet-tdt-0.6b-v3 (CC-BY-4.0). " +
      "The model has been modified and quantised.",
    links: [
      { label: "Phonon 2.5 English", href: "https://huggingface.co/FermionResearch/Phonon-2.5-English" },
      { label: "Phonon-2 on Hugging Face", href: "https://huggingface.co/FermionResearch/Phonon-2" },
      {
        label: "NVIDIA parakeet-tdt-0.6b-v3",
        href: "https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3",
      },
      { label: "CC-BY-4.0 licence", href: "https://creativecommons.org/licenses/by/4.0/" },
    ],
  },
  {
    name: "fermion-research",
    licence: "Apache-2.0",
    notice: "Inference runtime for Phonon, used in an isolated worker process.",
    links: [{ label: "Phonon on GitHub", href: "https://github.com/fermionresearch/phonon" }],
  },
  {
    name: "PyTorch",
    licence: "BSD-3-Clause",
    notice: "Used only inside the isolated Phonon worker process.",
    links: [{ label: "pytorch.org", href: "https://pytorch.org/" }],
  },
  {
    name: "Kokoro-82M (voice model)",
    licence: "Apache-2.0",
    notice:
      "By hexgrad. The 8-bit quantised ONNX export and the voices pack run locally in the " +
      "isolated Voice Agent worker process.",
    links: [
      { label: "Kokoro-82M on Hugging Face", href: "https://huggingface.co/hexgrad/Kokoro-82M" },
      { label: "kokoro-onnx on GitHub", href: "https://github.com/thewh1teagle/kokoro-onnx" },
    ],
  },
  {
    name: "espeak-ng and phonemizer",
    licence: "GPL-3.0",
    notice:
      "Turn text into phonemes for the voice model. They ship unmodified inside the separate " +
      "voice worker program and are never loaded by the main app. Licence texts and a source " +
      "offer are in the voice-worker folder of the install directory.",
    links: [
      { label: "espeak-ng on GitHub", href: "https://github.com/espeak-ng/espeak-ng" },
      { label: "phonemizer on GitHub", href: "https://github.com/bootphon/phonemizer" },
      { label: "GPL-3.0 licence", href: "https://www.gnu.org/licenses/gpl-3.0.html" },
    ],
  },
];

/** Format an uptime duration in seconds to a human-readable string. */
function formatUptime(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const min = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  if (h > 0) return `${h}h ${min}m ${s}s`;
  if (min > 0) return `${min}m ${s}s`;
  return `${s}s`;
}

/** Stat row used inside diagnostic cards. */
function StatRow({
  label,
  value,
  accent = false,
}: {
  label: string;
  value: string;
  accent?: boolean;
}): React.JSX.Element {
  return (
    <div className="flex items-center justify-between py-1">
      <span className="text-muted-foreground">{label}</span>
      <span className={accent ? "font-medium text-accent" : "text-foreground"}>{value}</span>
    </div>
  );
}

/** About page - product info, system diagnostics, license, and contact. */
export function About(): React.JSX.Element {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const status = useConnectionStore((s) => s.status);
  const { version: appVersion } = useAppVersion();

  const { data: health } = useQuery({
    queryKey: ["health", backendUrl],
    queryFn: () => fetchHealth(backendUrl),
    enabled: status === "connected",
  });

  const { data: sysInfo, isLoading: sysLoading } = useQuery<SystemInfoResponse>({
    queryKey: ["system-info", backendUrl],
    queryFn: () => fetchSystemInfo(backendUrl),
    enabled: status === "connected",
  });

  const versionMismatch = !!appVersion && !!health && appVersion !== health.version;

  return (
    <PageShell spacing="relaxed">
      {/* Page header */}
      <PageHeader title="About" description="Product information and system diagnostics" />

      {/* Hero identity card */}
      <m.div custom={0} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <Card className="overflow-hidden border-accent/20">
          <div className="absolute inset-0 bg-gradient-to-br from-accent/5 via-transparent to-transparent pointer-events-none" />
          <CardContent className="relative flex items-center gap-6 py-8 px-6">
            <img
              src={LOGO_SRC}
              alt="Ground Control logo"
              className="h-20 w-20 shrink-0 rounded-2xl shadow-lg shadow-accent/10"
            />
            <div className="flex-1 min-w-0">
              <h2 className="text-2xl font-bold tracking-tight text-foreground">Ground Control</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Open-source, local-first AI transcription for Windows and macOS.
                <br />
                Speak anywhere. Instant results. Zero cloud.
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Badge variant="secondary" className="font-mono text-xs">
                  {appVersion ? `v${appVersion}` : "v-"}
                </Badge>
                {health && (
                  <Badge variant="secondary" className="font-mono text-xs">
                    Backend v{health.version}
                  </Badge>
                )}
                <Badge variant="outline" className="flex items-center gap-1 text-xs">
                  <Shield className="h-3 w-3" />
                  Privacy-first
                </Badge>
                {health && (
                  <Badge variant="outline" className="flex items-center gap-1 text-xs">
                    <Clock className="h-3 w-3" />
                    Uptime {formatUptime(health.uptime_seconds)}
                  </Badge>
                )}
              </div>
              {versionMismatch && (
                <p role="status" className="mt-2 text-xs text-muted-foreground">
                  Version mismatch: app v{appVersion} and backend v{health.version} differ.
                </p>
              )}
            </div>
          </CardContent>
        </Card>
      </m.div>

      {/* ── Product Principles ────────────────────────────────── */}
      <m.div custom={1} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base">Product Principles</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 text-sm">
            {(
              [
                {
                  icon: Shield,
                  title: "Local-first",
                  desc: "All processing happens on your device. Nothing leaves your machine.",
                },
                {
                  icon: WifiOff,
                  title: "Zero telemetry",
                  desc: "No analytics, no crash reports, no data collection - ever.",
                },
                {
                  icon: BrainCircuit,
                  title: "LLM optional",
                  desc: "The app works fully without any language model installed.",
                },
                {
                  icon: Gauge,
                  title: "Offline-capable",
                  desc: "All core features work without an internet connection.",
                },
              ] as const
            ).map(({ icon: Icon, title, desc }) => (
              <div key={title} className="flex items-start gap-3">
                <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent/10">
                  <Icon className="h-3.5 w-3.5 text-accent" />
                </div>
                <div>
                  <span className="font-medium text-foreground">{title}</span>
                  <span className="ml-1.5 text-muted-foreground">{desc}</span>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </m.div>

      {/* System Diagnostics */}
      <m.div custom={2} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <MonitorCog className="h-4 w-4 text-accent" />
              System Diagnostics
            </CardTitle>
          </CardHeader>
          <CardContent>
            {sysLoading ? (
              <div className="flex items-center gap-3 py-6">
                <Spinner size={16} />
                <span className="text-sm text-muted-foreground">Fetching system info…</span>
              </div>
            ) : sysInfo ? (
              <div className="grid gap-4 sm:grid-cols-2">
                {/* Platform info */}
                <div className="space-y-1 rounded-lg border border-border/50 bg-surface/50 p-4">
                  <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    <Cpu className="h-3.5 w-3.5" />
                    Platform
                  </div>
                  <StatRow label="OS" value={`${sysInfo.platform.os_name} ${sysInfo.platform.os_build}`} />
                  <StatRow label="Architecture" value={sysInfo.platform.architecture} />
                  <StatRow label="Processor" value={sysInfo.platform.processor.substring(0, 40)} />
                  <StatRow label="CPU Cores" value={String(sysInfo.platform.cpu_count)} />
                  <StatRow label="Hostname" value={sysInfo.platform.hostname} />
                </div>

                {/* Memory & storage */}
                <div className="space-y-1 rounded-lg border border-border/50 bg-surface/50 p-4">
                  <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    <MemoryStick className="h-3.5 w-3.5" />
                    Memory & Storage
                  </div>
                  <StatRow label="Total RAM" value={`${sysInfo.platform.total_ram_gb} GB`} />
                  <StatRow
                    label="Backend Memory"
                    value={`${sysInfo.process.memory_mb.toFixed(0)} MB`}
                    accent
                  />
                  <Separator className="my-1.5" />
                  <StatRow label="Disk Free" value={`${sysInfo.disk.free_gb} GB`} />
                  <StatRow label="Disk Total" value={`${sysInfo.disk.total_gb} GB`} />
                  <div className="pt-1">
                    <Progress value={sysInfo.disk.used_percent} className="h-1.5" />
                    <p className="mt-1 text-right text-xs text-muted-foreground">
                      {sysInfo.disk.used_percent}% used
                    </p>
                  </div>
                </div>

                {/* Backend process */}
                <div className="space-y-1 rounded-lg border border-border/50 bg-surface/50 p-4">
                  <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    <Server className="h-3.5 w-3.5" />
                    Backend Process
                  </div>
                  <StatRow label="PID" value={String(sysInfo.process.pid)} />
                  <StatRow
                    label="Working Set"
                    value={`${sysInfo.process.memory_mb.toFixed(0)} MB`}
                    accent
                  />
                  <StatRow label="Python" value={sysInfo.platform.python_version} />
                  <StatRow label="App Version" value={sysInfo.app_version} />
                  {health && (
                    <StatRow label="Uptime" value={formatUptime(health.uptime_seconds)} />
                  )}
                </div>
              </div>
            ) : (
              <p className="py-4 text-center text-sm text-muted-foreground">
                Connect to the backend to view system diagnostics.
              </p>
            )}
          </CardContent>
        </Card>
      </m.div>

      {/* Open source and community */}
      <m.div custom={3} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <Card>
          <CardContent className="py-6">
            <div className="space-y-4">
              <div className="flex items-center gap-3">
                <GithubMark className="h-5 w-5 text-accent" />
                <div>
                  <p className="text-sm text-muted-foreground">Source code, issues and releases</p>
                  <a
                    href="https://github.com/GautamVhavle/Ground-Control"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-sm font-semibold text-accent hover:text-accent/80 transition-colors inline-flex items-center gap-1"
                  >
                    github.com/GautamVhavle/Ground-Control
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                </div>
              </div>
              <div className="flex items-center gap-3">
                <ExternalLink className="h-5 w-5 text-accent" />
                <div>
                  <p className="text-sm text-muted-foreground">Website</p>
                  <a
                    href="https://gautamvhavle.github.io/Ground-Control/"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-sm font-semibold text-accent hover:text-accent/80 transition-colors inline-flex items-center gap-1"
                  >
                    gautamvhavle.github.io/Ground-Control
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>
      </m.div>

      {/* Licences & attributions */}
      <m.div custom={4} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <Scale className="h-4 w-4 text-accent" />
              Licences &amp; attributions
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 text-sm">
            {LICENCE_ENTRIES.map((entry) => (
              <div key={entry.name} className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-foreground">{entry.name}</span>
                  <Badge variant="outline" className="font-mono text-xs">
                    {entry.licence}
                  </Badge>
                </div>
                <p className="text-muted-foreground">{entry.notice}</p>
                <ul className="flex flex-wrap gap-x-4 gap-y-1">
                  {entry.links.map((link) => (
                    <li key={link.href}>
                      <a
                        href={link.href}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="inline-flex min-h-11 items-center gap-1 rounded-sm text-accent transition-colors hover:text-accent/80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                      >
                        {link.label}
                        <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
            <p className="text-xs text-muted-foreground">
              The full text is in resources\THIRD_PARTY_NOTICES.txt in the install folder.
            </p>
          </CardContent>
        </Card>
      </m.div>

      {/* Open-source footer */}
      <m.div custom={5} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <div className="flex flex-col items-center gap-2 rounded-xl border border-border/30 bg-surface/40 py-5">
          <img
            src={LOGO_SRC}
            alt=""
            aria-hidden="true"
            draggable={false}
            className="h-8 w-8 rounded-lg opacity-80"
          />
          <p className="text-xs text-muted-foreground/70">
            Ground Control is free and open source under the MIT License.
          </p>
        </div>
      </m.div>

    </PageShell>
  );
}

