//! macOS global hotkeys: regular combinations plus an Option hold-to-talk event filter.
//!
//! The Option tap is an active filter that always returns `Keep`, so it never swallows keys
//! or alters normal copy/paste. Using an active filter lets macOS authorize it with the
//! Accessibility grant the app already needs, instead of a separate Input Monitoring grant.
//! Option arms recording immediately; any other key or modifier pressed while Option is
//! down suppresses the hold or cancels it.

use std::collections::HashSet;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use global_hotkey::{hotkey::HotKey, GlobalHotKeyEvent, GlobalHotKeyManager, HotKeyState};
use tauri::{AppHandle, Emitter, Manager, State};
use tokio::sync::mpsc::{UnboundedReceiver, UnboundedSender};

#[cfg(target_os = "macos")]
use core_foundation::runloop::CFRunLoop;
#[cfg(target_os = "macos")]
use core_graphics::event::{
    CGEvent, CGEventFlags, CGEventTap, CGEventTapLocation, CGEventTapOptions, CGEventTapPlacement,
    CGEventType, CallbackResult, EventField,
};

#[cfg(target_os = "macos")]
extern "C" {
    /// Raise the dedicated event-tap thread above background work on macOS.
    fn pthread_set_qos_class_self_np(qos_class: u32, relative_priority: i32) -> i32;
}

/// Small disambiguation window. Long enough to reject Option+key symbols, short enough to
/// feel immediate when the user holds Option to dictate.
const OPTION_ARM_DELAY: Duration = Duration::from_millis(12);
const RECORDING_REQUEST_TIMEOUT: Duration = Duration::from_secs(4);
const RECORDING_CONNECT_RETRIES: u32 = 5;
const OPTION_LEFT_KEYCODE: i64 = 58;
const OPTION_RIGHT_KEYCODE: i64 = 61;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum HoldAction {
    Start,
    Stop,
    Cancel,
}

#[derive(Clone, Copy, Debug)]
enum InputEvent {
    OptionChanged(bool),
    OtherInput,
    ComboPressed,
    ComboReleased,
    CancelPressed,
}

#[derive(Clone, Debug, PartialEq, Eq, serde::Serialize)]
struct ShortcutError {
    action: &'static str,
    message: String,
    retry: bool,
}

fn shortcut_error(action: &'static str, status: Option<u16>) -> ShortcutError {
    match status {
        None => ShortcutError {
            action,
            message: "Ground Control's local service did not respond. Wait a moment and try again."
                .to_string(),
            retry: true,
        },
        Some(503) => ShortcutError {
            action,
            message: "Ground Control is still starting its audio service. Try again in a moment."
                .to_string(),
            retry: true,
        },
        Some(500) if action == "start" => ShortcutError {
            action,
            message: "Ground Control could not open your microphone. Open Audio & Mic and test the input."
                .to_string(),
            retry: true,
        },
        Some(500) => ShortcutError {
            action,
            message: "Ground Control captured the recording but could not finalize it. Try again."
                .to_string(),
            retry: true,
        },
        Some(code) => ShortcutError {
            action,
            message: format!(
                "The recording request was rejected (HTTP {code}). Open Audio & Mic to review your setup."
            ),
            retry: true,
        },
    }
}

#[derive(Default, Clone, Copy, PartialEq)]
struct Bindings {
    record: Option<HotKey>,
    cancel: Option<HotKey>,
    option_hold: bool,
}

pub struct MacHotkeys {
    manager: GlobalHotKeyManager,
    bindings: Arc<Mutex<Bindings>>,
    option_hold_enabled: Arc<AtomicBool>,
}

fn parse(input: Option<String>) -> Result<Option<HotKey>, String> {
    input
        .map(|combo| {
            let key = combo
                .replace("win+", "cmd+")
                .parse::<HotKey>()
                .map_err(|e| e.to_string())?;
            if key.mods.is_empty() {
                return Err("Choose a shortcut with a modifier key.".into());
            }
            Ok(key)
        })
        .transpose()
}

fn is_bare_option(input: &str) -> bool {
    matches!(input.trim().to_ascii_lowercase().as_str(), "alt" | "option")
}

fn parse_record(input: Option<String>) -> Result<(Option<HotKey>, bool), String> {
    match input {
        Some(combo) if is_bare_option(&combo) => Ok((None, true)),
        Some(combo) => Ok((parse(Some(combo))?, false)),
        None => Ok((None, false)),
    }
}

/// Pure state machine behind hold-to-talk. Kept independent of FFI so it can be unit tested.
struct OptionHoldMachine {
    option_down: bool,
    suppressed: bool,
    armed_at: Option<Instant>,
    recording: bool,
    arm_delay: Duration,
}

impl OptionHoldMachine {
    fn new(arm_delay: Duration) -> Self {
        Self {
            option_down: false,
            suppressed: false,
            armed_at: None,
            recording: false,
            arm_delay,
        }
    }

    fn deadline(&self) -> Option<Instant> {
        if self.suppressed {
            None
        } else {
            self.armed_at
        }
    }

    fn option_changed(&mut self, down: bool, now: Instant) -> Option<HoldAction> {
        if down == self.option_down {
            return None;
        }
        self.option_down = down;
        if down {
            self.suppressed = false;
            if self.recording {
                self.suppressed = true;
                return None;
            }
            self.armed_at = Some(now + self.arm_delay);
            None
        } else {
            self.armed_at = None;
            let was_recording = self.recording;
            let was_suppressed = self.suppressed;
            self.recording = false;
            self.suppressed = false;
            if was_recording && !was_suppressed {
                Some(HoldAction::Stop)
            } else {
                None
            }
        }
    }

    fn other_input(&mut self) -> Option<HoldAction> {
        if !self.option_down {
            return None;
        }
        self.suppressed = true;
        self.armed_at = None;
        if self.recording {
            self.recording = false;
            Some(HoldAction::Cancel)
        } else {
            None
        }
    }

    fn tick(&mut self, now: Instant) -> Option<HoldAction> {
        let due = self.armed_at.is_some_and(|at| now >= at);
        if !due {
            return None;
        }
        self.armed_at = None;
        if self.option_down && !self.suppressed && !self.recording {
            self.recording = true;
            Some(HoldAction::Start)
        } else {
            None
        }
    }

    fn combo_pressed(&mut self) -> Option<HoldAction> {
        if self.recording {
            None
        } else {
            self.recording = true;
            Some(HoldAction::Start)
        }
    }

    fn combo_released(&mut self) -> Option<HoldAction> {
        if self.recording {
            self.recording = false;
            Some(HoldAction::Stop)
        } else {
            None
        }
    }

    fn cancel_pressed(&mut self) -> Option<HoldAction> {
        if self.recording {
            self.recording = false;
            Some(HoldAction::Cancel)
        } else {
            None
        }
    }

    fn start_failed(&mut self) {
        self.recording = false;
        if self.option_down {
            self.suppressed = true;
        }
    }
}

#[cfg(target_os = "macos")]
fn handle_option_event(
    event_type: CGEventType,
    event: &CGEvent,
    sender: &UnboundedSender<InputEvent>,
    enabled: &AtomicBool,
    option_down: &AtomicBool,
    held_keys: &Mutex<HashSet<i64>>,
) {
    let keycode = event.get_integer_value_field(EventField::KEYBOARD_EVENT_KEYCODE);
    let is_option_key = keycode == OPTION_LEFT_KEYCODE || keycode == OPTION_RIGHT_KEYCODE;

    match event_type {
        CGEventType::FlagsChanged => {
            let flags = event.get_flags();
            let alt = flags.contains(CGEventFlags::CGEventFlagAlternate);
            let previous = option_down.swap(alt, Ordering::Relaxed);
            if alt != previous {
                if enabled.load(Ordering::Relaxed) {
                    let _ = sender.send(InputEvent::OptionChanged(alt));
                    if alt {
                        let other_modifier = (flags
                            & (CGEventFlags::CGEventFlagCommand
                                | CGEventFlags::CGEventFlagControl
                                | CGEventFlags::CGEventFlagShift))
                            .bits()
                            != 0;
                        let held = held_keys
                            .lock()
                            .map(|keys| !keys.is_empty())
                            .unwrap_or(false);
                        if other_modifier || held {
                            let _ = sender.send(InputEvent::OtherInput);
                        }
                    }
                }
            } else if alt && !is_option_key && enabled.load(Ordering::Relaxed) {
                let _ = sender.send(InputEvent::OtherInput);
            }
        }
        CGEventType::KeyDown => {
            if is_option_key {
                option_down.store(true, Ordering::Relaxed);
                if enabled.load(Ordering::Relaxed) {
                    let _ = sender.send(InputEvent::OptionChanged(true));
                    let flags = event.get_flags();
                    let other_modifier = (flags
                        & (CGEventFlags::CGEventFlagCommand
                            | CGEventFlags::CGEventFlagControl
                            | CGEventFlags::CGEventFlagShift))
                        .bits()
                        != 0;
                    let held = held_keys
                        .lock()
                        .map(|keys| !keys.is_empty())
                        .unwrap_or(false);
                    if other_modifier || held {
                        let _ = sender.send(InputEvent::OtherInput);
                    }
                }
                return;
            }
            if let Ok(mut keys) = held_keys.lock() {
                keys.insert(keycode);
            }
            if option_down.load(Ordering::Relaxed) && enabled.load(Ordering::Relaxed) {
                let _ = sender.send(InputEvent::OtherInput);
            }
        }
        CGEventType::KeyUp => {
            if is_option_key {
                option_down.store(false, Ordering::Relaxed);
                if enabled.load(Ordering::Relaxed) {
                    let _ = sender.send(InputEvent::OptionChanged(false));
                }
            } else {
                if let Ok(mut keys) = held_keys.lock() {
                    keys.remove(&keycode);
                }
            }
        }
        _ => {}
    }
}

#[cfg(target_os = "macos")]
fn spawn_option_tap(sender: UnboundedSender<InputEvent>, enabled: Arc<AtomicBool>) {
    let _ = std::thread::Builder::new()
        .name("option-hold-tap".into())
        .spawn(move || {
            // QOS_CLASS_USER_INTERACTIVE: keyboard feedback should run ahead of workers.
            #[cfg(target_os = "macos")]
            unsafe {
                let _ = pthread_set_qos_class_self_np(0x21, 0);
            }
            let option_down = Arc::new(AtomicBool::new(false));
            let held_keys: Arc<Mutex<HashSet<i64>>> = Arc::new(Mutex::new(HashSet::new()));
            let mut attempts = 0u32;
            loop {
                let sender = sender.clone();
                let enabled = Arc::clone(&enabled);
                let option_down = Arc::clone(&option_down);
                let held_keys = Arc::clone(&held_keys);
                let result = CGEventTap::with_enabled(
                    CGEventTapLocation::Session,
                    CGEventTapPlacement::HeadInsertEventTap,
                    // Keep is returned for every event below, so this active filter is
                    // observation-only while requiring only Accessibility authorization.
                    CGEventTapOptions::Default,
                    vec![
                        CGEventType::FlagsChanged,
                        CGEventType::KeyDown,
                        CGEventType::KeyUp,
                    ],
                    move |_proxy, event_type, event| {
                        handle_option_event(
                            event_type,
                            event,
                            &sender,
                            enabled.as_ref(),
                            option_down.as_ref(),
                            held_keys.as_ref(),
                        );
                        CallbackResult::Keep
                    },
                    || CFRunLoop::run_current(),
                );
                if result.is_ok() {
                    eprintln!("[hotkeys] Option hold listener active");
                    break;
                }
                if attempts == 0 || attempts % 10 == 0 {
                    eprintln!(
                        "[hotkeys] Option hold listener unavailable; retrying after Accessibility permission"
                    );
                }
                attempts = attempts.saturating_add(1);
                std::thread::sleep(Duration::from_secs(2));
            }
        });
}

async fn post_action(app: &AppHandle, action: HoldAction) -> bool {
    let path = match action {
        HoldAction::Start => "start",
        HoldAction::Stop => "stop",
        HoldAction::Cancel => "cancel",
    };
    let url = format!(
        "http://127.0.0.1:{}/api/recording/{path}",
        super::BACKEND_PORT
    );
    // Update both the floating indicator and the main dashboard immediately, before
    // waiting for microphone startup or the backend WebSocket round trip.
    let _ = app.emit("recording-intent", path);
    let client = super::http_client();
    let mut attempt = 0;
    let response = loop {
        let result = client
            .post(&url)
            .timeout(RECORDING_REQUEST_TIMEOUT)
            .send()
            .await;
        match result {
            Err(error) if error.is_connect() && attempt < RECORDING_CONNECT_RETRIES => {
                attempt += 1;
                tokio::time::sleep(Duration::from_millis(120)).await;
            }
            other => break other,
        }
    };
    match response {
        Ok(response) if response.status().is_success() => true,
        Ok(response) => {
            let error = shortcut_error(path, Some(response.status().as_u16()));
            let _ = app.emit("shortcut-error", error);
            false
        }
        Err(error) => {
            eprintln!("[hotkeys] recording {path} request failed: {error}");
            // A timed-out start request may still have reached the sidecar. Cancel it
            // best-effort so a missed response can never leave the microphone open.
            if action == HoldAction::Start {
                let cancel_url = format!(
                    "http://127.0.0.1:{}/api/recording/cancel",
                    super::BACKEND_PORT
                );
                let _ = client
                    .post(cancel_url)
                    .timeout(Duration::from_secs(1))
                    .send()
                    .await;
            }
            let _ = app.emit("shortcut-error", shortcut_error(path, None));
            false
        }
    }
}

async fn run_hotkey_loop(app: AppHandle, mut receive: UnboundedReceiver<InputEvent>) {
    let mut machine = OptionHoldMachine::new(OPTION_ARM_DELAY);
    let (action_tx, mut action_rx) = tokio::sync::mpsc::unbounded_channel::<(u64, HoldAction)>();
    let (result_tx, mut result_rx) = tokio::sync::mpsc::unbounded_channel::<(u64, bool)>();
    let action_app = app.clone();
    tokio::spawn(async move {
        // Keep HTTP operations ordered while the event loop remains free to consume
        // the Option release and the next press without waiting for audio startup.
        while let Some((sequence, action)) = action_rx.recv().await {
            let ok = post_action(&action_app, action).await;
            if result_tx.send((sequence, ok)).is_err() {
                break;
            }
        }
    });
    let mut sequence = 0u64;
    let mut latest_start = 0u64;

    loop {
        let deadline = machine.deadline();
        let timer = async move {
            match deadline {
                Some(at) => tokio::time::sleep_until(tokio::time::Instant::from_std(at)).await,
                None => std::future::pending::<()>().await,
            }
        };
        tokio::select! {
            event = receive.recv() => {
                let Some(event) = event else { break };
                let action = match event {
                    InputEvent::OptionChanged(down) => machine.option_changed(down, Instant::now()),
                    InputEvent::OtherInput => machine.other_input(),
                    InputEvent::ComboPressed => machine.combo_pressed(),
                    InputEvent::ComboReleased => machine.combo_released(),
                    InputEvent::CancelPressed => machine.cancel_pressed(),
                };
                if let Some(action) = action {
                    sequence = sequence.wrapping_add(1);
                    if action == HoldAction::Start {
                        latest_start = sequence;
                    }
                    let _ = action_tx.send((sequence, action));
                }
            }
            _ = timer => {
                if let Some(action) = machine.tick(Instant::now()) {
                    sequence = sequence.wrapping_add(1);
                    if action == HoldAction::Start {
                        latest_start = sequence;
                    }
                    let _ = action_tx.send((sequence, action));
                }
            }
            result = result_rx.recv() => {
                let Some((start_sequence, ok)) = result else { break };
                if !ok && start_sequence == latest_start && machine.recording {
                    machine.start_failed();
                }
            }
        }
    }
}

pub fn setup(app: &AppHandle) -> Result<(), String> {
    // Build the local HTTP client during app startup instead of on the first key press.
    // This keeps the first hold-to-talk response as fast as every later one.
    let _ = super::http_client();
    let manager = GlobalHotKeyManager::new().map_err(|e| e.to_string())?;
    let bindings = Arc::new(Mutex::new(Bindings::default()));
    let option_hold_enabled = Arc::new(AtomicBool::new(false));
    let registered = bindings.clone();
    // Preserve press/release ordering even when the microphone takes time to open.
    let (send, receive) = tokio::sync::mpsc::unbounded_channel::<InputEvent>();
    let tap_send = send.clone();
    GlobalHotKeyEvent::set_event_handler(Some(move |event: GlobalHotKeyEvent| {
        let Ok(keys) = registered.lock() else { return };
        let input = if keys.record.is_some_and(|key| key.id() == event.id) {
            match event.state {
                HotKeyState::Pressed => InputEvent::ComboPressed,
                HotKeyState::Released => InputEvent::ComboReleased,
            }
        } else if keys.cancel.is_some_and(|key| key.id() == event.id)
            && event.state == HotKeyState::Pressed
        {
            InputEvent::CancelPressed
        } else {
            return;
        };
        drop(keys);
        let _ = send.send(input);
    }));
    spawn_option_tap(tap_send, Arc::clone(&option_hold_enabled));
    let app_handle = app.clone();
    tauri::async_runtime::spawn(async move {
        run_hotkey_loop(app_handle, receive).await;
    });
    app.manage(MacHotkeys {
        manager,
        bindings,
        option_hold_enabled,
    });
    Ok(())
}

#[tauri::command]
pub fn configure_hotkeys(
    state: State<'_, MacHotkeys>,
    record: Option<String>,
    cancel: Option<String>,
) -> Result<(), String> {
    let (record_key, option_hold) = parse_record(record)?;
    let cancel_key = parse(cancel)?;
    let next = Bindings {
        record: record_key,
        cancel: cancel_key,
        option_hold,
    };
    let mut current = state.bindings.lock().map_err(|e| e.to_string())?;
    if *current == next {
        state
            .option_hold_enabled
            .store(next.option_hold, Ordering::Relaxed);
        return Ok(());
    }
    let old = [current.record, current.cancel];
    let new = [next.record, next.cancel];
    let mut added = Vec::new();
    for key in new
        .into_iter()
        .flatten()
        .filter(|key| !old.contains(&Some(*key)))
    {
        if let Err(error) = state.manager.register(key) {
            for registered in added {
                let _ = state.manager.unregister(registered);
            }
            return Err(error.to_string());
        }
        added.push(key);
    }
    for key in old
        .into_iter()
        .flatten()
        .filter(|key| !new.contains(&Some(*key)))
    {
        state.manager.unregister(key).map_err(|e| e.to_string())?;
    }
    *current = next;
    state
        .option_hold_enabled
        .store(next.option_hold, Ordering::Relaxed);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_stored_shortcuts() {
        assert!(parse(Some("alt+space".into())).unwrap().is_some());
        assert!(parse(Some("ctrl+shift+win+r".into())).unwrap().is_some());
        assert!(parse(Some("a".into())).is_err());
        assert!(parse(None).unwrap().is_none());
    }

    #[test]
    fn bare_option_parses_as_hold_mode() {
        assert_eq!(parse_record(Some("alt".into())).unwrap(), (None, true));
        assert_eq!(parse_record(Some("option".into())).unwrap(), (None, true));
        let (key, hold) = parse_record(Some("alt+space".into())).unwrap();
        assert!(key.is_some());
        assert!(!hold);
        assert_eq!(parse_record(None).unwrap(), (None, false));
    }

    #[test]
    fn option_hold_arms_then_stops() {
        let start = Instant::now();
        let mut machine = OptionHoldMachine::new(Duration::from_millis(100));
        assert_eq!(machine.option_changed(true, start), None);
        assert_eq!(machine.tick(start + Duration::from_millis(50)), None);
        assert_eq!(
            machine.tick(start + Duration::from_millis(100)),
            Some(HoldAction::Start)
        );
        assert_eq!(
            machine.option_changed(false, start + Duration::from_millis(150)),
            Some(HoldAction::Stop)
        );
    }

    #[test]
    fn quick_option_tap_does_not_start() {
        let start = Instant::now();
        let mut machine = OptionHoldMachine::new(Duration::from_millis(100));
        assert_eq!(machine.option_changed(true, start), None);
        assert_eq!(
            machine.option_changed(false, start + Duration::from_millis(40)),
            None
        );
        assert_eq!(machine.tick(start + Duration::from_millis(200)), None);
    }

    #[test]
    fn pressing_another_key_before_arm_prevents_start() {
        let start = Instant::now();
        let mut machine = OptionHoldMachine::new(Duration::from_millis(100));
        assert_eq!(machine.option_changed(true, start), None);
        assert_eq!(machine.other_input(), None);
        assert_eq!(machine.tick(start + Duration::from_millis(100)), None);
        assert_eq!(
            machine.option_changed(false, start + Duration::from_millis(120)),
            None
        );
        // A later isolated hold still works.
        assert_eq!(
            machine.option_changed(true, start + Duration::from_millis(200)),
            None
        );
        assert_eq!(
            machine.tick(start + Duration::from_millis(300)),
            Some(HoldAction::Start)
        );
    }

    #[test]
    fn another_key_while_recording_cancels_it() {
        let start = Instant::now();
        let mut machine = OptionHoldMachine::new(Duration::from_millis(100));
        machine.option_changed(true, start);
        assert_eq!(
            machine.tick(start + Duration::from_millis(100)),
            Some(HoldAction::Start)
        );
        assert_eq!(machine.other_input(), Some(HoldAction::Cancel));
        assert_eq!(
            machine.option_changed(false, start + Duration::from_millis(200)),
            None
        );
    }

    #[test]
    fn failed_start_does_not_leave_recording_stuck() {
        let start = Instant::now();
        let mut machine = OptionHoldMachine::new(Duration::from_millis(100));
        machine.option_changed(true, start);
        assert_eq!(
            machine.tick(start + Duration::from_millis(100)),
            Some(HoldAction::Start)
        );
        machine.start_failed();
        assert_eq!(
            machine.option_changed(false, start + Duration::from_millis(200)),
            None
        );
    }

    #[test]
    fn combo_bindings_keep_old_behavior() {
        let mut machine = OptionHoldMachine::new(Duration::from_millis(100));
        assert_eq!(machine.combo_pressed(), Some(HoldAction::Start));
        assert_eq!(machine.combo_pressed(), None);
        assert_eq!(machine.combo_released(), Some(HoldAction::Stop));
        assert_eq!(machine.combo_released(), None);
        assert_eq!(machine.combo_pressed(), Some(HoldAction::Start));
        assert_eq!(machine.cancel_pressed(), Some(HoldAction::Cancel));
    }

    #[test]
    fn shortcut_errors_name_the_real_failure_instead_of_a_generic_message() {
        let offline = shortcut_error("start", None);
        assert!(offline.message.contains("local service"));
        assert!(!offline
            .message
            .contains("Check your microphone and connection"));

        let microphone = shortcut_error("start", Some(500));
        assert!(microphone.message.contains("open your microphone"));

        let stop = shortcut_error("stop", Some(500));
        assert!(stop.message.contains("captured the recording"));

        let starting = shortcut_error("start", Some(503));
        assert!(starting.message.contains("still starting"));
    }
}
