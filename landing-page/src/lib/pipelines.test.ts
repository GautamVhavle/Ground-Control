import { describe, expect, it } from "vitest";

import { buildPipeline, type PipelineConfig } from "./pipelines";

const base: PipelineConfig = { ai: "off", translate: false, autoPaste: true, whisper: false };
const ids = (config: PipelineConfig): string[] => buildPipeline(config).map((n) => n.id);
const labels = (config: PipelineConfig): string[] => buildPipeline(config).map((n) => n.label);

describe("buildPipeline", () => {
  it("plain dictation is mic, transcribe, paste", () => {
    expect(labels(base)).toEqual(["Mic", "Transcribe", "Paste"]);
  });

  it("copies instead of pasting when auto-paste is off", () => {
    expect(labels({ ...base, autoPaste: false }).at(-1)).toBe("Copy");
  });

  it("adds a boost badge in whisper mode", () => {
    expect(buildPipeline({ ...base, whisper: true })[0]?.badge).toBe("Boost");
  });

  it("translates without AI cleanup", () => {
    expect(labels({ ...base, translate: true })).toEqual(["Mic", "Transcribe", "Translate", "Paste"]);
  });

  it("merges cleanup and translation into one step", () => {
    expect(labels({ ...base, ai: "cleanup", translate: true })).toContain("Polish + translate");
  });

  it("skips translation and adds context for Ask AI", () => {
    expect(ids({ ...base, ai: "ask", translate: true })).toEqual(["context", "mic", "transcribe", "ai", "out"]);
  });

  it("voice speaks the answer and never pastes", () => {
    const result = labels({ ...base, ai: "voice", autoPaste: true });
    expect(result.slice(-2)).toEqual(["Speak", "Speakers"]);
    expect(result).not.toContain("Paste");
  });
});
