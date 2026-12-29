/**
 * Default Voice Agent settings for test fixtures that build a full `SettingsResponse`.
 */

import type { VoiceAgentSettings } from "@/types/api";

/** Factory defaults of the `voice_agent` settings section. */
export const VOICE_AGENT_SETTINGS_FIXTURE: VoiceAgentSettings = {
  system_prompt: "You are Ground Control Voice Agent, a friendly and helpful assistant.",
  voice: "af_heart",
  speed: 1,
  volume: 0.9,
  answer_length: "balanced",
  memory_turns: 5,
  idle_reset_minutes: 30,
  include_clipboard_context: true,
  remember_last_image: false,
  interrupt_on_hotkey: true,
  show_captions: true,
  output_device_id: null,
};
