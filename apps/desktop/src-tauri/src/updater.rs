//! Auto-update commands: check for a signed release, install it and open its release page.
//!
//! Pure logic (URL building, version validation, mapping, progress throttling, error
//! classification) sits at the top and is unit-tested; the Tauri-bound commands are at the bottom.

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, MutexGuard, PoisonError};
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_updater::{Update, UpdaterExt};

use crate::sidecar::SidecarSlot;

mod backup;
mod policy;
mod staging;

/// Releases page of the provisional release host (decision D5).
///
/// Must stay identical to `$UPDATE_RELEASES_BASE_URL` in `scripts/new-update-manifest.ps1`.
pub const RELEASES_PAGE_URL: &str = "https://github.com/GautamVhavle/Ground-Control/releases";

/// Request timeout for the update manifest check.
pub const UPDATE_CHECK_TIMEOUT: Duration = Duration::from_secs(10);

/// Event carrying [`DownloadProgress`] while the installer downloads.
pub const EVENT_UPDATE_PROGRESS: &str = "update://progress";

/// Event emitted once the download finished and the installer is about to start.
pub const EVENT_UPDATE_INSTALLING: &str = "update://installing";

/// Event emitted immediately before the relaunched app replaces the current process.
pub const EVENT_UPDATE_RESTARTING: &str = "update://restarting";

/// Longest accepted version string.
const MAX_VERSION_LEN: usize = 64;

/// Minimum spacing between progress events so a fast download does not flood the webview.
const PROGRESS_EMIT_INTERVAL: Duration = Duration::from_millis(100);

const MSG_NO_PENDING_UPDATE: &str = "No update is available to install. Check for updates first.";
const MSG_ALREADY_INSTALLING: &str = "An update is already being installed.";
const MSG_CHECK_FAILED: &str = "The update check failed. Check your connection and try again.";
const MSG_DOWNLOAD_FAILED: &str =
    "The update could not be downloaded. Check your connection and try again.";
const MSG_VERIFY_FAILED: &str =
    "The downloaded update could not be verified and was not installed.";
const MSG_INSTALL_FAILED: &str = "The update could not be installed. Please try again later.";
const MSG_NOT_DOWNLOADED: &str = "The update has not finished downloading. Try again.";
const MSG_STAGE_FAILED: &str = "The downloaded update could not be saved. Please try again.";
const MSG_INVALID_VERSION: &str = "Invalid version.";
const MSG_OPEN_FAILED: &str = "The release page could not be opened.";

// ---------------------------------------------------------------------------
// Pure logic
// ---------------------------------------------------------------------------

/// Release page URL for `version`; the caller must have validated `version`.
pub fn release_url_for(version: &str) -> String {
    format!("{RELEASES_PAGE_URL}/tag/v{version}")
}

/// Check that `version` is a bounded, semver-like token starting with a digit.
///
/// Only `[0-9A-Za-z.+-]` is allowed, so the value cannot add path segments, queries or fragments.
pub fn is_valid_version(version: &str) -> bool {
    !version.is_empty()
        && version.len() <= MAX_VERSION_LEN
        && version.starts_with(|c: char| c.is_ascii_digit())
        && version
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '+' | '-'))
}

/// URL to open for `version`: the releases page for `None` or an empty string, otherwise the
/// release page of that version. Errors with a user-safe message on an invalid version.
pub fn release_target_url(version: Option<&str>) -> Result<String, &'static str> {
    match version {
        None | Some("") => Ok(RELEASES_PAGE_URL.to_string()),
        Some(v) if is_valid_version(v) => Ok(release_url_for(v)),
        Some(_) => Err(MSG_INVALID_VERSION),
    }
}

/// Read-only view of an available update, so the mapping can be tested without a real `Update`.
pub trait UpdateSource {
    /// Version announced by the manifest.
    fn version(&self) -> &str;
    /// Version of the running app.
    fn current_version(&self) -> &str;
    /// Release notes from the manifest.
    fn notes(&self) -> Option<&str>;
    /// Publication date exactly as written in the manifest (RFC 3339).
    fn pub_date(&self) -> Option<String>;
}

impl UpdateSource for Update {
    fn version(&self) -> &str {
        &self.version
    }

    fn current_version(&self) -> &str {
        &self.current_version
    }

    fn notes(&self) -> Option<&str> {
        self.body.as_deref()
    }

    fn pub_date(&self) -> Option<String> {
        self.raw_json
            .get("pub_date")
            .and_then(serde_json::Value::as_str)
            .map(str::to_owned)
    }
}

/// Update description returned to the frontend (JSON fields are snake_case).
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct UpdateInfo {
    /// Version announced by the manifest.
    pub version: String,
    /// Version of the running app.
    pub current_version: String,
    /// Release notes, if the manifest has any.
    pub notes: Option<String>,
    /// Publication date (RFC 3339) as written in the manifest.
    pub pub_date: Option<String>,
    /// Release page for this version.
    pub release_url: String,
}

impl UpdateInfo {
    /// Map an update source; an unsafe announced version falls back to the releases page.
    pub fn from_source(source: &impl UpdateSource) -> Self {
        let version = source.version();
        let release_url =
            release_target_url(Some(version)).unwrap_or_else(|_| RELEASES_PAGE_URL.to_string());
        Self {
            version: version.to_string(),
            current_version: source.current_version().to_string(),
            notes: source.notes().map(str::to_owned),
            pub_date: source.pub_date(),
            release_url,
        }
    }
}

/// Payload of [`EVENT_UPDATE_PROGRESS`].
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct DownloadProgress {
    /// Bytes received so far.
    pub downloaded: u64,
    /// Total size in bytes, or `None` when the server did not announce it.
    pub total: Option<u64>,
}

/// Accumulates chunk sizes and decides when a progress event is worth emitting.
#[derive(Debug, Default)]
pub struct ProgressTracker {
    downloaded: u64,
    last_emit: Option<Instant>,
}

impl ProgressTracker {
    /// Create a tracker with nothing downloaded.
    pub fn new() -> Self {
        Self::default()
    }

    /// Record a chunk; returns progress for the first chunk, the final chunk, and at most
    /// one event per [`PROGRESS_EMIT_INTERVAL`] in between.
    pub fn record(
        &mut self,
        chunk: usize,
        total: Option<u64>,
        now: Instant,
    ) -> Option<DownloadProgress> {
        self.downloaded = self.downloaded.saturating_add(chunk as u64);
        let finished = total.is_some_and(|t| self.downloaded >= t);
        let due = self
            .last_emit
            .is_none_or(|last| now.duration_since(last) >= PROGRESS_EMIT_INTERVAL);
        if !(finished || due) {
            return None;
        }
        self.last_emit = Some(now);
        Some(DownloadProgress {
            downloaded: self.downloaded,
            total,
        })
    }
}

/// Map an updater error to a short message that is safe to show (no paths, URLs or internals).
pub fn install_error_message(error: &tauri_plugin_updater::Error) -> &'static str {
    use tauri_plugin_updater::Error;
    match error {
        Error::Reqwest(_) | Error::Network(_) | Error::ReleaseNotFound => MSG_DOWNLOAD_FAILED,
        Error::Minisign(_)
        | Error::Base64(_)
        | Error::SignatureUtf8(_)
        | Error::SignedVersionMismatch { .. }
        | Error::MissingSignedVersion => MSG_VERIFY_FAILED,
        _ => MSG_INSTALL_FAILED,
    }
}

// ---------------------------------------------------------------------------
// Managed state
// ---------------------------------------------------------------------------

/// The update found by the last successful check, plus a guard against concurrent installs.
pub struct PendingUpdate<U = Update> {
    update: Mutex<Option<U>>,
    prepared: Mutex<Option<PreparedUpdate>>,
    installing: AtomicBool,
}

/// A fully downloaded archive whose digest has already been checked once.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PreparedUpdate {
    archive_path: PathBuf,
    sha256: String,
    size: u64,
}

/// Released when dropped so a failed install can be retried.
pub struct InstallGuard<'a, U> {
    owner: &'a PendingUpdate<U>,
}

impl<U> Drop for InstallGuard<'_, U> {
    fn drop(&mut self) {
        self.owner.installing.store(false, Ordering::SeqCst);
    }
}

impl<U: Clone> Default for PendingUpdate<U> {
    fn default() -> Self {
        Self::new()
    }
}

impl<U: Clone> PendingUpdate<U> {
    /// Create an empty state.
    pub fn new() -> Self {
        Self {
            update: Mutex::new(None),
            prepared: Mutex::new(None),
            installing: AtomicBool::new(false),
        }
    }

    fn lock(&self) -> MutexGuard<'_, Option<U>> {
        self.update.lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// Replace the stored update.
    pub fn set(&self, update: Option<U>) {
        let clear_prepared = update.is_none();
        *self.lock() = update;
        if clear_prepared {
            self.clear_prepared();
        }
    }

    /// Clone the stored update so the lock is never held across an await.
    pub fn snapshot(&self) -> Option<U> {
        self.lock().clone()
    }

    /// Store a verified archive; a previous staged archive is removed first.
    pub fn set_prepared(&self, prepared: Option<PreparedUpdate>) {
        let mut guard = self.prepared.lock().unwrap_or_else(PoisonError::into_inner);
        if let Some(previous) = guard.take() {
            let keep = prepared
                .as_ref()
                .is_some_and(|next| next.archive_path == previous.archive_path);
            if !keep {
                staging::remove_staged(&previous.archive_path);
            }
        }
        *guard = prepared;
    }

    /// Snapshot the verified archive metadata without holding a lock across an await.
    pub fn prepared(&self) -> Option<PreparedUpdate> {
        self.prepared
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .clone()
    }

    /// Remove a staged archive and forget that it exists.
    pub fn clear_prepared(&self) {
        if let Some(previous) = self
            .prepared
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .take()
        {
            staging::remove_staged(&previous.archive_path);
        }
    }

    /// Claim the install slot; `None` when another install is running.
    pub fn begin_install(&self) -> Option<InstallGuard<'_, U>> {
        self.installing
            .compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
            .ok()
            .map(|_| InstallGuard { owner: self })
    }
}

// ---------------------------------------------------------------------------
// Tauri commands
// ---------------------------------------------------------------------------

/// Check the update endpoint.
///
/// Returns `Ok(None)` only when the endpoint reports no update. Check failures return a
/// user-safe error so the manual Settings flow never reports them as up to date.
#[tauri::command]
pub async fn check_for_update(
    app: AppHandle,
    pending: State<'_, PendingUpdate>,
) -> Result<Option<UpdateInfo>, String> {
    let exit_app = app.clone();
    let updater = match app
        .updater_builder()
        .timeout(UPDATE_CHECK_TIMEOUT)
        // Replaces the plugin default, so it must still run the app cleanup itself.
        .on_before_exit(move || {
            exit_app.state::<SidecarSlot>().shutdown();
            exit_app.cleanup_before_exit();
        })
        .build()
    {
        Ok(updater) => updater,
        Err(e) => {
            eprintln!("[updater] could not build updater: {e}");
            pending.set(None);
            return Err(MSG_CHECK_FAILED.to_string());
        }
    };

    match updater.check().await {
        Ok(Some(update)) => {
            if !policy::is_newer_version(&update.current_version, &update.version) {
                pending.set(None);
                return Ok(None);
            }
            let info = UpdateInfo::from_source(&update);
            pending.set(Some(update));
            Ok(Some(info))
        }
        Ok(None) => {
            pending.set(None);
            Ok(None)
        }
        Err(e) => {
            eprintln!("[updater] update check failed: {e}");
            pending.set(None);
            Err(MSG_CHECK_FAILED.to_string())
        }
    }
}

/// Download and signature-verify the update found by [`check_for_update`].
///
/// The verified archive is staged on disk. Installation stays a separate user action so
/// automatic downloads never close the app unexpectedly.
#[tauri::command]
pub async fn download_update(
    app: AppHandle,
    pending: State<'_, PendingUpdate>,
) -> Result<(), String> {
    let Some(mut update) = pending.snapshot() else {
        return Err(MSG_NO_PENDING_UPDATE.to_string());
    };
    let Some(_guard) = pending.begin_install() else {
        return Err(MSG_ALREADY_INSTALLING.to_string());
    };
    if pending.prepared().is_some() {
        return Ok(());
    }

    update.timeout = None;
    let mut tracker = ProgressTracker::new();
    let progress_app = app.clone();
    let bytes = update
        .download(
            move |chunk, total| {
                if let Some(progress) = tracker.record(chunk, total, Instant::now()) {
                    let _ = progress_app.emit(EVENT_UPDATE_PROGRESS, progress);
                }
            },
            || {},
        )
        .await
        .map_err(|error| {
            eprintln!("[updater] download failed: {error}");
            install_error_message(&error).to_string()
        })?;

    let root = backup::data_roots().local.join("updates");
    staging::cleanup_stale(&root, Duration::from_secs(24 * 60 * 60));
    let staged = staging::stage_archive(&root, &update.version, &bytes).map_err(|error| {
        eprintln!("[updater] could not stage archive: {error}");
        MSG_STAGE_FAILED.to_string()
    })?;
    pending.set_prepared(Some(PreparedUpdate {
        archive_path: staged.path,
        sha256: staged.sha256,
        size: staged.size,
    }));
    Ok(())
}

/// Install the staged update, create a user-data backup, stop the sidecar and relaunch.
///
/// Emits [`EVENT_UPDATE_INSTALLING`] before replacing the app and [`EVENT_UPDATE_RESTARTING`]
/// immediately before relaunch on macOS. A failed install leaves the current app bundle in
/// place; the backend supervisor restarts the sidecar if it had already been stopped.
#[tauri::command]
pub async fn install_update(
    app: AppHandle,
    pending: State<'_, PendingUpdate>,
) -> Result<(), String> {
    let Some(update) = pending.snapshot() else {
        return Err(MSG_NO_PENDING_UPDATE.to_string());
    };
    let Some(prepared) = pending.prepared() else {
        return Err(MSG_NOT_DOWNLOADED.to_string());
    };
    let Some(_guard) = pending.begin_install() else {
        return Err(MSG_ALREADY_INSTALLING.to_string());
    };

    let bytes = match staging::verify_staged(&prepared.archive_path, &prepared.sha256) {
        Ok(bytes) => bytes,
        Err(message) => {
            pending.clear_prepared();
            return Err(message);
        }
    };

    let _ = app.emit(EVENT_UPDATE_INSTALLING, ());
    app.state::<SidecarSlot>().terminate_current();

    let label = format!("{}-to-{}", update.current_version, update.version);
    if let Err(error) = backup::backup_before_update(&backup::data_roots(), &label) {
        eprintln!("[updater] could not back up user data before install: {error}");
        return Err(MSG_INSTALL_FAILED.to_string());
    }

    if let Err(error) = update.install(&bytes) {
        eprintln!("[updater] install failed: {error}");
        return Err(install_error_message(&error).to_string());
    }

    pending.clear_prepared();
    let _ = app.emit(EVENT_UPDATE_RESTARTING, ());
    app.restart();
}

/// Open the releases page, or the page of `version`, in the default browser.
///
/// The URL is built from [`RELEASES_PAGE_URL`]; the frontend only supplies a validated version.
#[tauri::command]
pub async fn open_release_page(app: AppHandle, version: Option<String>) -> Result<(), String> {
    let url = release_target_url(version.as_deref()).map_err(str::to_string)?;
    app.opener().open_url(url, None::<&str>).map_err(|e| {
        eprintln!("[updater] could not open release page: {e}");
        MSG_OPEN_FAILED.to_string()
    })
}

/// Test-only command-line driver for `scripts/test-update-e2e.ps1` (feature `update-e2e`).
///
/// The script starts the installed app normally, then runs the same executable again with
/// `--update-e2e-check` or `--update-e2e-install` plus `--update-e2e-out <file>`. The single-instance
/// plugin forwards those arguments to the running app and the second process exits at once, so
/// the running app executes the real [`check_for_update`] / [`install_update`] commands and
/// writes the outcome to the out file: `null` or an `UpdateInfo` object for a check,
/// `{"error": "<message>"}` for a failed install. A successful install stops the sidecar,
/// starts the installer and exits the app, so it never writes a result.
///
/// The flags are never the first instance's own arguments because the updater forwards those to
/// the relaunched app, which would then repeat the update.
#[cfg(feature = "update-e2e")]
pub mod e2e {
    use std::path::{Path, PathBuf};

    use super::*;

    /// Run the update check and report the result.
    pub const FLAG_CHECK: &str = "--update-e2e-check";
    /// Run the update check, then download, verify and install the update.
    pub const FLAG_INSTALL: &str = "--update-e2e-install";
    /// File the outcome is written to; required with either action flag.
    pub const FLAG_OUT: &str = "--update-e2e-out";
    /// Environment variable that redirects the local data directory of the app and its sidecar.
    pub const ENV_LOCAL_APPDATA: &str = "GROUNDCONTROL_LOCAL_APPDATA_DIR";
    /// Environment variable that redirects the roaming data directory of the app and its sidecar.
    pub const ENV_ROAMING_APPDATA: &str = "GROUNDCONTROL_ROAMING_APPDATA_DIR";

    /// What the script asked the running app to do.
    #[derive(Debug, Clone, Copy, PartialEq, Eq)]
    pub enum Action {
        /// Check only.
        Check,
        /// Check, then install.
        Install,
    }

    /// A parsed `--update-e2e-*` command line.
    #[derive(Debug, Clone, PartialEq, Eq)]
    pub struct Request {
        /// Requested action.
        pub action: Action,
        /// Where to write the outcome.
        pub out: PathBuf,
    }

    /// Parse forwarded arguments. `None` when no action flag is present or the out file is missing
    /// or not an absolute path (a forwarded relative path would resolve against the running app's
    /// working directory). `--update-e2e-install` wins when both action flags are present.
    pub fn parse_args(args: &[String]) -> Option<Request> {
        let has = |flag: &str| args.iter().any(|a| a == flag);
        let action = if has(FLAG_INSTALL) {
            Action::Install
        } else if has(FLAG_CHECK) {
            Action::Check
        } else {
            return None;
        };
        let position = args.iter().position(|a| a == FLAG_OUT)?;
        let out = args.get(position + 1).filter(|v| !v.starts_with("--"))?;
        let out = PathBuf::from(out);
        out.is_absolute().then_some(Request { action, out })
    }

    /// Check that both data directory overrides are absolute so the app and its sidecar cannot
    /// touch a real installation's data. `read` returns the value of an environment variable.
    pub fn check_data_overrides(read: impl Fn(&str) -> Option<String>) -> Result<(), String> {
        for name in [ENV_LOCAL_APPDATA, ENV_ROAMING_APPDATA] {
            match read(name) {
                Some(value) if Path::new(value.trim()).is_absolute() => {}
                _ => {
                    return Err(format!(
                        "update-e2e builds require {name} to be set to an absolute path"
                    ))
                }
            }
        }
        Ok(())
    }

    /// Refuse to run unless the data directories are redirected (see [`check_data_overrides`]).
    pub fn require_isolated_data() -> Result<(), String> {
        check_data_overrides(|name| std::env::var(name).ok())
    }

    /// Serialise the outcome of a check.
    fn check_json(info: &Option<UpdateInfo>) -> String {
        serde_json::to_string(info).unwrap_or_else(|_| "null".to_string())
    }

    /// Serialise a failed action.
    fn error_json(message: &str) -> String {
        serde_json::json!({ "error": message }).to_string()
    }

    /// Write `contents` to `path` via a temporary file so the reader never sees a partial file.
    fn write_result(path: &Path, contents: &str) -> std::io::Result<()> {
        let mut tmp = path.as_os_str().to_owned();
        tmp.push(".tmp");
        let tmp = PathBuf::from(tmp);
        std::fs::write(&tmp, contents)?;
        std::fs::rename(&tmp, path)
    }

    /// Execute `request` through the same code the UI commands use and write the outcome.
    async fn run_request(app: AppHandle, request: Request) {
        let checked = check_for_update(app.clone(), app.state::<PendingUpdate>()).await;
        let contents = match (request.action, checked) {
            (Action::Check, Ok(info)) => check_json(&info),
            (Action::Install, Ok(Some(_))) => {
                match download_update(app.clone(), app.state::<PendingUpdate>()).await {
                    Ok(()) => match install_update(app.clone(), app.state::<PendingUpdate>()).await
                    {
                        Ok(()) => serde_json::json!({ "installed": true }).to_string(),
                        Err(message) => error_json(&message),
                    },
                    Err(message) => error_json(&message),
                }
            }
            (Action::Install, Ok(None)) => error_json(MSG_NO_PENDING_UPDATE),
            (_, Err(message)) => error_json(&message),
        };
        if let Err(e) = write_result(&request.out, &contents) {
            eprintln!("[update-e2e] could not write the result file: {e}");
        }
    }

    /// Handle arguments forwarded by the single-instance plugin; `true` when they were an
    /// update-e2e request (so the caller must not also treat them as a "show the window" launch).
    pub fn handle_forwarded_args(app: &AppHandle, args: &[String]) -> bool {
        let Some(request) = parse_args(args) else {
            return false;
        };
        tauri::async_runtime::spawn(run_request(app.clone(), request));
        true
    }

    #[cfg(test)]
    mod tests {
        use super::*;

        fn args(items: &[&str]) -> Vec<String> {
            items.iter().map(|s| (*s).to_string()).collect()
        }

        #[test]
        fn plain_launches_are_not_requests() {
            assert_eq!(parse_args(&args(&["app.exe"])), None);
            assert_eq!(parse_args(&args(&["app.exe", "--other"])), None);
            assert_eq!(parse_args(&[]), None);
        }

        #[test]
        fn check_flag_with_out_file_is_a_check_request() {
            let parsed = parse_args(&args(&[
                "app.exe",
                FLAG_CHECK,
                FLAG_OUT,
                "C:\\t\\check.json",
            ]));

            assert_eq!(
                parsed,
                Some(Request {
                    action: Action::Check,
                    out: PathBuf::from("C:\\t\\check.json")
                })
            );
        }

        #[test]
        fn install_flag_wins_over_check_and_flag_order_does_not_matter() {
            let parsed = parse_args(&args(&[
                "app.exe",
                FLAG_OUT,
                "C:\\t\\o.json",
                FLAG_CHECK,
                FLAG_INSTALL,
            ]));

            assert_eq!(
                parsed,
                Some(Request {
                    action: Action::Install,
                    out: PathBuf::from("C:\\t\\o.json")
                })
            );
        }

        #[test]
        fn action_without_a_usable_out_file_is_ignored() {
            assert_eq!(parse_args(&args(&["app.exe", FLAG_CHECK])), None);
            assert_eq!(parse_args(&args(&["app.exe", FLAG_CHECK, FLAG_OUT])), None);
            assert_eq!(
                parse_args(&args(&["app.exe", FLAG_CHECK, FLAG_OUT, ""])),
                None
            );
            assert_eq!(
                parse_args(&args(&["app.exe", FLAG_INSTALL, FLAG_OUT, FLAG_CHECK])),
                None
            );
        }

        #[test]
        fn relative_out_file_is_rejected() {
            for out in ["o.json", ".\\o.json", "..\\o.json", "dir\\o.json"] {
                assert_eq!(
                    parse_args(&args(&["app.exe", FLAG_CHECK, FLAG_OUT, out])),
                    None,
                    "{out}"
                );
                assert_eq!(
                    parse_args(&args(&["app.exe", FLAG_INSTALL, FLAG_OUT, out])),
                    None,
                    "{out}"
                );
            }
        }

        #[test]
        fn unknown_arguments_are_ignored() {
            let parsed = parse_args(&args(&[
                "app.exe",
                "--unknown",
                "value",
                FLAG_CHECK,
                "--another",
                FLAG_OUT,
                "C:\\t\\o.json",
                "trailing",
            ]));

            assert_eq!(
                parsed,
                Some(Request {
                    action: Action::Check,
                    out: PathBuf::from("C:\\t\\o.json")
                })
            );
        }

        #[test]
        fn out_file_alone_is_not_a_request() {
            assert_eq!(
                parse_args(&args(&["app.exe", FLAG_OUT, "C:\\t\\o.json"])),
                None
            );
        }

        #[test]
        fn data_overrides_must_both_be_absolute() {
            let ok = |name: &str| {
                Some(match name {
                    ENV_LOCAL_APPDATA => "C:\\scratch\\local".to_string(),
                    _ => "C:\\scratch\\roaming".to_string(),
                })
            };
            assert_eq!(check_data_overrides(ok), Ok(()));

            let missing_roaming =
                |name: &str| (name == ENV_LOCAL_APPDATA).then(|| "C:\\scratch\\local".to_string());
            assert!(check_data_overrides(missing_roaming).is_err());

            let relative = |_: &str| Some("relative\\dir".to_string());
            assert!(check_data_overrides(relative).is_err());

            let blank = |_: &str| Some("  ".to_string());
            assert!(check_data_overrides(blank).is_err());
        }

        #[test]
        fn results_serialise_as_json() {
            assert_eq!(check_json(&None), "null");
            assert_eq!(error_json("nope"), r#"{"error":"nope"}"#);
        }

        #[test]
        fn write_result_replaces_the_file_atomically() {
            let dir = std::env::temp_dir()
                .join(format!("ground-control-e2e-test-{}", std::process::id()));
            std::fs::create_dir_all(&dir).expect("create temp dir");
            let out = dir.join("result.json");

            write_result(&out, "null").expect("first write");
            write_result(&out, "{\"installed\":true}").expect("second write");

            assert_eq!(
                std::fs::read_to_string(&out).expect("read"),
                "{\"installed\":true}"
            );
            assert!(!dir.join("result.json.tmp").exists());
            std::fs::remove_dir_all(&dir).expect("cleanup");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct FakeSource {
        version: &'static str,
        notes: Option<&'static str>,
        pub_date: Option<&'static str>,
    }

    impl UpdateSource for FakeSource {
        fn version(&self) -> &str {
            self.version
        }

        fn current_version(&self) -> &str {
            "0.1.0"
        }

        fn notes(&self) -> Option<&str> {
            self.notes
        }

        fn pub_date(&self) -> Option<String> {
            self.pub_date.map(str::to_owned)
        }
    }

    #[test]
    fn release_url_for_appends_v_prefixed_version() {
        assert_eq!(
            release_url_for("0.2.0"),
            "https://github.com/GautamVhavle/Ground-Control/releases/tag/v0.2.0"
        );
        assert_eq!(
            release_url_for("1.0.0-rc.1+build.5"),
            format!("{RELEASES_PAGE_URL}/tag/v1.0.0-rc.1+build.5")
        );
    }

    #[test]
    fn valid_versions_are_accepted() {
        for v in [
            "0.1.0",
            "10.20.30",
            "1.0.0-rc.1",
            "1.0.0+build.5",
            "2.0.0-alpha-1",
        ] {
            assert!(is_valid_version(v), "{v} should be valid");
        }
        assert!(is_valid_version(&format!(
            "1{}",
            "0".repeat(MAX_VERSION_LEN - 1)
        )));
    }

    #[test]
    fn hostile_versions_are_rejected() {
        let too_long = format!("1{}", "0".repeat(MAX_VERSION_LEN));
        let cases = [
            "../../etc/passwd",
            "..",
            "1.0.0/../x",
            "1.0.0/evil",
            "1.0.0?next=http://evil",
            "1.0.0#frag",
            "1.0.0 ",
            " 1.0.0",
            "1.0 .0",
            "1.0.0\n",
            "1.0.0%2f..",
            "1.0.0\\x",
            "1.0.0@evil",
            "v1.0.0",
            "\u{0661}.0.0",
            too_long.as_str(),
        ];
        for v in cases {
            assert!(!is_valid_version(v), "{v:?} should be rejected");
            assert_eq!(
                release_target_url(Some(v)),
                Err(MSG_INVALID_VERSION),
                "{v:?}"
            );
        }
    }

    #[test]
    fn no_or_empty_version_opens_the_releases_page() {
        assert_eq!(release_target_url(None).as_deref(), Ok(RELEASES_PAGE_URL));
        assert_eq!(
            release_target_url(Some("")).as_deref(),
            Ok(RELEASES_PAGE_URL)
        );
    }

    #[test]
    fn valid_version_opens_its_release_page() {
        assert_eq!(
            release_target_url(Some("0.2.0")).as_deref(),
            Ok("https://github.com/GautamVhavle/Ground-Control/releases/tag/v0.2.0")
        );
    }

    #[test]
    fn update_info_maps_every_field() {
        let info = UpdateInfo::from_source(&FakeSource {
            version: "0.2.0",
            notes: Some("What's new"),
            pub_date: Some("2026-01-01T00:00:00Z"),
        });

        assert_eq!(
            info,
            UpdateInfo {
                version: "0.2.0".to_string(),
                current_version: "0.1.0".to_string(),
                notes: Some("What's new".to_string()),
                pub_date: Some("2026-01-01T00:00:00Z".to_string()),
                release_url: format!("{RELEASES_PAGE_URL}/tag/v0.2.0"),
            }
        );
    }

    #[test]
    fn update_info_keeps_missing_notes_and_date_as_none() {
        let info = UpdateInfo::from_source(&FakeSource {
            version: "0.2.0",
            notes: None,
            pub_date: None,
        });

        assert_eq!(info.notes, None);
        assert_eq!(info.pub_date, None);
    }

    #[test]
    fn update_info_falls_back_to_releases_page_for_unsafe_version() {
        let info = UpdateInfo::from_source(&FakeSource {
            version: "1.0.0/../x",
            notes: None,
            pub_date: None,
        });

        assert_eq!(info.release_url, RELEASES_PAGE_URL);
    }

    #[test]
    fn update_info_serialises_with_snake_case_fields() {
        let info = UpdateInfo::from_source(&FakeSource {
            version: "0.2.0",
            notes: None,
            pub_date: None,
        });
        let json = serde_json::to_value(&info).expect("serialise");

        let mut keys: Vec<&str> = json
            .as_object()
            .expect("object")
            .keys()
            .map(String::as_str)
            .collect();
        keys.sort_unstable();
        assert_eq!(
            keys,
            [
                "current_version",
                "notes",
                "pub_date",
                "release_url",
                "version"
            ]
        );
        assert!(json["notes"].is_null());
    }

    #[test]
    fn download_progress_serialises_downloaded_and_total() {
        let json = serde_json::to_value(DownloadProgress {
            downloaded: 5,
            total: None,
        })
        .expect("serialise");

        assert_eq!(json, serde_json::json!({ "downloaded": 5, "total": null }));
    }

    #[test]
    fn progress_tracker_emits_first_chunk_then_throttles() {
        let start = Instant::now();
        let mut tracker = ProgressTracker::new();

        let first = tracker.record(10, Some(100), start);
        let skipped = tracker.record(10, Some(100), start + Duration::from_millis(10));
        let due = tracker.record(10, Some(100), start + PROGRESS_EMIT_INTERVAL);

        assert_eq!(
            first,
            Some(DownloadProgress {
                downloaded: 10,
                total: Some(100)
            })
        );
        assert_eq!(skipped, None);
        assert_eq!(
            due,
            Some(DownloadProgress {
                downloaded: 30,
                total: Some(100)
            })
        );
    }

    #[test]
    fn progress_tracker_always_emits_the_final_chunk() {
        let start = Instant::now();
        let mut tracker = ProgressTracker::new();
        tracker.record(60, Some(100), start);

        let last = tracker.record(40, Some(100), start + Duration::from_millis(1));

        assert_eq!(
            last,
            Some(DownloadProgress {
                downloaded: 100,
                total: Some(100)
            })
        );
    }

    #[test]
    fn progress_tracker_handles_unknown_total() {
        let start = Instant::now();
        let mut tracker = ProgressTracker::new();

        assert_eq!(
            tracker.record(7, None, start),
            Some(DownloadProgress {
                downloaded: 7,
                total: None
            })
        );
        assert_eq!(
            tracker.record(7, None, start + Duration::from_millis(1)),
            None
        );
    }

    #[test]
    fn install_errors_map_to_safe_messages() {
        use tauri_plugin_updater::Error;

        let secret = "C:\\Users\\someone\\AppData\\secret.exe";
        assert_eq!(
            install_error_message(&Error::Network(secret.to_string())),
            MSG_DOWNLOAD_FAILED
        );
        assert_eq!(
            install_error_message(&Error::ReleaseNotFound),
            MSG_DOWNLOAD_FAILED
        );
        assert_eq!(
            install_error_message(&Error::MissingSignedVersion),
            MSG_VERIFY_FAILED
        );
        assert_eq!(
            install_error_message(&Error::SignatureUtf8(secret.to_string())),
            MSG_VERIFY_FAILED
        );
        assert_eq!(
            install_error_message(&Error::Io(std::io::Error::other(secret))),
            MSG_INSTALL_FAILED
        );
        for msg in [MSG_DOWNLOAD_FAILED, MSG_VERIFY_FAILED, MSG_INSTALL_FAILED] {
            assert!(!msg.contains('\\') && !msg.contains("secret"));
        }
    }

    #[test]
    fn pending_update_starts_empty_and_returns_independent_snapshots() {
        let pending: PendingUpdate<String> = PendingUpdate::new();
        assert_eq!(pending.snapshot(), None);

        pending.set(Some("0.2.0".to_string()));
        let mut copy = pending.snapshot().expect("stored");
        copy.push_str("-changed");

        assert_eq!(pending.snapshot().as_deref(), Some("0.2.0"));
        pending.set(None);
        assert_eq!(pending.snapshot(), None);
    }

    #[test]
    fn only_one_install_can_run_and_the_guard_releases_on_drop() {
        let pending: PendingUpdate<String> = PendingUpdate::new();

        let guard = pending.begin_install();
        assert!(guard.is_some());
        assert!(pending.begin_install().is_none());

        drop(guard);
        assert!(pending.begin_install().is_some());
    }

    #[test]
    fn tauri_conf_matches_the_release_scripts_and_preflight() {
        let conf: serde_json::Value = serde_json::from_str(include_str!("../tauri.conf.json"))
            .expect("tauri.conf.json parses");
        let updater = &conf["plugins"]["updater"];

        assert_eq!(
            conf["bundle"]["createUpdaterArtifacts"],
            serde_json::json!(true)
        );
        assert!(updater["pubkey"]
            .as_str()
            .is_some_and(|k| !k.trim().is_empty()));
        assert_eq!(updater["requireSignedVersion"], serde_json::json!(true));
        assert_eq!(
            updater["endpoints"],
            serde_json::json!(["https://github.com/GautamVhavle/Ground-Control/releases/latest/download/latest.json"])
        );
        assert!(updater.get("dangerousInsecureTransportProtocol").is_none());
        assert_eq!(
            updater["windows"]["installMode"],
            serde_json::json!("passive")
        );
    }
}
