//! Small, private pre-update snapshots of user state. Model weights are never copied.

use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

const APP_NAME: &str = "Ground Control";
const DB_NAME: &str = "groundcontrol.db";
const MANIFEST_NAME: &str = ".imported-models.json";
const MAX_BACKUPS: usize = 3;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DataRoots {
    pub roaming: PathBuf,
    pub local: PathBuf,
}

fn env_path(name: &str) -> Option<PathBuf> {
    let value = std::env::var_os(name)?;
    let path = PathBuf::from(value);
    path.is_absolute().then_some(path)
}

/// Resolve the same roots the Python backend uses for settings, history, and model metadata.
pub fn data_roots() -> DataRoots {
    let roaming_override = env_path("GROUNDCONTROL_ROAMING_APPDATA_DIR");
    let local_override = env_path("GROUNDCONTROL_LOCAL_APPDATA_DIR");

    #[cfg(target_os = "macos")]
    {
        let home = std::env::var_os("HOME")
            .map(PathBuf::from)
            .unwrap_or_default();
        DataRoots {
            roaming: roaming_override
                .unwrap_or_else(|| home.join("Library/Application Support").join(APP_NAME)),
            local: local_override.unwrap_or_else(|| home.join("Library/Caches").join(APP_NAME)),
        }
    }

    #[cfg(target_os = "windows")]
    {
        DataRoots {
            roaming: roaming_override.unwrap_or_else(|| {
                std::env::var_os("APPDATA")
                    .map(PathBuf::from)
                    .unwrap_or_default()
                    .join(APP_NAME)
            }),
            local: local_override.unwrap_or_else(|| {
                std::env::var_os("LOCALAPPDATA")
                    .map(PathBuf::from)
                    .unwrap_or_default()
                    .join(APP_NAME)
            }),
        }
    }

    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
    {
        let home = std::env::var_os("HOME")
            .map(PathBuf::from)
            .unwrap_or_default();
        DataRoots {
            roaming: roaming_override.unwrap_or_else(|| home.join(".config").join(APP_NAME)),
            local: local_override.unwrap_or_else(|| home.join(".cache").join(APP_NAME)),
        }
    }
}

fn safe_label(label: &str) -> String {
    let cleaned: String = label
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '-' | '_'))
        .take(80)
        .collect();
    if cleaned.is_empty() {
        "update".to_string()
    } else {
        cleaned
    }
}

fn copy_if_exists(source: &Path, destination: &Path) -> io::Result<()> {
    if source.is_file() {
        fs::copy(source, destination)?;
    }
    Ok(())
}

/// Snapshot the database, its WAL sidecars, and the imported-model manifest.
///
/// Call this after the sidecar stops so SQLite is not changing underneath the copy.
pub fn backup_before_update(roots: &DataRoots, label: &str) -> io::Result<PathBuf> {
    let root = roots.local.join("update-backups");
    fs::create_dir_all(&root)?;
    let stamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let directory = root.join(format!("{}-{stamp}", safe_label(label)));
    fs::create_dir(&directory)?;

    let db = roots.roaming.join(DB_NAME);
    copy_if_exists(&db, &directory.join(DB_NAME))?;
    copy_if_exists(
        &PathBuf::from(format!("{}-wal", db.display())),
        &directory.join(format!("{DB_NAME}-wal")),
    )?;
    copy_if_exists(
        &PathBuf::from(format!("{}-shm", db.display())),
        &directory.join(format!("{DB_NAME}-shm")),
    )?;
    copy_if_exists(
        &roots.local.join("models/speech").join(MANIFEST_NAME),
        &directory.join("imported-models.json"),
    )?;

    prune_backups(&root);
    Ok(directory)
}

fn prune_backups(root: &Path) {
    let Ok(entries) = fs::read_dir(root) else {
        return;
    };
    let mut directories: Vec<PathBuf> = entries
        .flatten()
        .filter_map(|entry| {
            let path = entry.path();
            entry.file_type().ok()?.is_dir().then_some(path)
        })
        .collect();
    directories.sort_by(|a, b| b.file_name().cmp(&a.file_name()));
    for old in directories.into_iter().skip(MAX_BACKUPS) {
        let _ = fs::remove_dir_all(old);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_roots(name: &str) -> DataRoots {
        let base = std::env::temp_dir().join(format!("gc-backup-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&base);
        DataRoots {
            roaming: base.join("roaming"),
            local: base.join("local"),
        }
    }

    #[test]
    fn copies_database_and_manifest_without_models() {
        let roots = temp_roots("copy");
        fs::create_dir_all(&roots.roaming).expect("roaming");
        fs::create_dir_all(roots.local.join("models/speech")).expect("models");
        fs::write(roots.roaming.join(DB_NAME), b"db").expect("db");
        fs::write(roots.roaming.join(format!("{DB_NAME}-wal")), b"wal").expect("wal");
        fs::write(roots.local.join("models/speech").join(MANIFEST_NAME), b"{}").expect("manifest");

        let backup = backup_before_update(&roots, "1.2.0-to-1.3.0").expect("backup");
        assert_eq!(fs::read(backup.join(DB_NAME)).expect("db"), b"db");
        assert_eq!(
            fs::read(backup.join(format!("{DB_NAME}-wal"))).expect("wal"),
            b"wal"
        );
        assert!(backup.join("imported-models.json").is_file());
        let _ = fs::remove_dir_all(roots.local.parent().unwrap());
    }

    #[test]
    fn retains_only_three_backups() {
        let roots = temp_roots("retain");
        fs::create_dir_all(&roots.roaming).expect("roaming");
        fs::write(roots.roaming.join(DB_NAME), b"db").expect("db");
        for index in 0..5 {
            let _ = backup_before_update(&roots, &format!("backup-{index}")).expect("backup");
        }
        let count = fs::read_dir(roots.local.join("update-backups"))
            .expect("backups")
            .flatten()
            .filter(|entry| entry.file_type().is_ok_and(|kind| kind.is_dir()))
            .count();
        assert_eq!(count, MAX_BACKUPS);
        let _ = fs::remove_dir_all(roots.local.parent().unwrap());
    }
}
