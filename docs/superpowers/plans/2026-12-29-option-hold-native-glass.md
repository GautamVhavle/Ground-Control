# Option Hold, Native Apple Glass and AI Separation Plan

> **For agentic workers:** Implement task-by-task. Design direction combines the Thinker's Studio summary of Apple's philosophy (simplicity, empathy, cohesion, craft) with Apple HIG dark-mode glass, SF Pro typography and direct manipulation.

**Goal:** Make hold-to-talk Option-only reliable, make the floating meter borderless and responsive, stop clipboard interference, separate Ask AI and Voice Agent from Transformations, and move the UI to a calm native macOS glass language with no grids or decorative lines.

## Tasks

- [x] **Native Option hold-to-talk.** Replace the non-working bare-modifier combination with a listen-only macOS session event tap. Arm only after 80 ms of Option being held alone; cancel when any other key or modifier arrives; stop on release. Keep regular combinations for custom bindings.
- [x] **Instant floating feedback.** Emit `recording-intent` from the native trigger to the overlay and listen in `OverlayIndicator`, so bars respond on the key event rather than waiting for microphone open + HTTP + WebSocket.
- [x] **Remove macOS beep.** No `afplay` on trigger. Feedback is visual only.
- [x] **Clipboard safety.** Snapshot and restore every pasteboard UTI after auto-paste (default on, configurable as “Put my clipboard back”). Never clear the clipboard for screenshot context. Use Quartz CGEvent for Cmd+V to avoid pynput import latency on the paste path.
- [x] **Separate AI features.** Add dedicated Ask AI and Voice pages to navigation. Remove both from Transformations, default pin lists, Dashboard chips and overlay menu.
- [x] **Apple-native glass UI.** Switch to SF Pro system font stack, Apple dark system blue/green/red accents, unified window background, grouped translucent cards. Remove the pixel grid, diagonal lines and dot textures. Simplify the Voice Agent backdrop to static glass.
- [x] **Borderless floating meter.** Transparent 54×38 area with five bars only, no capsule border/background/blur. Manual threshold-based drag moves the window smoothly; click without movement opens the main app; right-click keeps the menu.
- [x] **Latency work.** MLX Local Polish stays warm in the Phonon worker; shorter system prompt; Quartz paste; optimistic overlay intent. Measure trigger-to-recording and polish latency on the installed app.
- [x] **Verification.** Full backend/frontend/Rust suites; synthetic Option hold; drag/click overlay test; visual inspection of Dashboard, Ask AI, Voice, Models, Transformations, Settings; clean quit; no stale build output.
