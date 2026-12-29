//! Bounded, verified staging of downloaded updater archives.

use std::fs::{self, OpenOptions};
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use sha2::{Digest, Sha256};

/// Largest archive Ground Control will accept for a desktop update.
pub const MAX_STAGED_ARCHIVE_BYTES: u64 = 2 * 1024 * 1024 * 1024;

/// A complete archive that passed digest verification when it was staged.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StagedArchive {
    pub path: PathBuf,
    pub sha256: String,
    pub size: u64,
}

/// Lowercase hexadecimal SHA-256 for `bytes`.
pub fn sha256_hex(bytes: &[u8]) -> String {
    let digest = Sha256::digest(bytes);
    let mut output = String::with_capacity(digest.len() * 2);
    for byte in digest {
        use std::fmt::Write as _;
        let _ = write!(output, "{byte:02x}");
    }
    output
}

fn safe_version(version: &str) -> bool {
    !version.is_empty()
        && version.len() <= 64
        && version.starts_with(|c: char| c.is_ascii_digit())
        && version
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '+' | '-'))
}

#[cfg(unix)]
fn restrict_file(path: &Path) -> io::Result<()> {
    use std::os::unix::fs::PermissionsExt;
    fs::set_permissions(path, fs::Permissions::from_mode(0o600))
}

#[cfg(not(unix))]
fn restrict_file(_path: &Path) -> io::Result<()> {
    Ok(())
}

fn timestamp_millis() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis()
}

/// Write a fully downloaded archive atomically below `root`.
///
/// A partial file is never returned. The final path is derived only from a validated
/// version, the process id, and a timestamp so manifest data cannot escape `root`.
pub fn stage_archive(root: &Path, version: &str, bytes: &[u8]) -> io::Result<StagedArchive> {
    if !safe_version(version) {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "invalid update version",
        ));
    }
    if bytes.is_empty() || bytes.len() as u64 > MAX_STAGED_ARCHIVE_BYTES {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "invalid update archive size",
        ));
    }

    fs::create_dir_all(root)?;
    let name = format!(
        "{version}-{}-{}.tar.gz",
        std::process::id(),
        timestamp_millis()
    );
    let final_path = root.join(&name);
    let partial_path = root.join(format!("{name}.part"));

    let result = (|| {
        let mut file = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&partial_path)?;
        restrict_file(&partial_path)?;
        file.write_all(bytes)?;
        file.sync_all()?;
        fs::rename(&partial_path, &final_path)?;
        Ok(())
    })();
    if let Err(error) = result {
        let _ = fs::remove_file(&partial_path);
        return Err(error);
    }

    Ok(StagedArchive {
        path: final_path,
        sha256: sha256_hex(bytes),
        size: bytes.len() as u64,
    })
}

/// Read a staged archive after proving its contents still match the verified digest.
pub fn verify_staged(path: &Path, expected_sha256: &str) -> Result<Vec<u8>, String> {
    let metadata =
        fs::metadata(path).map_err(|_| "The downloaded update is missing.".to_string())?;
    if !metadata.is_file() || metadata.len() == 0 || metadata.len() > MAX_STAGED_ARCHIVE_BYTES {
        return Err("The downloaded update is invalid.".to_string());
    }
    let bytes =
        fs::read(path).map_err(|_| "The downloaded update could not be read.".to_string())?;
    if sha256_hex(&bytes) != expected_sha256 {
        return Err("The downloaded update changed after verification.".to_string());
    }
    Ok(bytes)
}

/// Remove a staged archive after an install failure, cancellation, or startup cleanup.
pub fn remove_staged(path: &Path) {
    let _ = fs::remove_file(path);
}

/// Remove abandoned archives older than `max_age` below `root`.
pub fn cleanup_stale(root: &Path, max_age: Duration) {
    let Ok(entries) = fs::read_dir(root) else {
        return;
    };
    let now = SystemTime::now();
    for entry in entries.flatten() {
        let path = entry.path();
        let is_archive = path
            .file_name()
            .and_then(|name| name.to_str())
            .is_some_and(|name| name.ends_with(".tar.gz") || name.ends_with(".tar.gz.part"));
        if !is_archive {
            continue;
        }
        let stale = entry
            .metadata()
            .and_then(|metadata| metadata.modified())
            .ok()
            .and_then(|modified| now.duration_since(modified).ok())
            .is_some_and(|age| age > max_age);
        if stale {
            let _ = fs::remove_file(path);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn root(name: &str) -> PathBuf {
        std::env::temp_dir().join(format!("gc-stage-{name}-{}", std::process::id()))
    }

    #[test]
    fn stages_and_rehashes_archive() {
        let root = root("ok");
        let _ = fs::remove_dir_all(&root);
        let staged = stage_archive(&root, "1.3.0", b"archive").expect("stage");
        assert_eq!(staged.size, 7);
        assert_eq!(
            verify_staged(&staged.path, &staged.sha256).expect("verify"),
            b"archive"
        );
        remove_staged(&staged.path);
        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn rejects_changed_archive_and_unsafe_names() {
        let root = root("bad");
        let _ = fs::remove_dir_all(&root);
        let staged = stage_archive(&root, "1.3.0", b"archive").expect("stage");
        assert!(verify_staged(&staged.path, &sha256_hex(b"different")).is_err());
        assert!(stage_archive(&root, "../../evil", b"x").is_err());
        assert!(stage_archive(&root, "1.3.0", b"").is_err());
        let _ = fs::remove_dir_all(&root);
    }
}
