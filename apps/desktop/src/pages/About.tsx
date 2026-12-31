/** About page - product identity, privacy principles and system diagnostics. */

import { useQuery } from "@tanstack/react-query";
import { m, type Variants } from "framer-motion";
import {
  BrainCircuit,
  CheckCircle2,
  Clock,
  Cpu,
  ExternalLink,
  Gauge,
  Laptop,
  LockKeyhole,
  MemoryStick,
  MonitorCog,
  Scale,
  Server,
  Shield,
  Sparkles,
  WifiOff,
} from "lucide-react";

import { GithubMark } from "@/components/GithubMark";
import { PageHeader } from "@/components/layout/PageHeader";
import { PageShell } from "@/components/layout/PageShell";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import { Spinner } from "@/components/ui/spinner";
import { useAppVersion } from "@/hooks/useAppVersion";
import { LOGO_SRC } from "@/lib/assets";
import { fetchHealth, fetchSystemInfo } from "@/services/http";
import { useConnectionStore } from "@/stores/connection";
import type { SystemInfoResponse } from "@/types/api";

const CARD_VARIANTS: Variants = {
  hidden: { opacity: 0, y: 10 },
  visible: (i: number) => ({
    opacity: 1,
    y: 0,
    transition: { delay: i * 0.045, duration: 0.22, ease: "easeOut" },
  }),
};

/** One third-party component credited in the Licences and attributions section. */
interface LicenceEntry {
  name: string;
  licence: string;
  notice: string;
  links: readonly { label: string; href: string }[];
}

/** Project and third-party components shipped with the app. */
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
    <div className="flex items-center justify-between gap-4 py-1.5 text-[12px]">
      <span className="text-muted-foreground">{label}</span>
      <span
        className={accent ? "font-semibold text-agent-cyan" : "font-medium text-foreground"}
        title={value}
      >
        {value}
      </span>
    </div>
  );
}

/** About page - product identity, principles, diagnostics, license, and community links. */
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
      <PageHeader
        title="About"
        description="Product details, local-first principles and system diagnostics."
      />

      <m.div custom={0} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <section className="relative overflow-hidden rounded-[28px] border border-white/[0.095] bg-[linear-gradient(135deg,rgba(255,255,255,0.075),rgba(255,255,255,0.02)_46%,rgba(10,132,255,0.045))] shadow-[0_28px_80px_rgba(0,0,0,0.32),inset_0_1px_0_rgba(255,255,255,0.075)]">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-20 -top-28 h-80 w-80 rounded-full bg-[#0A84FF]/[0.18] blur-3xl"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-32 left-1/4 h-64 w-64 rounded-full bg-[#64D2FF]/[0.09] blur-3xl"
          />
          <div className="relative flex flex-col gap-7 px-6 py-7 sm:px-8 sm:py-8 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex min-w-0 items-center gap-4 sm:gap-5">
              <div className="grid h-[76px] w-[76px] shrink-0 place-items-center rounded-[22px] border border-white/[0.09] bg-white/[0.055] shadow-[inset_0_1px_0_rgba(255,255,255,0.07),0_14px_36px_rgba(0,0,0,0.25)]">
                <img
                  src={LOGO_SRC}
                  alt="Ground Control logo"
                  className="h-14 w-14 object-contain"
                />
              </div>
              <div className="min-w-0">
                <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-[#64D2FF]">
                  Ground Control for macOS
                </p>
                <h2 className="mt-1 text-[28px] font-semibold tracking-[-0.035em] text-foreground sm:text-[32px]">
                  Ground Control
                </h2>
                <p className="mt-2 max-w-xl text-[13px] leading-6 text-zinc-300/80">
                  Fast, private dictation and a focused voice agent in one native Mac workspace.
                  Your audio and transcripts stay on your device.
                </p>
              </div>
            </div>

            <div className="grid shrink-0 grid-cols-3 divide-x divide-white/[0.08] rounded-[18px] border border-white/[0.09] bg-black/20 px-1 py-3.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)] backdrop-blur-xl lg:w-[336px]">
              <div className="px-4">
                <p className="text-[9px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                  App
                </p>
                <p className="mt-1 font-mono text-[12px] font-semibold text-foreground">
                  {appVersion ? `v${appVersion}` : "v-"}
                </p>
              </div>
              <div className="px-4">
                <p className="text-[9px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                  Service
                </p>
                <p className="mt-1 font-mono text-[11px] font-semibold text-foreground">
                  {health ? `Backend v${health.version}` : "Offline"}
                </p>
              </div>
              <div className="px-4">
                <p className="text-[9px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                  Status
                </p>
                <p className="mt-1 inline-flex items-center gap-1.5 text-[12px] font-semibold text-foreground">
                  <CheckCircle2
                    className={health ? "h-3.5 w-3.5 text-[#30D158]" : "h-3.5 w-3.5 text-zinc-500"}
                    aria-hidden="true"
                  />
                  {health ? "Connected" : "Starting"}
                </p>
              </div>
            </div>
          </div>
          {health && (
            <div className="relative flex flex-wrap items-center gap-2 border-t border-white/[0.065] px-6 py-3 sm:px-8">
              <Badge variant="outline" className="border-white/10 bg-white/[0.03] text-[10px]">
                <Shield className="mr-1 h-3 w-3" aria-hidden="true" />
                Privacy-first
              </Badge>
              <Badge variant="outline" className="border-white/10 bg-white/[0.03] text-[10px]">
                <Clock className="mr-1 h-3 w-3" aria-hidden="true" />
                Uptime {formatUptime(health.uptime_seconds)}
              </Badge>
              {versionMismatch && (
                <p role="status" className="text-[11px] text-amber-200/90">
                  Version mismatch: app v{appVersion} and backend v{health.version} differ.
                </p>
              )}
            </div>
          )}
        </section>
      </m.div>

      <m.div custom={1} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <Card className="border-white/[0.07] bg-white/[0.025] shadow-none">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-[15px] font-semibold tracking-[-0.015em]">
              <Sparkles className="h-4 w-4 text-agent-cyan" aria-hidden="true" />
              Product Principles
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2.5 sm:grid-cols-2">
            {(
              [
                {
                  icon: Shield,
                  title: "Local-first",
                  desc: "Speech recognition and available local models run on this Mac.",
                },
                {
                  icon: WifiOff,
                  title: "Zero telemetry",
                  desc: "No analytics, no crash reports and no background data collection.",
                },
                {
                  icon: BrainCircuit,
                  title: "LLM optional",
                  desc: "Dictation works without an LLM. Add a provider when you want more.",
                },
                {
                  icon: Gauge,
                  title: "Offline-capable",
                  desc: "Core dictation and local polish keep working without internet.",
                },
              ] as const
            ).map(({ icon: Icon, title, desc }) => (
              <div
                key={title}
                className="flex items-start gap-3 rounded-2xl border border-white/[0.06] bg-white/[0.022] px-4 py-3.5"
              >
                <div className="grid h-8 w-8 shrink-0 place-items-center rounded-[10px] border border-agent-cyan/15 bg-agent-cyan/10">
                  <Icon className="h-4 w-4 text-agent-cyan" aria-hidden="true" />
                </div>
                <div>
                  <p className="text-[13px] font-semibold text-foreground">{title}</p>
                  <p className="mt-0.5 text-[11.5px] leading-5 text-muted-foreground">{desc}</p>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </m.div>

      <m.div custom={2} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <Card className="border-white/[0.07] bg-white/[0.025] shadow-none">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-[15px] font-semibold tracking-[-0.015em]">
              <MonitorCog className="h-4 w-4 text-agent-violet" aria-hidden="true" />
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
              <div className="grid gap-3 lg:grid-cols-3">
                <div className="rounded-2xl border border-white/[0.06] bg-black/15 p-4">
                  <div className="mb-2 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                    <Cpu className="h-3.5 w-3.5" aria-hidden="true" />
                    Platform
                  </div>
                  <StatRow label="OS" value={`${sysInfo.platform.os_name} ${sysInfo.platform.os_build}`} />
                  <StatRow label="Architecture" value={sysInfo.platform.architecture} />
                  <StatRow label="Processor" value={sysInfo.platform.processor.substring(0, 32)} />
                  <StatRow label="CPU Cores" value={String(sysInfo.platform.cpu_count)} />
                  <StatRow label="Hostname" value={sysInfo.platform.hostname} />
                </div>

                <div className="rounded-2xl border border-white/[0.06] bg-black/15 p-4">
                  <div className="mb-2 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                    <MemoryStick className="h-3.5 w-3.5" aria-hidden="true" />
                    Memory & Storage
                  </div>
                  <StatRow label="Total RAM" value={`${sysInfo.platform.total_ram_gb} GB`} />
                  <StatRow
                    label="Backend Memory"
                    value={`${sysInfo.process.memory_mb.toFixed(0)} MB`}
                    accent
                  />
                  <Separator className="my-2 bg-white/[0.06]" />
                  <StatRow label="Disk Free" value={`${sysInfo.disk.free_gb} GB`} />
                  <StatRow label="Disk Total" value={`${sysInfo.disk.total_gb} GB`} />
                  <div className="pt-2">
                    <Progress value={sysInfo.disk.used_percent} className="h-1.5" />
                    <p className="mt-1.5 text-right text-[10px] text-muted-foreground">
                      {sysInfo.disk.used_percent}% used
                    </p>
                  </div>
                </div>

                <div className="rounded-2xl border border-white/[0.06] bg-black/15 p-4">
                  <div className="mb-2 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                    <Server className="h-3.5 w-3.5" aria-hidden="true" />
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
                  {health && <StatRow label="Uptime" value={formatUptime(health.uptime_seconds)} />}
                </div>
              </div>
            ) : (
              <div className="rounded-2xl border border-dashed border-white/10 px-4 py-7 text-center text-sm text-muted-foreground">
                Connect to the backend to view system diagnostics.
              </div>
            )}
          </CardContent>
        </Card>
      </m.div>

      <m.div custom={3} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <div className="grid gap-3 sm:grid-cols-2">
          <a
            href="https://github.com/GautamVhavle/Ground-Control"
            target="_blank"
            rel="noopener noreferrer"
            className="group flex items-center gap-4 rounded-[20px] border border-white/[0.07] bg-white/[0.025] px-5 py-4 transition-colors hover:border-white/[0.14] hover:bg-white/[0.045]"
          >
            <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-white/[0.07] bg-white/[0.045]">
              <GithubMark className="h-5 w-5 text-foreground" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-[12px] font-semibold text-foreground">Source, issues and releases</p>
              <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
                github.com/GautamVhavle/Ground-Control
              </p>
            </div>
            <ExternalLink className="h-3.5 w-3.5 text-muted-foreground transition-colors group-hover:text-foreground" aria-hidden="true" />
          </a>
          <a
            href="https://gautamvhavle.github.io/Ground-Control/"
            target="_blank"
            rel="noopener noreferrer"
            className="group flex items-center gap-4 rounded-[20px] border border-white/[0.07] bg-white/[0.025] px-5 py-4 transition-colors hover:border-white/[0.14] hover:bg-white/[0.045]"
          >
            <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-white/[0.07] bg-white/[0.045]">
              <ExternalLink className="h-5 w-5 text-foreground" aria-hidden="true" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-[12px] font-semibold text-foreground">Website</p>
              <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
                gautamvhavle.github.io/Ground-Control
              </p>
            </div>
            <ExternalLink className="h-3.5 w-3.5 text-muted-foreground transition-colors group-hover:text-foreground" aria-hidden="true" />
          </a>
        </div>
      </m.div>

      <m.div custom={4} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <Card className="border-white/[0.07] bg-white/[0.025] shadow-none">
          <CardHeader className="border-b border-white/[0.06] pb-4">
            <CardTitle className="flex items-center gap-2 text-[15px] font-semibold tracking-[-0.015em]">
              <Scale className="h-4 w-4 text-agent-amber" aria-hidden="true" />
              Licences &amp; attributions
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-x-8 gap-y-6 px-5 py-5 md:grid-cols-2">
            {LICENCE_ENTRIES.map((entry) => (
              <div key={entry.name} className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[12.5px] font-semibold text-foreground">{entry.name}</span>
                  <Badge variant="outline" className="border-white/10 px-1.5 py-0 font-mono text-[9px]">
                    {entry.licence}
                  </Badge>
                </div>
                <p className="mt-1.5 text-[11px] leading-5 text-muted-foreground">{entry.notice}</p>
                <ul className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
                  {entry.links.map((link) => (
                    <li key={link.href}>
                      <a
                        href={link.href}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="inline-flex min-h-8 items-center gap-1 text-[11px] font-medium text-agent-cyan transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                      >
                        {link.label}
                        <ExternalLink className="h-2.5 w-2.5" aria-hidden="true" />
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
            <p className="text-[10px] leading-5 text-muted-foreground md:col-span-2">
              The full text is in resources/THIRD_PARTY_NOTICES.txt in the install folder.
            </p>
          </CardContent>
        </Card>
      </m.div>

      <m.div custom={5} initial="hidden" animate="visible" variants={CARD_VARIANTS}>
        <footer
          aria-labelledby="about-footer-title"
          className="relative overflow-hidden rounded-[24px] border border-white/[0.075] bg-[linear-gradient(135deg,rgba(255,255,255,0.055),rgba(255,255,255,0.015))] px-5 py-5 shadow-[inset_0_1px_0_rgba(255,255,255,0.05)] sm:px-6 sm:py-6"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-10 -top-16 h-40 w-40 rounded-full bg-[#0A84FF]/[0.1] blur-3xl"
          />
          <div className="relative flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex min-w-0 items-center gap-4">
              <div className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl border border-white/[0.09] bg-white/[0.05] shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]">
                <img
                  src={LOGO_SRC}
                  alt=""
                  aria-hidden="true"
                  draggable={false}
                  className="h-8 w-8 object-contain"
                />
              </div>
              <div className="min-w-0">
                <p
                  id="about-footer-title"
                  className="text-[10px] font-semibold uppercase tracking-[0.18em] text-zinc-500"
                >
                  Built with intent
                </p>
                <h2 className="mt-1 text-[18px] font-semibold tracking-[-0.025em] text-zinc-100">
                  A quiet voice layer for your Mac
                </h2>
                <p className="mt-1 max-w-lg text-[11.5px] leading-5 text-zinc-400">
                  Ground Control is free and open source under the MIT License. Local processing
                  stays private by default, with cloud features only when you choose them.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap gap-2 lg:max-w-[390px] lg:justify-end">
              {[
                { icon: Laptop, label: "Apple silicon" },
                { icon: LockKeyhole, label: "Private by default" },
                { icon: CheckCircle2, label: "Open source" },
              ].map(({ icon: Icon, label }) => (
                <span
                  key={label}
                  className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.075] bg-black/15 px-3 py-1.5 text-[10px] font-medium text-zinc-300"
                >
                  <Icon className="h-3 w-3 text-[#64D2FF]" aria-hidden="true" />
                  {label}
                </span>
              ))}
            </div>
          </div>
          <div className="relative mt-5 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.065] pt-4 text-[10px] text-zinc-500">
            <span>Ground Control {appVersion ? `v${appVersion}` : "v-"}</span>
            <a
              href="https://github.com/GautamVhavle/Ground-Control"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-md text-zinc-400 transition-colors hover:text-zinc-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <GithubMark className="h-3 w-3" />
              Built in the open
              <ExternalLink className="h-2.5 w-2.5" aria-hidden="true" />
            </a>
          </div>
        </footer>
      </m.div>
    </PageShell>
  );
}
