//! Pure update policy: semantic version checks and safe version segments.

use std::cmp::Ordering;

/// Compare the running and announced versions.
///
/// Only a strictly newer semantic version is eligible. Pre-release identifiers are
/// compared by the `semver` crate so `1.3.0` is newer than `1.3.0-rc.1`.
pub fn compare_versions(current: &str, candidate: &str) -> Result<Ordering, String> {
    let current = semver::Version::parse(current.trim_start_matches('v'))
        .map_err(|_| "The installed version is invalid.".to_string())?;
    let candidate = semver::Version::parse(candidate.trim_start_matches('v'))
        .map_err(|_| "The available update has an invalid version.".to_string())?;
    Ok(candidate.cmp(&current))
}

/// Whether `candidate` is eligible to replace `current`.
pub fn is_newer_version(current: &str, candidate: &str) -> bool {
    matches!(compare_versions(current, candidate), Ok(Ordering::Greater))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_only_strictly_newer_versions() {
        assert!(is_newer_version("1.2.0", "1.3.0"));
        assert!(is_newer_version("1.3.0-rc.1", "1.3.0"));
        assert!(!is_newer_version("1.3.0", "1.3.0"));
        assert!(!is_newer_version("1.3.0", "1.2.9"));
        assert!(!is_newer_version("1.3.0", "1.3.0-rc.1"));
    }

    #[test]
    fn rejects_malformed_versions() {
        assert!(compare_versions("1.2.0", "../../1.3.0").is_err());
        assert!(compare_versions("not-a-version", "1.3.0").is_err());
    }
}
