/**
 * OverlayMenu - pinned transformation picker for the floating overlay right-click popup.
 *
 * Uses onMouseDown (not onClick) so selection fires before the window loses focus.
 * Selection delegates to the `select_overlay_mode` Tauri command so the backend call
 * cannot be cancelled by webview teardown.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { invoke } from "@tauri-apps/api/core";
import {
  BriefcaseBusiness,
  Coffee,
  MessageCircle,
  PenLine,
  SquareTerminal,
  WandSparkles,
  type LucideIcon,
} from "lucide-react";

const BACKEND_URL = "http://127.0.0.1:8741";
const GENERAL_LLM_ONLY_MODES = new Set(["ask_ai", "voice_agent"]);
const MODE_ICONS: Record<string, LucideIcon> = {
  default: WandSparkles,
  professional: BriefcaseBusiness,
  friendly: MessageCircle,
  casual: Coffee,
  technical: SquareTerminal,
};

interface LLMMode {
  id: string;
  name: string;
  emoji: string;
  is_pinned: boolean;
}

interface CorrectionStatus {
  enabled?: boolean;
  installed?: boolean;
}

function closeSelf(): void {
  getCurrentWindow()
    .close()
    .catch(() => {});
}

export function OverlayMenu() {
  const [modes, setModes] = useState<LLMMode[]>([]);
  const [activeModeId, setActiveModeId] = useState<string | null>(null);
  const [llmEnabled, setLlmEnabled] = useState(false);
  const [polishAvailable, setPolishAvailable] = useState(false);
  const [loading, setLoading] = useState(true);
  const closedRef = useRef(false);

  function safeClose() {
    if (closedRef.current) return;
    closedRef.current = true;
    closeSelf();
  }

  const loadData = useCallback(async () => {
    try {
      const [modesResp, statusResp, correctionResp] = await Promise.all([
        fetch(`${BACKEND_URL}/api/llm/modes`),
        fetch(`${BACKEND_URL}/api/llm/status`),
        fetch(`${BACKEND_URL}/api/corrections/status`).catch(() => null),
      ]);

      if (!modesResp.ok) {
        safeClose();
        return;
      }

      const modesData = (await modesResp.json()) as {
        modes: LLMMode[];
        active_mode_id: string | null;
      };
      setActiveModeId(modesData.active_mode_id ?? null);
      setModes(
        modesData.modes.filter(
          (mode) => mode.is_pinned && !GENERAL_LLM_ONLY_MODES.has(mode.id),
        ),
      );

      if (statusResp.ok) {
        const statusData = (await statusResp.json()) as { llm_enabled?: boolean };
        setLlmEnabled(statusData.llm_enabled === true);
      }
      if (correctionResp?.ok) {
        const correctionData = (await correctionResp.json()) as CorrectionStatus;
        setPolishAvailable(
          correctionData.enabled === true && correctionData.installed === true,
        );
      }
    } catch {
      safeClose();
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  /** Escape closes - blur-close is handled by Rust on_window_event. */
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") safeClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function isModeAvailable(modeId: string): boolean {
    if (GENERAL_LLM_ONLY_MODES.has(modeId)) return llmEnabled;
    return llmEnabled || polishAvailable;
  }

  function handleModeMouseDown(e: React.MouseEvent, modeId: string) {
    e.preventDefault();
    if (!isModeAvailable(modeId)) return;
    void invoke("select_overlay_mode", { modeId });
  }

  const anyEngineAvailable = llmEnabled || polishAvailable;

  if (loading) {
    return <div style={{ width: "100%", height: "100%", background: "transparent" }} />;
  }

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        background: "rgba(28, 28, 32, 0.84)",
        backdropFilter: "blur(24px) saturate(180%)",
        WebkitBackdropFilter: "blur(24px) saturate(180%)",
        border: "1px solid rgba(255,255,255,.12)",
        borderRadius: 12,
        boxShadow: "0 14px 40px rgba(0,0,0,.38), inset 0 1px 0 rgba(255,255,255,.08)",
        boxSizing: "border-box",
        overflow: "hidden",
        display: "flex",
        flexDirection: "column",
        fontFamily:
          "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Segoe UI', Roboto, sans-serif",
      }}
    >
      <div
        style={{
          padding: "8px 12px 4px",
          fontSize: 10,
          fontWeight: 600,
          letterSpacing: "0.08em",
          textTransform: "uppercase",
          color: "#98989F",
          userSelect: "none",
          flexShrink: 0,
        }}
      >
        Transformations
      </div>

      <div
        style={{
          height: 1,
          background: "rgba(255,255,255,.08)",
          margin: "0 8px 4px",
          flexShrink: 0,
        }}
      />

      <div style={{ flex: 1, overflow: "hidden", padding: "0 4px" }}>
        {modes.length === 0 ? (
          <div style={{ padding: "9px 10px 10px", color: "#98989F", fontSize: 12, lineHeight: 1.45 }}>
            <div style={{ color: "#F5F5F7", fontWeight: 600, marginBottom: 3 }}>
              No pinned transformations
            </div>
            Pin a transformation in Ground Control to use it from this menu.
            <button
              type="button"
              onMouseDown={(event) => {
                event.preventDefault();
                void invoke("show_main_window").finally(safeClose);
              }}
              style={{
                display: "block",
                marginTop: 8,
                color: "#0A84FF",
                fontSize: 11,
                fontWeight: 600,
              }}
            >
              Open Ground Control →
            </button>
          </div>
        ) : (
          modes.map((mode) => (
            <ModeItem
              key={mode.id}
              mode={mode}
              isActive={mode.id === activeModeId}
              disabled={!isModeAvailable(mode.id)}
              onMouseDown={(e) => handleModeMouseDown(e, mode.id)}
            />
          ))
        )}
      </div>

      {!anyEngineAvailable && (
        <div
          style={{
            padding: "5px 12px 6px",
            fontSize: 10,
            color: "#98989F",
            borderTop: "1px solid rgba(255,255,255,.08)",
            userSelect: "none",
            flexShrink: 0,
            display: "flex",
            alignItems: "center",
            gap: 5,
          }}
        >
          <span style={{ fontSize: 11 }}>⚠</span>
          Turn on Smart Corrections or enable the LLM
        </div>
      )}
    </div>
  );
}

interface ModeItemProps {
  mode: LLMMode;
  isActive: boolean;
  disabled: boolean;
  onMouseDown: (e: React.MouseEvent) => void;
}

function ModeItem({ mode, isActive, disabled, onMouseDown }: ModeItemProps) {
  const [hovered, setHovered] = useState(false);

  const bg = disabled
    ? "transparent"
    : isActive
      ? "rgba(10,132,255,0.18)"
      : hovered
        ? "rgba(255,255,255,0.06)"
        : "transparent";

  const textColor = disabled ? "#6B6B75" : isActive ? "#64D2FF" : "#F5F5F7";

  return (
    <button
      onMouseDown={onMouseDown}
      onMouseEnter={() => !disabled && setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      disabled={disabled}
      style={{
        display: "flex",
        alignItems: "center",
        gap: 10,
        width: "100%",
        height: 37,
        padding: "0 10px",
        background: bg,
        border: "none",
        borderRadius: 6,
        cursor: disabled ? "default" : "pointer",
        textAlign: "left",
        color: textColor,
        fontSize: 13,
        fontWeight: isActive && !disabled ? 600 : 400,
        transition: "background 0.08s",
        boxSizing: "border-box",
        flexShrink: 0,
        opacity: disabled ? 0.4 : 1,
      }}
    >
      {(() => {
        const Icon = MODE_ICONS[mode.id] ?? PenLine;
        return (
          <span
            aria-hidden="true"
            style={{
              display: "grid",
              placeItems: "center",
              width: 24,
              height: 24,
              borderRadius: 6,
              flexShrink: 0,
              color: isActive ? "#64b5ff" : "#98989f",
              background: isActive ? "rgba(10,132,255,.15)" : "rgba(255,255,255,.055)",
            }}
          >
            <Icon size={14} strokeWidth={1.8} />
          </span>
        );
      })()}
      <span
        style={{
          flex: 1,
          overflow: "hidden",
          textOverflow: "ellipsis",
          whiteSpace: "nowrap",
        }}
      >
        {mode.name}
      </span>
      {isActive && !disabled && (
        <span style={{ fontSize: 10, color: "#64D2FF", flexShrink: 0, fontWeight: 700 }}>
          ✓
        </span>
      )}
    </button>
  );
}
