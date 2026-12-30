import {
  LayoutDashboard,
  Sparkles,
  Mic,
  BrainCircuit,
  Layers,
  Languages,
  History,
  AudioLines,
  Volume2,
  Settings,
  ChevronDown,
  MoreHorizontal,
  type LucideIcon,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";

import { NavItem } from "@/components/layout/NavItem";
import { preloadPage } from "@/components/layout/pageRegistry";
import { useAppVersion } from "@/hooks/useAppVersion";
import { LOGO_SRC } from "@/lib/assets";
import { isMacOS } from "@/lib/platform";
import { useNavigationStore, type PageId } from "@/stores/navigation";

interface NavEntry {
  id: PageId;
  label: string;
  icon: LucideIcon;
}

const NAV_ITEMS: NavEntry[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "ask-ai", label: "Ask AI", icon: Sparkles },
  { id: "voice", label: "Voice Agent", icon: AudioLines },
  { id: "speech-models", label: "Models", icon: Mic },
  { id: "modes", label: "Transformations", icon: Layers },
  { id: "history", label: "History", icon: History },
];

const BOTTOM_NAV_ITEMS: NavEntry[] = [
  { id: "settings", label: "Settings", icon: Settings },
];

const MORE_NAV_ITEMS: NavEntry[] = [
  { id: "llms", label: "AI Providers", icon: BrainCircuit },
  { id: "audio", label: "Audio & Mic", icon: Volume2 },
  { id: "translation", label: "Translation", icon: Languages },
];

/** Tiny window-control button rendered inside the sidebar header. */
function WinBtn({
  onClick,
  label,
  danger = false,
  children,
}: {
  onClick: () => void;
  label: string;
  danger?: boolean;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      className={[
        "flex h-5 w-5 items-center justify-center rounded-full transition-colors duration-100",
        danger
          ? "bg-red-500/30 text-red-400 hover:bg-red-500 hover:text-white"
          : "bg-white/[0.06] text-muted-foreground/50 hover:bg-white/[0.12] hover:text-foreground",
      ].join(" ")}
    >
      {children}
    </button>
  );
}

export function Sidebar() {
  const { currentPage, navigate } = useNavigationStore();
  const [isMaximized, setIsMaximized] = useState(false);
  const { version, isLoading: versionLoading } = useAppVersion();
  const win = isTauri() ? getCurrentWindow() : null;
  // macOS uses the native traffic lights inset into the drag region instead of custom buttons.
  const isMac = isMacOS();
  const [moreOpen, setMoreOpen] = useState(false);

  useEffect(() => {
    setMoreOpen(MORE_NAV_ITEMS.some((item) => item.id === currentPage));
  }, [currentPage]);

  useEffect(() => {
    if (isMac || !win) return;
    let disposed = false;
    let unlisten: (() => void) | undefined;
    void win.isMaximized().then(setIsMaximized).catch(() => {});
    win
      .onResized(() => void win.isMaximized().then(setIsMaximized).catch(() => {}))
      .then((fn) => { if (disposed) fn(); else unlisten = fn; })
      .catch(() => {});
    return () => { disposed = true; unlisten?.(); };
  }, [win, isMac]);

  const minimize = useCallback(() => { void win?.minimize().catch(() => {}); }, [win]);
  const toggleMaximize = useCallback(
    () => { if (win) void (isMaximized ? win.unmaximize() : win.maximize()).catch(() => {}); },
    [win, isMaximized],
  );
  const close = useCallback(() => { void win?.close().catch(() => {}); }, [win]);

  return (
    <nav
      className="flex h-full w-[196px] shrink-0 flex-col glass-sidebar"
      aria-label="Application navigation"
    >
      {isMac && <div data-tauri-drag-region className="absolute top-0 h-9 w-[196px]" />}
      {/* Logo row - also the window drag region */}
      <div
        className={[
          "flex shrink-0 items-center gap-2.5 select-none",
          isMac ? "h-[82px] px-4 pt-7" : "h-16 px-3",
        ].join(" ")}
        data-tauri-drag-region
      >
        <img
          src={LOGO_SRC}
          alt="Ground Control"
          className="h-7 w-7 shrink-0 object-contain pointer-events-none"
          draggable={false}
        />
        <span className="brand-wordmark pointer-events-none">
          Ground Control
        </span>

        {/* Window controls - right side of logo row, not in drag region (Windows only) */}
        {!isMac && win && (
          <div className="ml-auto flex items-center gap-1.5">
            <WinBtn onClick={minimize} label="Minimise">
            <svg width="6" height="1" viewBox="0 0 6 1" fill="none" aria-hidden>
              <rect width="6" height="1" rx="0.5" fill="currentColor" />
            </svg>
          </WinBtn>
            <WinBtn onClick={toggleMaximize} label={isMaximized ? "Restore" : "Maximise"}>
              {isMaximized ? (
                <svg width="7" height="7" viewBox="0 0 7 7" fill="none" aria-hidden>
                  <rect x="2" y="0.5" width="4.5" height="4.5" rx="0.75" stroke="currentColor" strokeWidth="1" />
                  <path d="M0.5 2.5v3a1 1 0 0 0 1 1h3" stroke="currentColor" strokeWidth="1" strokeLinecap="round" />
                </svg>
              ) : (
                <svg width="7" height="7" viewBox="0 0 7 7" fill="none" aria-hidden>
                  <rect x="0.5" y="0.5" width="6" height="6" rx="1" stroke="currentColor" strokeWidth="1" />
                </svg>
              )}
            </WinBtn>
            <WinBtn onClick={close} label="Close" danger>
              <svg width="7" height="7" viewBox="0 0 7 7" fill="none" aria-hidden>
                <path d="M1 1l5 5M6 1l-5 5" stroke="currentColor" strokeWidth="1.25" strokeLinecap="round" />
              </svg>
            </WinBtn>
          </div>
        )}
      </div>

      {/* Primary navigation */}
      <div className="flex flex-1 flex-col gap-0.5 overflow-y-auto px-2.5 py-1.5">
        {NAV_ITEMS.map((item) => (
          <NavItem
            key={item.id}
            id={item.id}
            label={item.label}
            icon={item.icon}
            isActive={currentPage === item.id}
            onClick={navigate}
            onPrefetch={preloadPage}
          />
        ))}
      </div>

      {/* Bottom navigation */}
      <div className="flex flex-col gap-0.5 border-t border-white/[0.055] px-2.5 pb-2 pt-2">
        {BOTTOM_NAV_ITEMS.map((item) => (
          <NavItem
            key={item.id}
            id={item.id}
            label={item.label}
            icon={item.icon}
            isActive={currentPage === item.id}
            onClick={navigate}
            onPrefetch={preloadPage}
          />
        ))}
        <button
          type="button"
          onClick={() => setMoreOpen((open) => !open)}
          aria-expanded={moreOpen}
          aria-controls="more-navigation"
          className="flex h-8 w-full items-center gap-2.5 rounded-[8px] px-2.5 text-[12.5px] font-medium text-muted-foreground transition-colors hover:bg-white/[0.045] hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <MoreHorizontal className="h-[15px] w-[15px]" aria-hidden />
          <span>More</span>
          <ChevronDown
            className={`ml-auto h-3 w-3 opacity-70 transition-transform ${moreOpen ? "rotate-180" : ""}`}
            aria-hidden
          />
        </button>
        {moreOpen && (
          <div id="more-navigation" className="ml-4 flex flex-col gap-0.5 border-l border-white/[0.08] pl-1">
            {MORE_NAV_ITEMS.map((item) => (
              <NavItem
                key={item.id}
                id={item.id}
                label={item.label}
                icon={item.icon}
                isActive={currentPage === item.id}
                onClick={navigate}
                onPrefetch={preloadPage}
              />
            ))}
          </div>
        )}
        <div className="flex items-center">
          <button
            type="button"
            onClick={() => navigate("about")}
            onMouseEnter={() => preloadPage("about")}
            onFocus={() => preloadPage("about")}
            aria-label={version ? `Application version ${version}` : "Application version"}
            title="About Ground Control"
            className="flex min-h-6 flex-1 items-center justify-start rounded-md px-2.5 text-[10px] text-muted-foreground/60 transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            {versionLoading ? (
              <span
                aria-hidden
                className="h-3 w-12 rounded bg-muted/60 motion-safe:animate-pulse"
              />
            ) : (
              <span className="font-mono">{version ? `v${version}` : "v-"}</span>
            )}
          </button>
        </div>
      </div>
    </nav>
  );
}

