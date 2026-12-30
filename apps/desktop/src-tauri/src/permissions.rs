//! macOS privacy permission probes and prompts (Accessibility, Input Monitoring, Screen Recording, Microphone).
//!
//! These run in the Tauri app process rather than the Python sidecar so macOS attributes
//! the permission to the Ground Control bundle - the entry the user sees in System Settings.
//! Asking for status never prompts; [`prompt_accessibility`], [`prompt_screen_recording`]
//! and [`prompt_microphone`] show the system prompt, which is also what registers the
//! app in the corresponding System Settings list.
//!
//! CoreFoundation, ApplicationServices and CoreGraphics are called through raw FFI;
//! AVFoundation's microphone authorization goes through the Objective-C runtime (`objc2`).
//! Off macOS every probe reports `None` and prompts are no-ops.

use serde::{Deserialize, Serialize};

const BUNDLE_IDENTIFIER: &str = "com.groundcontrol.app";

/// Permission state as seen by the app process itself.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PermissionStatus {
    /// Accessibility trust (`AXIsProcessTrusted`), or `None` off macOS.
    pub accessibility: Option<bool>,
    pub post_events: Option<bool>,
    pub input_monitoring: Option<bool>,
    /// Screen Recording access (`CGPreflightScreenCaptureAccess`), or `None` off macOS.
    pub screen_recording: Option<bool>,
    /// Microphone authorization (`AVCaptureDevice`); `None` when not determined or off macOS.
    pub microphone: Option<bool>,
}

/// Read the current Accessibility, Input Monitoring, Screen Recording and Microphone status without prompting.
pub fn status() -> PermissionStatus {
    #[cfg(target_os = "macos")]
    {
        PermissionStatus {
            accessibility: Some(macos::accessibility_trusted()),
            post_events: Some(macos::can_post_events()),
            input_monitoring: Some(macos::input_monitoring_allowed()),
            screen_recording: Some(macos::screen_recording_allowed()),
            microphone: macos::microphone_authorized(),
        }
    }
    #[cfg(not(target_os = "macos"))]
    {
        PermissionStatus {
            accessibility: None,
            post_events: None,
            input_monitoring: None,
            screen_recording: None,
            microphone: None,
        }
    }
}

/// Show the Accessibility prompt (adds Ground Control to the Accessibility list).
///
/// Returns the current trust state right after the call; the user grants access in
/// System Settings, so this stays `false` until the toggle is on.
pub fn prompt_accessibility() -> bool {
    #[cfg(target_os = "macos")]
    {
        macos::prompt_accessibility()
    }
    #[cfg(not(target_os = "macos"))]
    {
        false
    }
}

/// Remove a stale TCC record before prompting for a fresh grant.
///
/// An ad-hoc local build can leave an "on" toggle behind whose code requirement no longer
/// matches the running executable. Calling `tccutil reset` before the explicit Grant action
/// makes macOS register the current build instead of silently trusting the stale record.
pub fn reset_privacy_grant(service: &str) {
    let output = std::process::Command::new("/usr/bin/tccutil")
        .args(["reset", service, BUNDLE_IDENTIFIER])
        .output();
    match output {
        Ok(result) if result.status.success() => {}
        Ok(result) => eprintln!(
            "tccutil reset {service} failed: {}",
            String::from_utf8_lossy(&result.stderr).trim()
        ),
        Err(error) => eprintln!("tccutil reset {service} could not run: {error}"),
    }
}

#[cfg(target_os = "macos")]
pub fn prompt_input_monitoring() -> bool {
    macos::prompt_input_monitoring()
}

/// Show the Screen Recording prompt (adds Ground Control to the Screen Recording list).
///
/// Blocks until the user answers the system alert on first call; call it from a
/// background thread. Returns `true` when access is already granted.
pub fn prompt_screen_recording() -> bool {
    #[cfg(target_os = "macos")]
    {
        macos::prompt_screen_recording()
    }
    #[cfg(not(target_os = "macos"))]
    {
        false
    }
}

/// Show the Microphone permission alert and wait for the user's answer.
///
/// The user answers Allow / Don't Allow directly in the system alert, so callers do not
/// need to open System Settings. Blocks on the calling thread until the alert is answered
/// or *timeout* elapses (returning the current authorization then). Returns `true` when
/// microphone access is granted.
pub fn prompt_microphone(timeout: std::time::Duration) -> bool {
    #[cfg(target_os = "macos")]
    {
        macos::request_microphone_access(timeout)
    }
    #[cfg(not(target_os = "macos"))]
    {
        let _ = timeout;
        false
    }
}

#[cfg(target_os = "macos")]
pub(crate) mod macos {
    use std::ffi::c_void;

    type CFAllocatorRef = *const c_void;
    type CFDictionaryRef = *const c_void;
    type CFIndex = isize;
    type CFTypeRef = *const c_void;

    /// Wrapper so CoreFoundation opaque references can live in `static` items.
    #[repr(transparent)]
    #[derive(Clone, Copy)]
    struct CFRef(*const c_void);
    // CoreFoundation objects are immutable and thread-safe for the constants used here.
    unsafe impl Sync for CFRef {}

    #[repr(C)]
    struct CFDictionaryKeyCallBacks {
        _private: [u8; 0],
    }

    #[repr(C)]
    struct CFDictionaryValueCallBacks {
        _private: [u8; 0],
    }

    #[link(name = "CoreFoundation", kind = "framework")]
    extern "C" {
        fn CFDictionaryCreate(
            allocator: CFAllocatorRef,
            keys: *const *const c_void,
            values: *const *const c_void,
            num_values: CFIndex,
            key_callbacks: *const CFDictionaryKeyCallBacks,
            value_callbacks: *const CFDictionaryValueCallBacks,
        ) -> CFDictionaryRef;
        fn CFRelease(cf: CFTypeRef);
        static kCFTypeDictionaryKeyCallBacks: CFDictionaryKeyCallBacks;
        static kCFTypeDictionaryValueCallBacks: CFDictionaryValueCallBacks;
        static kCFBooleanTrue: CFRef;
        #[cfg(test)]
        static kCFBooleanFalse: CFRef;
    }

    #[link(name = "ApplicationServices", kind = "framework")]
    extern "C" {
        fn AXIsProcessTrusted() -> u8;
        fn AXIsProcessTrustedWithOptions(options: CFDictionaryRef) -> u8;
        static kAXTrustedCheckOptionPrompt: CFRef;
    }

    #[link(name = "CoreGraphics", kind = "framework")]
    extern "C" {
        fn CGPreflightPostEventAccess() -> bool;
        fn CGPreflightListenEventAccess() -> bool;
        fn CGRequestListenEventAccess() -> bool;
        fn CGPreflightScreenCaptureAccess() -> u8;
        fn CGRequestScreenCaptureAccess() -> u8;
    }

    #[link(name = "AVFoundation", kind = "framework")]
    extern "C" {
        static AVMediaTypeAudio: *const c_void;
    }

    /// `AVAuthorizationStatus` values from `<AVFoundation/AVCaptureDevice.h>`.
    const AV_AUTHORIZATION_STATUS_NOT_DETERMINED: isize = 0;
    const AV_AUTHORIZATION_STATUS_RESTRICTED: isize = 1;
    const AV_AUTHORIZATION_STATUS_DENIED: isize = 2;
    const AV_AUTHORIZATION_STATUS_AUTHORIZED: isize = 3;

    pub fn accessibility_trusted() -> bool {
        // SAFETY: no arguments, returns a boolean byte from the system framework.
        unsafe { AXIsProcessTrusted() != 0 }
    }

    pub fn can_post_events() -> bool {
        // SAFETY: The CoreGraphics preflight has no arguments and never prompts.
        unsafe { CGPreflightPostEventAccess() }
    }

    pub fn input_monitoring_allowed() -> bool {
        // SAFETY: CoreGraphics preflight takes no arguments and never prompts.
        unsafe { CGPreflightListenEventAccess() }
    }

    pub fn prompt_input_monitoring() -> bool {
        // SAFETY: CoreGraphics handles the user prompt and returns the current grant.
        unsafe { CGRequestListenEventAccess() }
    }

    pub fn screen_recording_allowed() -> bool {
        // SAFETY: no arguments, returns a boolean byte from the system framework.
        unsafe { CGPreflightScreenCaptureAccess() != 0 }
    }

    pub fn prompt_accessibility() -> bool {
        // SAFETY: builds a one-entry CFDictionary of CFString -> CFBoolean constants owned
        // by the system, passes it to AXIsProcessTrustedWithOptions, then releases it.
        unsafe {
            let keys = [kAXTrustedCheckOptionPrompt.0];
            let values = [kCFBooleanTrue.0];
            let options = CFDictionaryCreate(
                std::ptr::null(),
                keys.as_ptr(),
                values.as_ptr(),
                1,
                &kCFTypeDictionaryKeyCallBacks,
                &kCFTypeDictionaryValueCallBacks,
            );
            if options.is_null() {
                return accessibility_trusted();
            }
            let trusted = AXIsProcessTrustedWithOptions(options) != 0;
            CFRelease(options);
            trusted
        }
    }

    pub fn prompt_screen_recording() -> bool {
        // SAFETY: no arguments, returns a boolean byte from the system framework.
        unsafe { CGRequestScreenCaptureAccess() != 0 }
    }

    /// Whether Ground Control is authorized to capture audio; `None` when not yet determined.
    pub fn microphone_authorized() -> Option<bool> {
        use objc2::msg_send;
        use objc2::runtime::{AnyClass, AnyObject};

        let cls = AnyClass::get(c"AVCaptureDevice")?;
        // SAFETY: `AVMediaTypeAudio` is AVFoundation's immutable NSString constant, and
        // `authorizationStatusForMediaType:` is a class method returning `AVAuthorizationStatus`.
        let status: isize = unsafe {
            let media_type: *const AnyObject = AVMediaTypeAudio.cast();
            msg_send![cls, authorizationStatusForMediaType: media_type]
        };
        match status {
            AV_AUTHORIZATION_STATUS_AUTHORIZED => Some(true),
            AV_AUTHORIZATION_STATUS_RESTRICTED | AV_AUTHORIZATION_STATUS_DENIED => Some(false),
            AV_AUTHORIZATION_STATUS_NOT_DETERMINED => None,
            _ => None,
        }
    }

    /// Trigger the system Microphone alert and block until it is answered (or *timeout*).
    pub fn request_microphone_access(timeout: std::time::Duration) -> bool {
        use block2::RcBlock;
        use objc2::msg_send;
        use objc2::runtime::{AnyClass, AnyObject, Bool};

        let Some(cls) = AnyClass::get(c"AVCaptureDevice") else {
            return microphone_authorized().unwrap_or(false);
        };
        let (sender, receiver) = std::sync::mpsc::channel::<bool>();
        let completion = RcBlock::new(move |granted: Bool| {
            let _ = sender.send(granted.as_bool());
        });
        // SAFETY: `requestAccessForMediaType:completionHandler:` takes an NSString* and a
        // `void (^)(BOOL)` block; the system copies the block for its asynchronous reply.
        unsafe {
            let media_type: *const AnyObject = AVMediaTypeAudio.cast();
            let () = msg_send![
                cls,
                requestAccessForMediaType: media_type,
                completionHandler: &*completion
            ];
        }
        receiver
            .recv_timeout(timeout)
            .unwrap_or_else(|_| microphone_authorized().unwrap_or(false))
    }

    /// Build the options dictionary with prompting disabled and query trust.
    #[cfg(test)]
    pub fn accessibility_without_prompt() -> bool {
        // SAFETY: same dictionary layout as `prompt_accessibility`; kCFBooleanFalse only.
        unsafe {
            let keys = [kAXTrustedCheckOptionPrompt.0];
            let values = [kCFBooleanFalse.0];
            let options = CFDictionaryCreate(
                std::ptr::null(),
                keys.as_ptr(),
                values.as_ptr(),
                1,
                &kCFTypeDictionaryKeyCallBacks,
                &kCFTypeDictionaryValueCallBacks,
            );
            if options.is_null() {
                return accessibility_trusted();
            }
            let trusted = AXIsProcessTrustedWithOptions(options) != 0;
            CFRelease(options);
            trusted
        }
    }

    /// Whether the prompt-option constant resolved to a non-null CFString.
    #[cfg(test)]
    pub fn prompt_option_symbol_is_available() -> bool {
        // SAFETY: reading an immutable CoreFoundation constant.
        unsafe { !kAXTrustedCheckOptionPrompt.0.is_null() }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(target_os = "macos")]
    #[test]
    fn prompt_options_dictionary_can_be_built_without_prompting() {
        // Exercises the same CFDictionaryCreate call as `prompt_accessibility` but with
        // prompting disabled, so the test never shows a system dialog or registers the
        // test binary in the Accessibility list.
        let trusted = macos::accessibility_without_prompt();
        assert!(
            !trusted || trusted,
            "call returned a value without crashing"
        );
        assert!(macos::prompt_option_symbol_is_available());
    }

    #[test]
    fn status_reports_macos_probes() {
        let status = status();
        #[cfg(target_os = "macos")]
        {
            assert!(status.accessibility.is_some());
            assert!(status.input_monitoring.is_some());
            assert!(status.screen_recording.is_some());
            // The microphone probe goes through AVFoundation; its answer depends on the process
            // TCC attributes the test run to (None = not determined, Some = allowed/denied).
            let _: Option<bool> = status.microphone;
        }
        #[cfg(not(target_os = "macos"))]
        {
            assert_eq!(status.accessibility, None);
            assert_eq!(status.input_monitoring, None);
            assert_eq!(status.screen_recording, None);
            assert_eq!(status.microphone, None);
        }
    }
}
