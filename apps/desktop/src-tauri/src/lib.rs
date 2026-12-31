//! Tauri application entry point and Python sidecar lifecycle management.

#[cfg(target_os = "macos")]
mod hotkeys;
mod native_paste;
mod permissions;
mod sidecar;
pub mod updater;

use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, ChildStdout, Command, Stdio};
use std::sync::{Arc, OnceLock};
use std::time::{Duration, SystemTime};

use serde::{Deserialize, Serialize};
use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, RunEvent, State, WindowEvent};
use tauri_plugin_updater::Update;
use tokio::sync::Mutex;
use tokio::time::sleep;

use crate::sidecar::SidecarSlot;

const BACKEND_PORT: u16 = 8741;
const HEALTH_POLL_INTERVAL: Duration = Duration::from_millis(5_000);
/// How long to wait for the backend to pass its first health check on startup.
/// Must be longer than the slowest model load (large-v3 on CPU can take ~60s).
const STARTUP_TIMEOUT: Duration = Duration::from_secs(120);
const MAX_RESTART_ATTEMPTS: u32 = 3;
/// How many consecutive health-check failures before treating the backend as crashed.
/// A single slow response or GC pause should not trigger a restart.
const HEALTH_FAIL_THRESHOLD: u32 = 3;
/// A normal poll wakes after five seconds. A much larger wall-clock gap means the
/// machine slept, so loaded MLX/speech weights may need to be paged back in.
const WAKE_GAP_THRESHOLD: Duration = Duration::from_secs(13);
const SIDECAR_NAME: &str = "ground-control-backend";

/// Prefix printed by the Python backend on stdout to announce its bound port.
const PORT_ANNOUNCE_PREFIX: &str = "GROUNDCONTROL_PORT=";

const TRAY_ID: &str = "main-tray";
const MENU_SHOW: &str = "show";
const MENU_LLM: &str = "llm_toggle";
const MENU_RECORDING: &str = "recording_toggle";
const MENU_SETTINGS: &str = "settings";
const MENU_QUIT: &str = "quit";

// ---------------------------------------------------------------------------
// Public types surfaced to the frontend via Tauri commands
// ---------------------------------------------------------------------------

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum BackendState {
    Starting,
    Running,
    Restarting,
    Failed,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BackendStatus {
    pub state: BackendState,
    pub port: u16,
    pub restart_attempts: u32,
    pub error: Option<String>,
}

impl BackendStatus {
    fn new() -> Self {
        Self {
            state: BackendState::Starting,
            port: BACKEND_PORT,
            restart_attempts: 0,
            error: None,
        }
    }
}

// ---------------------------------------------------------------------------
// Application state
// ---------------------------------------------------------------------------

/// Shared application state accessible to Tauri commands.
pub struct AppState {
    pub backend_status: Arc<Mutex<BackendStatus>>,
    /// Notify the sidecar management task to restart the backend immediately.
    pub restart_notify: Arc<tokio::sync::Notify>,
}

// ---------------------------------------------------------------------------
// Health utilities
// ---------------------------------------------------------------------------

fn health_url(port: u16) -> String {
    format!("http://127.0.0.1:{port}/api/health")
}

fn http_client() -> &'static reqwest::Client {
    static CLIENT: OnceLock<reqwest::Client> = OnceLock::new();
    CLIENT.get_or_init(|| {
        reqwest::Client::builder()
            .timeout(Duration::from_secs(3))
            .build()
            .expect("failed to build reqwest client")
    })
}

async fn check_health(port: u16) -> bool {
    http_client()
        .get(health_url(port))
        .send()
        .await
        .map(|r| r.status().is_success())
        .unwrap_or(false)
}

fn is_wake_gap(elapsed: Duration) -> bool {
    elapsed >= WAKE_GAP_THRESHOLD
}

async fn warm_backend_after_resume(port: u16, last_poll: &mut SystemTime) {
    let now = SystemTime::now();
    let elapsed = now.duration_since(*last_poll).unwrap_or_default();
    *last_poll = now;
    if !is_wake_gap(elapsed) {
        return;
    }
    let url = format!("http://127.0.0.1:{port}/api/system/warm");
    if let Err(error) = http_client().post(url).send().await {
        eprintln!("[wake] model warm-up request failed: {error}");
    }
}

/// Poll `/api/health` at 500 ms intervals until the backend responds or *timeout* elapses.
async fn wait_for_healthy(port: u16, timeout: Duration) -> bool {
    let deadline = tokio::time::Instant::now() + timeout;
    while tokio::time::Instant::now() < deadline {
        if check_health(port).await {
            return true;
        }
        sleep(Duration::from_millis(500)).await;
    }
    false
}

/// Resolve the backend executable placed next to the Tauri shell by the bundler.
fn backend_binary_path() -> Result<PathBuf, String> {
    let executable = std::env::current_exe().map_err(|error| error.to_string())?;
    let directory = executable
        .parent()
        .ok_or_else(|| "Could not resolve the Ground Control application directory".to_string())?;
    let filename = if cfg!(windows) {
        format!("{SIDECAR_NAME}.exe")
    } else {
        SIDECAR_NAME.to_string()
    };
    let path = directory.join(filename);
    if !path.is_file() {
        return Err(format!("Backend executable not found: {}", path.display()));
    }
    Ok(path)
}

/// Spawn the Python backend directly, without waiting for the Tauri event loop.
fn spawn_backend_process() -> Result<(Child, ChildStdout), String> {
    let binary = backend_binary_path()?;
    let mut command = Command::new(binary);
    command
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    #[cfg(target_os = "macos")]
    {
        command.env("GROUNDCONTROL_NATIVE_HOTKEYS", "1");
        command.env("GROUNDCONTROL_NATIVE_PASTE", "1");
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x0800_0000);
    }
    let mut child = command
        .spawn()
        .map_err(|error| format!("Failed to spawn backend: {error}"))?;
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "Backend was started without a stdout pipe".to_string())?;
    Ok((child, stdout))
}

/// Read backend stdout on a plain OS thread and report pipe closure to the async monitor.
fn attach_output_reader(
    stdout: ChildStdout,
    status: Arc<Mutex<BackendStatus>>,
) -> tokio::sync::mpsc::Receiver<Option<i32>> {
    let (terminated_tx, terminated_rx) = tokio::sync::mpsc::channel::<Option<i32>>(1);
    std::thread::spawn(move || {
        for line in BufReader::new(stdout).lines() {
            let Ok(line) = line else { break };
            if let Some(port) = line.trim().strip_prefix(PORT_ANNOUNCE_PREFIX) {
                if let Ok(port) = port.parse::<u16>() {
                    status.blocking_lock().port = port;
                }
            }
        }
        // The backend owns stdout for its full lifetime; EOF means it has exited.
        let _ = terminated_tx.blocking_send(None);
    });
    terminated_rx
}

/// Spawn and store the first production backend before Tauri starts creating windows.
fn prepare_early_backend(
    slot: &SidecarSlot,
    status: &Arc<Mutex<BackendStatus>>,
) -> Result<tokio::sync::mpsc::Receiver<Option<i32>>, String> {
    let (child, stdout) = spawn_backend_process()?;
    if !slot.store(child) {
        return Err("The application was already shutting down".to_string());
    }
    Ok(attach_output_reader(stdout, Arc::clone(status)))
}

// ---------------------------------------------------------------------------
// Tray helpers
// ---------------------------------------------------------------------------

struct TrayControls {
    llm: CheckMenuItem<tauri::Wry>,
    recording: MenuItem<tauri::Wry>,
}

/// Let a borderless utility window follow every Space, including other apps'
/// native full-screen Spaces, while ignoring Mission Control and window cycling.
#[cfg(target_os = "macos")]
fn floating_collection_behavior() -> objc2_app_kit::NSWindowCollectionBehavior {
    use objc2_app_kit::NSWindowCollectionBehavior as Behavior;

    Behavior::CanJoinAllSpaces
        | Behavior::CanJoinAllApplications
        | Behavior::FullScreenAuxiliary
        | Behavior::Stationary
        | Behavior::IgnoresCycle
}

#[cfg(target_os = "macos")]
fn floating_window_level() -> objc2_app_kit::NSWindowLevel {
    // Status level stays above native full-screen app chrome, unlike floating level.
    objc2_app_kit::NSStatusWindowLevel
}

#[cfg(target_os = "macos")]
fn apply_floating_window(
    window: &tauri::WebviewWindow,
    _main_thread: objc2::MainThreadMarker,
) -> tauri::Result<()> {
    use objc2_app_kit::NSWindow;

    let pointer = window.ns_window()?;
    // SAFETY: Tauri returns the live NSWindow owned by this window while it is open.
    let native: &NSWindow = unsafe { &*pointer.cast::<NSWindow>() };
    native.setCollectionBehavior(floating_collection_behavior());
    native.setLevel(floating_window_level());
    native.setHidesOnDeactivate(false);
    native.setCanHide(false);
    Ok(())
}

#[cfg(target_os = "macos")]
fn configure_floating_window(window: &tauri::WebviewWindow) -> tauri::Result<()> {
    use objc2::MainThreadMarker;

    if let Some(main_thread) = MainThreadMarker::new() {
        return apply_floating_window(window, main_thread);
    }

    // AppKit window properties must never be mutated from a Tokio or command worker thread.
    let owned = window.clone();
    window.run_on_main_thread(move || {
        let Some(main_thread) = MainThreadMarker::new() else {
            eprintln!("[overlay] main-thread dispatch did not land on the main thread");
            return;
        };
        if let Err(error) = apply_floating_window(&owned, main_thread) {
            eprintln!("[overlay] could not refresh floating window: {error}");
        }
    })
}

#[cfg(target_os = "macos")]
fn refresh_floating_windows(app: &tauri::AppHandle) {
    for label in ["overlay", "overlay-menu"] {
        if let Some(window) = app.get_webview_window(label) {
            if let Err(error) = configure_floating_window(&window) {
                eprintln!("[overlay] could not queue {label} refresh: {error}");
            }
        }
    }
}

/// Allow the floating overlay to join another app's native full-screen Space.
///
/// macOS only permits that for menu-bar utility processes. Keeping the process in the
/// accessory activation policy removes the Dock icon while preserving all windows,
/// global hotkeys, and the menu-bar item.
#[cfg(target_os = "macos")]
fn configure_overlay_application_policy() -> bool {
    use objc2::MainThreadMarker;
    use objc2_app_kit::{NSApplication, NSApplicationActivationPolicy};

    let Some(main_thread) = MainThreadMarker::new() else {
        return false;
    };
    NSApplication::sharedApplication(main_thread)
        .setActivationPolicy(NSApplicationActivationPolicy::Accessory)
}

fn point_inside_overlay(
    cursor_x: f64,
    cursor_y: f64,
    origin_x: f64,
    origin_y: f64,
    width: f64,
    height: f64,
) -> bool {
    cursor_x >= origin_x
        && cursor_x < origin_x + width
        && cursor_y >= origin_y
        && cursor_y < origin_y + height
}

/// Hit-test the pointer against this window using native screen coordinates.
///
/// WKWebView can skip CSS and JavaScript hover updates while the floating window is not key.
/// Sampling the native pointer gives the overlay the same feedback above other applications.
#[tauri::command]
fn overlay_cursor_inside(window: tauri::WebviewWindow) -> Result<bool, String> {
    #[cfg(target_os = "macos")]
    {
        use objc2_app_kit::{NSEvent, NSWindow};

        let pointer = window.ns_window().map_err(|e| e.to_string())?;
        // SAFETY: Tauri returns the live NSWindow owned by this WebviewWindow.
        let native: &NSWindow = unsafe { &*pointer.cast::<NSWindow>() };
        let frame = native.frame();
        let cursor = NSEvent::mouseLocation();
        return Ok(point_inside_overlay(
            cursor.x,
            cursor.y,
            frame.origin.x,
            frame.origin.y,
            frame.size.width,
            frame.size.height,
        ));
    }

    #[cfg(not(target_os = "macos"))]
    {
        let cursor = window.cursor_position().map_err(|e| e.to_string())?;
        let origin = window.outer_position().map_err(|e| e.to_string())?;
        let size = window.outer_size().map_err(|e| e.to_string())?;
        Ok(point_inside_overlay(
            cursor.x,
            cursor.y,
            f64::from(origin.x),
            f64::from(origin.y),
            f64::from(size.width),
            f64::from(size.height),
        ))
    }
}

#[tauri::command]
fn sync_tray(
    controls: State<'_, TrayControls>,
    recording: bool,
    llm_enabled: bool,
) -> Result<(), String> {
    controls
        .llm
        .set_checked(llm_enabled)
        .map_err(|e| e.to_string())?;
    controls
        .recording
        .set_text(if recording {
            "Stop Recording"
        } else {
            "Start Recording"
        })
        .map_err(|e| e.to_string())
}

fn update_tray_tooltip(app: &AppHandle, state: &BackendState) {
    let tooltip = match state {
        BackendState::Starting => "Ground Control - Starting…",
        BackendState::Running => "Ground Control - Running",
        BackendState::Restarting => "Ground Control - Restarting…",
        BackendState::Failed => "Ground Control - Failed",
    };
    if let Some(tray) = app.tray_by_id(TRAY_ID) {
        let _ = tray.set_tooltip(Some(tooltip));
    }
}

/// Emit a `backend-status-changed` event to all open windows so the frontend
/// can react to backend lifecycle transitions without polling.
fn emit_backend_status(app: &AppHandle, status: &BackendStatus) {
    let _ = app.emit("backend-status-changed", status.clone());
}

/// Set the backend state and error message, then update the tray tooltip and notify the webview.
///
/// Every state mutation goes through here so the status, tooltip and event cannot drift apart.
/// Set any other fields (e.g. `restart_attempts`) before calling so the event carries them.
fn transition_backend_state(
    app: &AppHandle,
    status: &mut BackendStatus,
    state: BackendState,
    error: Option<String>,
) {
    status.state = state;
    status.error = error;
    update_tray_tooltip(app, &status.state);
    emit_backend_status(app, status);
}

fn setup_tray(app: &AppHandle) -> tauri::Result<()> {
    let show = MenuItem::with_id(app, MENU_SHOW, "Show Window", true, None::<&str>)?;
    let llm = CheckMenuItem::with_id(
        app,
        MENU_LLM,
        "LLM Post-processing",
        true,
        false,
        None::<&str>,
    )?;
    let recording = MenuItem::with_id(app, MENU_RECORDING, "Start Recording", true, None::<&str>)?;
    let settings = MenuItem::with_id(app, MENU_SETTINGS, "Settings", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, MENU_QUIT, "Quit Ground Control", true, None::<&str>)?;
    let menu = Menu::with_items(
        app,
        &[
            &show,
            &PredefinedMenuItem::separator(app)?,
            &llm,
            &recording,
            &PredefinedMenuItem::separator(app)?,
            &settings,
            &PredefinedMenuItem::separator(app)?,
            &quit,
        ],
    )?;
    app.manage(TrayControls { llm, recording });
    let app_for_menu = app.clone();
    let app_for_tray = app.clone();

    let tray_builder = TrayIconBuilder::with_id(TRAY_ID)
        .tooltip("Ground Control - Starting…")
        .menu(&menu)
        // Left click opens the main window; the menu stays on right click on macOS too.
        .show_menu_on_left_click(false);
    #[cfg(target_os = "macos")]
    let tray_builder = tray_builder.icon_templated(tauri::image::Image::from_bytes(
        include_bytes!("../icons/tray-template.png"),
    )?);
    #[cfg(not(target_os = "macos"))]
    let tray_builder = tray_builder.icon(
        app.default_window_icon()
            .expect("missing default window icon")
            .clone(),
    );
    tray_builder
        .on_menu_event(move |_tray, event| {
            let id = event.id().as_ref();
            match id {
                MENU_SHOW => {
                    if let Some(window) = app_for_menu.get_webview_window("main") {
                        let _ = window.show();
                        let _ = window.set_focus();
                    }
                }
                MENU_LLM => {
                    let _ = app_for_menu.emit_to("main", "tray-llm-toggle", ());
                }
                MENU_RECORDING => {
                    let _ = app_for_menu.emit_to("main", "recording-toggled", ());
                }
                MENU_SETTINGS => {
                    if let Some(window) = app_for_menu.get_webview_window("main") {
                        let _ = window.show();
                        let _ = window.set_focus();
                        let _ = window.emit("navigate", "/settings");
                    }
                }
                MENU_QUIT => {
                    app_for_menu.exit(0);
                }
                _ => {}
            }
        })
        .on_tray_icon_event(move |_tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                if let Some(window) = app_for_tray.get_webview_window("main") {
                    let _ = window.show();
                    let _ = window.set_focus();
                }
            }
        })
        .build(app)?;

    Ok(())
}

// ---------------------------------------------------------------------------
// Management loop - dev mode
// ---------------------------------------------------------------------------

/// In dev mode the Python backend is started externally (`python -m groundcontrol`).
/// This task polls until healthy then monitors continuously, auto-retrying on failure.
async fn run_dev_mode(
    app: AppHandle,
    status: Arc<Mutex<BackendStatus>>,
    restart_notify: Arc<tokio::sync::Notify>,
) {
    let port = status.lock().await.port;

    loop {
        {
            let mut s = status.lock().await;
            transition_backend_state(&app, &mut s, BackendState::Starting, None);
        }

        let healthy = tokio::select! {
            result = wait_for_healthy(port, STARTUP_TIMEOUT) => result,
            _ = restart_notify.notified() => false,
        };

        if !healthy {
            {
                let mut s = status.lock().await;
                transition_backend_state(
                    &app,
                    &mut s,
                    BackendState::Failed,
                    Some(
                        "Backend did not respond within timeout \
                         (dev mode - is `python -m groundcontrol` running?)"
                            .to_string(),
                    ),
                );
            }
            // Retry automatically after 10 s, or immediately on manual restart.
            tokio::select! {
                _ = restart_notify.notified() => {}
                _ = sleep(Duration::from_secs(10)) => {}
            }
            continue;
        }

        {
            let mut s = status.lock().await;
            transition_backend_state(&app, &mut s, BackendState::Running, None);
        }
        let mut last_poll = SystemTime::now();

        // Monitor until health failure or manual restart request.
        loop {
            tokio::select! {
                _ = restart_notify.notified() => break,
                _ = sleep(HEALTH_POLL_INTERVAL) => {
                    #[cfg(target_os = "macos")]
                    refresh_floating_windows(&app);
                    warm_backend_after_resume(port, &mut last_poll).await;
                    if !check_health(port).await {
                        let mut s = status.lock().await;
                        transition_backend_state(&app, &mut s, BackendState::Restarting, None);
                        break;
                    }
                }
            }
        }

        sleep(Duration::from_secs(2)).await;
    }
}

// ---------------------------------------------------------------------------
// Management loop - production mode
// ---------------------------------------------------------------------------

#[derive(Debug)]
enum ExitReason {
    Terminated(Option<i32>),
    HealthFailed,
    RestartRequested,
}

/// Increment the attempt counter, set Restarting state, apply exponential backoff, and
/// return `true` if the attempt limit has been reached (caller should return).
async fn schedule_restart(
    app: &AppHandle,
    status: &Arc<Mutex<BackendStatus>>,
    attempts: &mut u32,
    fatal_msg: String,
) -> bool {
    *attempts += 1;
    let mut s = status.lock().await;
    s.restart_attempts = *attempts;
    if *attempts >= MAX_RESTART_ATTEMPTS {
        transition_backend_state(app, &mut s, BackendState::Failed, Some(fatal_msg));
        return true;
    }
    transition_backend_state(app, &mut s, BackendState::Restarting, None);
    drop(s);
    sleep(Duration::from_secs(2u64.pow(*attempts))).await;
    false
}

/// In production the Python backend runs as a supervised child process.
/// On crash it is restarted up to [`MAX_RESTART_ATTEMPTS`] times with exponential backoff.
async fn run_production_mode(
    app: AppHandle,
    status: Arc<Mutex<BackendStatus>>,
    restart_notify: Arc<tokio::sync::Notify>,
    mut early_termination: Option<tokio::sync::mpsc::Receiver<Option<i32>>>,
    mut early_error: Option<String>,
) {
    let mut attempts = 0u32;

    'outer: loop {
        if app.state::<SidecarSlot>().is_shutting_down() {
            return;
        }
        {
            let mut s = status.lock().await;
            transition_backend_state(&app, &mut s, BackendState::Starting, None);
        }

        if let Some(error) = early_error.take() {
            let mut s = status.lock().await;
            transition_backend_state(&app, &mut s, BackendState::Failed, Some(error));
            return;
        }

        let mut term_rx = if let Some(rx) = early_termination.take() {
            rx
        } else {
            let (child, stdout) = match spawn_backend_process() {
                Ok(result) => result,
                Err(error) => {
                    let mut s = status.lock().await;
                    transition_backend_state(&app, &mut s, BackendState::Failed, Some(error));
                    return;
                }
            };
            // A restart racing with app exit must not leave a backend running.
            if !app.state::<SidecarSlot>().store(child) {
                return;
            }
            attach_output_reader(stdout, Arc::clone(&status))
        };

        // Wait for the freshly-spawned process to become healthy.
        // Read the current port (may have been updated by the stdout task above).
        let port = status.lock().await.port;
        if !wait_for_healthy(port, STARTUP_TIMEOUT).await {
            app.state::<SidecarSlot>().terminate_current();
            let msg =
                format!("Backend failed to become healthy after {MAX_RESTART_ATTEMPTS} attempts");
            if schedule_restart(&app, &status, &mut attempts, msg).await {
                return;
            }
            continue 'outer;
        }

        // Successful start - reset attempt counter.
        {
            let mut s = status.lock().await;
            s.restart_attempts = 0;
            attempts = 0;
            transition_backend_state(&app, &mut s, BackendState::Running, None);
        }

        // Monitor: health polling, process termination, or manual restart.
        // Require HEALTH_FAIL_THRESHOLD consecutive failures before treating
        // the backend as crashed - a single slow GC or busy response must not
        // trigger a restart.
        let reason: ExitReason;
        let port = status.lock().await.port;
        let mut consecutive_health_failures: u32 = 0;
        let mut last_poll = SystemTime::now();

        loop {
            tokio::select! {
                result = term_rx.recv() => {
                    // recv() returns None only when the sender is dropped (task
                    // ended without sending) - treat as process exit with unknown code.
                    reason = ExitReason::Terminated(result.flatten());
                    break;
                }
                _ = restart_notify.notified() => {
                    reason = ExitReason::RestartRequested;
                    break;
                }
                _ = sleep(HEALTH_POLL_INTERVAL) => {
                    #[cfg(target_os = "macos")]
                    refresh_floating_windows(&app);
                    warm_backend_after_resume(port, &mut last_poll).await;
                    if check_health(port).await {
                        consecutive_health_failures = 0;
                    } else {
                        consecutive_health_failures += 1;
                        if consecutive_health_failures >= HEALTH_FAIL_THRESHOLD {
                            reason = ExitReason::HealthFailed;
                            break;
                        }
                    }
                }
            }
        }

        app.state::<SidecarSlot>().terminate_current();

        match reason {
            ExitReason::RestartRequested => {
                // Manual restart: reset attempt counter and restart immediately.
                attempts = 0;
                let mut s = status.lock().await;
                s.restart_attempts = 0;
                transition_backend_state(&app, &mut s, BackendState::Restarting, None);
                drop(s);
                sleep(Duration::from_secs(1)).await;
                continue 'outer;
            }
            ExitReason::Terminated(exit_code) => {
                let msg = format!(
                    "Backend terminated (exit code: {exit_code:?}) after {MAX_RESTART_ATTEMPTS} restart attempts"
                );
                if schedule_restart(&app, &status, &mut attempts, msg).await {
                    return;
                }
                continue 'outer;
            }
            ExitReason::HealthFailed => {
                let msg = format!(
                    "Backend became unhealthy after {MAX_RESTART_ATTEMPTS} restart attempts"
                );
                if schedule_restart(&app, &status, &mut attempts, msg).await {
                    return;
                }
                continue 'outer;
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Tauri commands
// ---------------------------------------------------------------------------

/// Return the current backend status to the frontend.
#[tauri::command]
async fn get_backend_status(state: State<'_, AppState>) -> Result<BackendStatus, String> {
    Ok(state.backend_status.lock().await.clone())
}

/// Request an immediate backend restart.
///
/// Returns an error if a restart is already in progress.
#[tauri::command]
async fn restart_backend(state: State<'_, AppState>) -> Result<(), String> {
    if state.backend_status.lock().await.state == BackendState::Restarting {
        return Err("A backend restart is already in progress".to_string());
    }
    state.restart_notify.notify_one();
    Ok(())
}

/// Bring the main application window to the foreground.
///
/// Called by the overlay floating button and any other surface that needs
/// to programmatically reveal the main window after it has been hidden.
#[tauri::command]
async fn show_main_window(app: AppHandle) -> Result<(), String> {
    if let Some(window) = app.get_webview_window("main") {
        window.show().map_err(|e| e.to_string())?;
        window.set_focus().map_err(|e| e.to_string())?;
    }
    Ok(())
}

/// Activate an LLM transformation mode and close the overlay menu window.
///
/// Called from the overlay-menu popup when the user selects a mode.
/// Running the backend call from Rust avoids the webview teardown race where
/// a JS fetch in-flight gets cancelled when the window is destroyed.
#[tauri::command]
async fn select_overlay_mode(app: AppHandle, mode_id: String) -> Result<(), String> {
    let url = format!("http://127.0.0.1:{BACKEND_PORT}/api/llm/modes/active");
    let body = serde_json::json!({ "mode_id": mode_id });

    // Fire the backend call.  We don't propagate the error to the frontend
    // because the window is closing regardless - failures are logged only.
    match http_client().post(&url).json(&body).send().await {
        Ok(resp) if !resp.status().is_success() => {
            let status = resp.status();
            let text = resp.text().await.unwrap_or_default();
            eprintln!("[overlay-menu] select mode: backend returned {status}: {text}");
        }
        Err(e) => {
            eprintln!("[overlay-menu] select mode: backend call failed: {e}");
        }
        Ok(_) => {}
    }

    // Notify all windows (primarily the main window) that the active mode
    // changed so they can invalidate their query caches.
    let _ = app.emit("llm-mode-changed", mode_id);

    // Destroy the popup window now that the selection is complete.
    if let Some(w) = app.get_webview_window("overlay-menu") {
        let _ = w.destroy();
    }

    Ok(())
}

/// Open a small context-menu popup window at the given screen coordinates.
///
/// Called by the overlay indicator on right-click.  The popup renders the
/// pinned LLM mode list; clicking a mode activates it and the window closes
/// itself.  Only one popup is allowed at a time - if one already exists it is
/// closed and re-created at the new position.
#[tauri::command]
async fn open_overlay_menu(
    app: AppHandle,
    x: i32,
    y: i32,
    mode_count: u32,
    can_use_modes: bool,
) -> Result<(), String> {
    use tauri::{WebviewUrl, WebviewWindowBuilder};

    // Destroy any existing menu window synchronously so we never have two at
    // once and don't need to sleep waiting for the close event to propagate.
    if let Some(existing) = app.get_webview_window("overlay-menu") {
        let _ = existing.destroy();
    }

    // Compute exact window height so there is no empty transparent space.
    //   chrome  = header (20px text + 8px top pad + 4px bottom pad) + divider (1 + 4 margin) = 37px
    //   body    = 37px per mode, or 104px for the empty-state guidance
    //   footer  = 30px (shown only when neither Local Polish nor the LLM can run modes)
    let item_h: f64 = 37.0;
    let chrome_h: f64 = 37.0;
    let footer_h: f64 = if can_use_modes { 0.0 } else { 30.0 };
    let menu_w: f64 = 220.0;
    let body_h = if mode_count == 0 {
        104.0
    } else {
        mode_count as f64 * item_h
    };
    let menu_h: f64 = chrome_h + body_h + footer_h;

    // Nudge so the menu appears just below-right of the cursor.
    let px = x as f64 + 4.0;
    let py = y as f64 + 4.0;

    let menu_builder = WebviewWindowBuilder::new(
        &app,
        "overlay-menu",
        WebviewUrl::App("overlay-menu.html".into()),
    )
    .title("")
    .inner_size(menu_w, menu_h)
    .position(px, py)
    .decorations(false)
    .resizable(false)
    .transparent(true)
    .shadow(true)
    .always_on_top(true)
    .skip_taskbar(true)
    .focused(true)
    .visible(false);
    #[cfg(target_os = "macos")]
    let menu_builder = menu_builder.visible_on_all_workspaces(true);
    let menu = menu_builder
        .build()
        .map_err(|e| format!("Failed to open overlay menu: {e}"))?;
    #[cfg(target_os = "macos")]
    configure_floating_window(&menu)
        .map_err(|e| format!("Failed to configure overlay menu: {e}"))?;
    let _ = menu.show();

    Ok(())
}

/// Close the overlay window (if it exists) and re-create it at its default position.
///
/// Called from the Settings page when the user wants to restore the floating
/// indicator after it has been accidentally closed or moved off-screen.
#[tauri::command]
async fn reopen_overlay(app: AppHandle) -> Result<(), String> {
    use tauri::{WebviewUrl, WebviewWindowBuilder};

    // Close the existing overlay window if it is still alive.
    if let Some(existing) = app.get_webview_window("overlay") {
        let _ = existing.close();
        // Give the webview a moment to tear down before recreating it.
        sleep(Duration::from_millis(150)).await;
    }

    let overlay_builder =
        WebviewWindowBuilder::new(&app, "overlay", WebviewUrl::App("overlay.html".into()))
            .title("")
            .inner_size(60.0, 44.0)
            .position(40.0, 40.0)
            .decorations(false)
            .resizable(false)
            .transparent(true)
            .shadow(false)
            .always_on_top(true)
            .skip_taskbar(true)
            .focusable(false)
            .accept_first_mouse(true)
            .visible(false);
    #[cfg(target_os = "macos")]
    let overlay_builder = overlay_builder
        .visible_on_all_workspaces(true)
        .focused(false);
    let overlay = overlay_builder
        .build()
        .map_err(|e| format!("Failed to open overlay window: {e}"))?;
    #[cfg(target_os = "macos")]
    configure_floating_window(&overlay)
        .map_err(|e| format!("Failed to configure overlay window: {e}"))?;
    let _ = overlay.show();

    Ok(())
}

/// Map a privacy pane name to its macOS System Settings deep link.
#[cfg(any(target_os = "macos", test))]
fn privacy_settings_url(pane: &str) -> Result<&'static str, String> {
    match pane {
        "accessibility" => {
            Ok("x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")
        }
        "input_monitoring" => {
            Ok("x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent")
        }
        "screen_recording" => {
            Ok("x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture")
        }
        "microphone" => {
            Ok("x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone")
        }
        _ => Err(format!("Unknown privacy settings pane: {pane}")),
    }
}

/// Open a macOS System Settings privacy pane so the user can grant or review permissions.
#[tauri::command]
async fn open_privacy_settings(app: AppHandle, pane: String) -> Result<(), String> {
    #[cfg(target_os = "macos")]
    {
        use tauri_plugin_opener::OpenerExt;
        let url = privacy_settings_url(&pane)?;
        return app
            .opener()
            .open_url(url, None::<&str>)
            .map_err(|e| format!("Failed to open System Settings: {e}"));
    }
    #[cfg(not(target_os = "macos"))]
    {
        let _ = (app, pane);
        Err("Privacy settings are only available on macOS.".to_string())
    }
}

/// Read the app’s privacy grants without prompting.
#[tauri::command]
fn mac_permission_status() -> permissions::PermissionStatus {
    permissions::status()
}

/// Ask only on explicit user action. A denied microphone grant can be changed in Settings.
#[tauri::command]
async fn request_mac_permission(
    app: AppHandle,
    pane: String,
) -> Result<permissions::PermissionStatus, String> {
    #[cfg(target_os = "macos")]
    {
        privacy_settings_url(&pane)?;
        let current = permissions::status();
        match pane.as_str() {
            "accessibility" if current.accessibility != Some(true) => {
                permissions::reset_privacy_grant("Accessibility");
                permissions::prompt_accessibility();
            }
            "input_monitoring" if current.input_monitoring != Some(true) => {
                permissions::reset_privacy_grant("ListenEvent");
                tauri::async_runtime::spawn_blocking(permissions::prompt_input_monitoring)
                    .await
                    .map_err(|e| e.to_string())?;
            }
            "screen_recording" if current.screen_recording != Some(true) => {
                permissions::reset_privacy_grant("ScreenCapture");
                tauri::async_runtime::spawn_blocking(permissions::prompt_screen_recording)
                    .await
                    .map_err(|e| e.to_string())?;
            }
            "microphone" if current.microphone.is_none() => {
                tauri::async_runtime::spawn_blocking(|| {
                    permissions::prompt_microphone(Duration::from_secs(120))
                })
                .await
                .map_err(|e| e.to_string())?;
                return Ok(permissions::status());
            }
            _ => {}
        }
        open_privacy_settings(app, pane).await?;
        Ok(permissions::status())
    }
    #[cfg(not(target_os = "macos"))]
    {
        let _ = (app, pane);
        Err("Privacy permissions are only available on macOS.".to_string())
    }
}

/// Restart Ground Control so the backend re-registers global hotkeys with the new permissions.
///
/// Uses `request_restart` so the normal exit path runs first (the sidecar is shut down
/// cleanly and its instance lock released before the new process starts).
#[tauri::command]
fn restart_app(app: AppHandle) {
    app.request_restart();
}

// ---------------------------------------------------------------------------
// Entry point
// ---------------------------------------------------------------------------

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    // Test builds must never run against a real installation's data.
    #[cfg(feature = "update-e2e")]
    if let Err(message) = updater::e2e::require_isolated_data() {
        eprintln!("[update-e2e] {message}");
        std::process::exit(2);
    }

    let backend_status = Arc::new(Mutex::new(BackendStatus::new()));
    let restart_notify = Arc::new(tokio::sync::Notify::new());

    // Clones for the management task (the originals move into AppState).
    let status_for_task = Arc::clone(&backend_status);
    let notify_for_task = Arc::clone(&restart_notify);

    let sidecar_slot = SidecarSlot::new();
    let (mut early_termination, mut early_error) = if cfg!(debug_assertions) {
        (None, None)
    } else {
        match prepare_early_backend(&sidecar_slot, &backend_status) {
            Ok(receiver) => (Some(receiver), None),
            Err(error) => (None, Some(error)),
        }
    };

    let builder = tauri::Builder::default()
        // Must be registered first so a second launch exits before any other plugin initialises.
        .plugin(tauri_plugin_single_instance::init(|app, args, _cwd| {
            #[cfg(feature = "update-e2e")]
            if updater::e2e::handle_forwarded_args(app, &args) {
                return;
            }
            #[cfg(not(feature = "update-e2e"))]
            let _ = &args;
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_opener::init())
        .manage(AppState {
            backend_status,
            restart_notify,
        })
        .manage(sidecar_slot)
        .manage(updater::PendingUpdate::<Update>::new())
        .setup(move |app| {
            let app_handle = app.handle().clone();

            #[cfg(target_os = "macos")]
            if let Err(error) = hotkeys::setup(&app_handle) {
                eprintln!("Could not register macOS shortcuts: {error}");
            }
            setup_tray(&app_handle)?;
            #[cfg(target_os = "macos")]
            if !configure_overlay_application_policy() {
                eprintln!("Could not enable the macOS overlay utility policy");
            }
            #[cfg(target_os = "macos")]
            if let Some(overlay) = app.get_webview_window("overlay") {
                if let Err(error) = configure_floating_window(&overlay) {
                    eprintln!("Could not configure full-screen overlay behavior: {error}");
                }
            }

            let app_for_task = app_handle.clone();
            tauri::async_runtime::spawn(async move {
                if cfg!(debug_assertions) {
                    run_dev_mode(app_for_task, status_for_task, notify_for_task).await;
                } else {
                    run_production_mode(
                        app_for_task,
                        status_for_task,
                        notify_for_task,
                        early_termination.take(),
                        early_error.take(),
                    )
                    .await;
                }
            });

            Ok(())
        })
        .on_window_event(|window, event| {
            match window.label() {
                "main" => {
                    // Intercept the close button: hide instead of destroy so
                    // the window can be restored from the system tray or overlay.
                    if let WindowEvent::CloseRequested { api, .. } = event {
                        api.prevent_close();
                        let _ = window.hide();
                    }
                }
                "overlay-menu" => {
                    // Close the popup when it loses focus (user clicked elsewhere).
                    // Deferred by 500 ms so that a button mousedown can invoke
                    // `select_overlay_mode` (which destroys the window itself)
                    // before this fallback cleanup fires.
                    if let WindowEvent::Focused(false) = event {
                        let app = window.app_handle().clone();
                        tauri::async_runtime::spawn(async move {
                            sleep(Duration::from_millis(500)).await;
                            if let Some(w) = app.get_webview_window("overlay-menu") {
                                let _ = w.destroy();
                            }
                        });
                    }
                }
                _ => {}
            }
        })
        .invoke_handler(tauri::generate_handler![
            get_backend_status,
            restart_backend,
            sync_tray,
            #[cfg(target_os = "macos")]
            hotkeys::configure_hotkeys,
            reopen_overlay,
            overlay_cursor_inside,
            show_main_window,
            open_overlay_menu,
            select_overlay_mode,
            open_privacy_settings,
            mac_permission_status,
            request_mac_permission,
            restart_app,
            updater::check_for_update,
            updater::download_update,
            updater::install_update,
            updater::open_release_page,
            native_paste::paste_clipboard,
        ]);

    // macOS gets the standard application menu (About, Edit, Window, Quit and the
    // Cmd+C/V/X/A key equivalents that WKWebView text fields rely on).
    #[cfg(target_os = "macos")]
    let builder = builder.menu(|app| Menu::default(app));

    builder
        .build(tauri::generate_context!())
        .expect("error while building Ground Control")
        .run(|app, event| match event {
            RunEvent::Exit => {
                app.state::<SidecarSlot>().shutdown();
            }
            // Clicking the Dock icon while the main window is hidden reopens it.
            #[cfg(target_os = "macos")]
            RunEvent::Reopen {
                has_visible_windows,
                ..
            } => {
                if !has_visible_windows {
                    if let Some(window) = app.get_webview_window("main") {
                        let _ = window.show();
                        let _ = window.set_focus();
                    }
                }
            }
            _ => {}
        });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn resume_gap_detection_ignores_normal_health_polls() {
        assert!(!is_wake_gap(Duration::from_secs(5)));
        assert!(!is_wake_gap(Duration::from_secs(12)));
        assert!(is_wake_gap(WAKE_GAP_THRESHOLD));
        assert!(is_wake_gap(Duration::from_secs(120)));
    }

    #[test]
    fn privacy_settings_urls_cover_supported_panes() {
        assert!(privacy_settings_url("accessibility")
            .unwrap()
            .ends_with("Privacy_Accessibility"));
        assert!(privacy_settings_url("input_monitoring")
            .unwrap()
            .ends_with("Privacy_ListenEvent"));
        assert!(privacy_settings_url("screen_recording")
            .unwrap()
            .ends_with("Privacy_ScreenCapture"));
        assert!(privacy_settings_url("microphone")
            .unwrap()
            .ends_with("Privacy_Microphone"));
    }

    #[test]
    fn privacy_settings_url_rejects_unknown_pane() {
        assert!(privacy_settings_url("../../etc/passwd").is_err());
    }

    #[test]
    fn mac_permission_status_serializes_all_fields() {
        let value = serde_json::to_value(permissions::status()).unwrap();
        assert!(value.get("accessibility").is_some());
        assert!(value.get("input_monitoring").is_some());
        assert!(value.get("screen_recording").is_some());
        assert!(value.get("microphone").is_some());
    }

    #[test]
    fn overlay_accepts_first_mouse_without_taking_focus() {
        for raw in [
            include_str!("../tauri.conf.json"),
            include_str!("../tauri.macos.conf.json"),
        ] {
            let config: serde_json::Value = serde_json::from_str(raw).unwrap();
            let overlay = config["app"]["windows"]
                .as_array()
                .unwrap()
                .iter()
                .find(|window| window["width"] == 60)
                .unwrap();
            assert_eq!(overlay["acceptFirstMouse"], true);
            assert_eq!(overlay["focusable"], false);
            assert_eq!(overlay["focus"], false);
            assert_eq!(overlay["alwaysOnTop"], true);
            if overlay.get("visibleOnAllWorkspaces").is_some() {
                assert_eq!(overlay["visibleOnAllWorkspaces"], true);
            }
        }
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn floating_window_joins_full_screen_spaces() {
        use objc2_app_kit::NSWindowCollectionBehavior as Behavior;

        let behavior = floating_collection_behavior();
        assert!(behavior.contains(Behavior::CanJoinAllSpaces));
        assert!(behavior.contains(Behavior::CanJoinAllApplications));
        assert!(behavior.contains(Behavior::FullScreenAuxiliary));
        assert!(behavior.contains(Behavior::Stationary));
        assert!(behavior.contains(Behavior::IgnoresCycle));
        assert_eq!(floating_window_level(), objc2_app_kit::NSStatusWindowLevel);
    }

    #[test]
    fn overlay_hit_test_uses_half_open_bounds() {
        assert!(point_inside_overlay(40.0, 40.0, 40.0, 40.0, 60.0, 44.0));
        assert!(point_inside_overlay(99.5, 83.5, 40.0, 40.0, 60.0, 44.0));
        assert!(!point_inside_overlay(100.0, 62.0, 40.0, 40.0, 60.0, 44.0));
        assert!(!point_inside_overlay(70.0, 84.0, 40.0, 40.0, 60.0, 44.0));
        assert!(!point_inside_overlay(39.5, 62.0, 40.0, 40.0, 60.0, 44.0));
    }
}
