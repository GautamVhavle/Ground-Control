//! Ownership of the spawned Python sidecar so every exit path can stop it.
//!
//! The backend exposes no graceful-shutdown endpoint. The shell therefore force-stops the
//! sidecar; the Phonon worker it spawned exits on its own when its stdin closes.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, MutexGuard, PoisonError};

use std::process::Child;

/// A spawned process that can be force-stopped.
pub trait SidecarProcess: Send + Sized {
    /// Force-stop the process.
    fn terminate(self) -> Result<(), String>;

    /// Force-stop the process and its descendants; defaults to [`terminate`](Self::terminate).
    fn terminate_tree(self) -> Result<(), String> {
        self.terminate()
    }
}

impl SidecarProcess for Child {
    fn terminate(mut self) -> Result<(), String> {
        match self.kill() {
            Ok(()) => {}
            // The backend may already have exited after a crash or health failure.
            Err(error) if error.kind() == std::io::ErrorKind::InvalidInput => return Ok(()),
            Err(error) => return Err(error.to_string()),
        }
        let _ = self.wait();
        Ok(())
    }

    fn terminate_tree(self) -> Result<(), String> {
        let pid = self.id();
        #[cfg(windows)]
        kill_windows_process_tree(pid);
        #[cfg(unix)]
        kill_unix_process_tree(pid);
        self.terminate()
    }
}

/// Run `taskkill /T /F` so the Phonon worker dies with the sidecar instead of ~750 ms later.
#[cfg(windows)]
fn kill_windows_process_tree(pid: u32) {
    use std::os::windows::process::CommandExt;
    use std::path::PathBuf;
    use std::process::{Command, Stdio};

    const CREATE_NO_WINDOW: u32 = 0x0800_0000;

    let exe = std::env::var_os("SystemRoot")
        .map(|root| PathBuf::from(root).join("System32").join("taskkill.exe"))
        .unwrap_or_else(|| PathBuf::from("taskkill.exe"));
    let result = Command::new(exe)
        .args(["/PID", &pid.to_string(), "/T", "/F"])
        .creation_flags(CREATE_NO_WINDOW)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
    if let Err(e) = result {
        eprintln!("[sidecar] could not run taskkill: {e}");
    }
}

/// Terminate *pid* and every descendant on Unix so workers do not outlive the app.
///
/// `pgrep -P` discovers children (macOS and Linux both ship it), descendants are signalled
/// before their parents, and failures are ignored because processes may already be gone.
/// The whole tree first receives `SIGTERM` so the backend can stop its workers and release
/// the instance lock; anything still alive after the grace period is killed with `SIGKILL`.
#[cfg(unix)]
fn kill_unix_process_tree(pid: u32) {
    use std::time::{Duration, Instant};

    const GRACE: Duration = Duration::from_millis(2_500);

    let descendants = collect_descendants(pid, list_child_pids);
    for &child in descendants.iter().rev() {
        signal_pid(child, libc::SIGTERM);
    }
    signal_pid(pid, libc::SIGTERM);

    let deadline = Instant::now() + GRACE;
    while Instant::now() < deadline && (process_exists(pid) || any_alive(&descendants)) {
        std::thread::sleep(Duration::from_millis(50));
    }

    for &child in descendants.iter().rev() {
        signal_pid(child, libc::SIGKILL);
    }
    signal_pid(pid, libc::SIGKILL);
}

/// Whether *pid* still exists (zombie processes count as gone only after being reaped).
#[cfg(unix)]
fn process_exists(pid: u32) -> bool {
    // kill(0, 0) and kill(-1, 0) address process groups / every process, so reject them.
    if pid == 0 || pid > i32::MAX as u32 {
        return false;
    }
    // SAFETY: kill(pid, 0) performs only an existence/permission check.
    unsafe { libc::kill(pid as i32, 0) == 0 }
}

/// Whether any process in *pids* is still alive.
#[cfg(unix)]
fn any_alive(pids: &[u32]) -> bool {
    pids.iter().any(|&pid| process_exists(pid))
}

/// Direct child PIDs of *parent* according to `pgrep -P`; empty when pgrep fails.
#[cfg(unix)]
fn list_child_pids(parent: u32) -> Vec<u32> {
    use std::process::{Command, Stdio};

    let output = Command::new("pgrep")
        .args(["-P", &parent.to_string()])
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .output();
    match output {
        Ok(out) if out.status.success() => String::from_utf8_lossy(&out.stdout)
            .lines()
            .filter_map(|line| line.trim().parse::<u32>().ok())
            .collect(),
        _ => Vec::new(),
    }
}

/// Send *signal* to *pid*, ignoring errors for processes that already exited.
#[cfg(unix)]
fn signal_pid(pid: u32, signal: i32) {
    // SAFETY: kill(2) has no memory-safety preconditions; an invalid pid simply returns ESRCH.
    unsafe {
        libc::kill(pid as i32, signal);
    }
}

/// Return every descendant of *pid* (parents before children), protecting against cycles.
#[cfg(any(unix, test))]
fn collect_descendants(pid: u32, list_children: impl Fn(u32) -> Vec<u32>) -> Vec<u32> {
    let mut descendants: Vec<u32> = Vec::new();
    let mut stack = vec![pid];
    while let Some(current) = stack.pop() {
        for child in list_children(current) {
            if child != pid && !descendants.contains(&child) {
                descendants.push(child);
                stack.push(child);
            }
        }
    }
    descendants
}

/// Holds the live sidecar process and refuses new ones once shutdown has begun.
pub struct SidecarSlot<P: SidecarProcess = Child> {
    process: Mutex<Option<P>>,
    shutting_down: AtomicBool,
}

impl<P: SidecarProcess> Default for SidecarSlot<P> {
    fn default() -> Self {
        Self::new()
    }
}

impl<P: SidecarProcess> SidecarSlot<P> {
    /// Create an empty slot.
    pub fn new() -> Self {
        Self {
            process: Mutex::new(None),
            shutting_down: AtomicBool::new(false),
        }
    }

    fn lock(&self) -> MutexGuard<'_, Option<P>> {
        self.process.lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// Whether [`shutdown`](Self::shutdown) has been called.
    pub fn is_shutting_down(&self) -> bool {
        self.shutting_down.load(Ordering::SeqCst)
    }

    /// Keep `process` so it can be stopped later.
    ///
    /// Returns `false` and terminates it immediately when shutdown has already begun, so a
    /// restart racing with exit cannot leave a sidecar behind.
    pub fn store(&self, process: P) -> bool {
        let mut slot = self.lock();
        if self.is_shutting_down() {
            drop(slot);
            Self::finish(process.terminate_tree());
            return false;
        }
        let previous = slot.replace(process);
        drop(slot);
        if let Some(previous) = previous {
            Self::finish(previous.terminate());
        }
        true
    }

    /// Stop the stored process, if any, without ending the shutdown state (used for restarts).
    pub fn terminate_current(&self) -> bool {
        let process = self.lock().take();
        match process {
            Some(process) => {
                Self::finish(process.terminate());
                true
            }
            None => false,
        }
    }

    /// Mark the app as exiting and stop the stored process together with its children.
    pub fn shutdown(&self) -> bool {
        self.shutting_down.store(true, Ordering::SeqCst);
        let process = self.lock().take();
        match process {
            Some(process) => {
                Self::finish(process.terminate_tree());
                true
            }
            None => false,
        }
    }

    // The process is often already gone (crash, restart), so a failed kill is not an error.
    fn finish(result: Result<(), String>) {
        if let Err(e) = result {
            eprintln!("[sidecar] terminate: {e}");
        }
    }
}

#[cfg(test)]
mod tests {
    use std::sync::atomic::AtomicUsize;
    use std::sync::Arc;

    use super::*;

    #[derive(Default)]
    struct Counters {
        plain: AtomicUsize,
        tree: AtomicUsize,
    }

    struct FakeProcess {
        counters: Arc<Counters>,
        fail: bool,
    }

    impl FakeProcess {
        fn new(counters: &Arc<Counters>) -> Self {
            Self {
                counters: Arc::clone(counters),
                fail: false,
            }
        }
    }

    impl SidecarProcess for FakeProcess {
        fn terminate(self) -> Result<(), String> {
            self.counters.plain.fetch_add(1, Ordering::SeqCst);
            if self.fail {
                Err("already exited".to_string())
            } else {
                Ok(())
            }
        }

        fn terminate_tree(self) -> Result<(), String> {
            self.counters.tree.fetch_add(1, Ordering::SeqCst);
            Ok(())
        }
    }

    #[test]
    fn shutdown_kills_stored_process_tree_once() {
        let counters = Arc::new(Counters::default());
        let slot = SidecarSlot::new();
        assert!(slot.store(FakeProcess::new(&counters)));

        assert!(slot.shutdown());
        assert!(!slot.shutdown());

        assert_eq!(counters.tree.load(Ordering::SeqCst), 1);
        assert_eq!(counters.plain.load(Ordering::SeqCst), 0);
        assert!(slot.is_shutting_down());
    }

    #[test]
    fn shutdown_with_no_process_only_sets_flag() {
        let slot: SidecarSlot<FakeProcess> = SidecarSlot::new();
        assert!(!slot.is_shutting_down());
        assert!(!slot.shutdown());
        assert!(slot.is_shutting_down());
    }

    #[test]
    fn store_after_shutdown_terminates_immediately() {
        let counters = Arc::new(Counters::default());
        let slot = SidecarSlot::new();
        slot.shutdown();

        assert!(!slot.store(FakeProcess::new(&counters)));

        assert_eq!(counters.tree.load(Ordering::SeqCst), 1);
        assert!(!slot.terminate_current());
    }

    #[test]
    fn terminate_current_empties_slot_without_shutting_down() {
        let counters = Arc::new(Counters::default());
        let slot = SidecarSlot::new();
        slot.store(FakeProcess::new(&counters));

        assert!(slot.terminate_current());
        assert!(!slot.terminate_current());

        assert_eq!(counters.plain.load(Ordering::SeqCst), 1);
        assert!(!slot.is_shutting_down());
        assert!(slot.store(FakeProcess::new(&counters)));
    }

    #[test]
    fn storing_a_second_process_terminates_the_previous_one() {
        let counters = Arc::new(Counters::default());
        let slot = SidecarSlot::new();
        slot.store(FakeProcess::new(&counters));
        slot.store(FakeProcess::new(&counters));

        assert_eq!(counters.plain.load(Ordering::SeqCst), 1);
    }

    #[test]
    fn failed_terminate_of_a_dead_process_is_tolerated() {
        let counters = Arc::new(Counters::default());
        let slot = SidecarSlot::new();
        slot.store(FakeProcess {
            counters: Arc::clone(&counters),
            fail: true,
        });

        assert!(slot.terminate_current());
        assert_eq!(counters.plain.load(Ordering::SeqCst), 1);
    }

    #[test]
    fn collect_descendants_walks_children_before_reverse_signal_order() {
        let tree = |pid: u32| -> Vec<u32> {
            match pid {
                10 => vec![11, 12],
                11 => vec![13],
                13 => vec![10, 13],
                _ => vec![],
            }
        };

        let descendants = collect_descendants(10, tree);

        assert_eq!(descendants.len(), 3);
        assert!(descendants.contains(&11));
        assert!(descendants.contains(&12));
        assert!(descendants.contains(&13));
        assert!(!descendants.contains(&10));
    }

    #[test]
    fn collect_descendants_handles_process_without_children() {
        assert!(collect_descendants(42, |_| vec![]).is_empty());
    }

    #[cfg(unix)]
    #[test]
    fn process_exists_detects_the_current_process() {
        assert!(process_exists(std::process::id()));
    }

    #[cfg(unix)]
    #[test]
    fn process_exists_is_false_for_an_invalid_pid() {
        assert!(!process_exists(u32::MAX));
    }

    #[cfg(unix)]
    #[test]
    fn any_alive_ignores_empty_and_dead_pids() {
        assert!(!any_alive(&[]));
        assert!(!any_alive(&[u32::MAX]));
        assert!(any_alive(&[u32::MAX, std::process::id()]));
    }
}
