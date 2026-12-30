//! Native macOS paste delivery from the app bundle that owns the Accessibility grant.

/// Whether the shell is allowed to synthesize keyboard events.
pub fn can_post_events(post_events: Option<bool>) -> bool {
    post_events == Some(true)
}

/// Send Command+V to the currently focused application.
///
/// The sidecar copies the transcript to NSPasteboard and emits the completed result. The
/// Tauri app process then runs this command, so macOS evaluates event posting against the
/// main Ground Control bundle rather than its nested Python helper.
#[cfg(target_os = "macos")]
fn post_command_v() -> Result<(), String> {
    use std::time::Duration;

    use core_graphics::event::{CGEvent, CGEventFlags, CGEventTapLocation};
    use core_graphics::event_source::{CGEventSource, CGEventSourceStateID};

    if !can_post_events(crate::permissions::status().post_events) {
        return Err("Allow Ground Control in System Settings, Privacy and Security, Accessibility, then try again.".to_string());
    }

    let source = CGEventSource::new(CGEventSourceStateID::HIDSystemState)
        .map_err(|_| "Could not prepare the paste keyboard event.".to_string())?;
    let key_down = CGEvent::new_keyboard_event(source.clone(), 0x09, true)
        .map_err(|_| "Could not create the paste keyboard event.".to_string())?;
    let key_up = CGEvent::new_keyboard_event(source, 0x09, false)
        .map_err(|_| "Could not create the paste keyboard event.".to_string())?;
    key_down.set_flags(CGEventFlags::CGEventFlagCommand);
    key_up.set_flags(CGEventFlags::CGEventFlagCommand);
    key_down.post(CGEventTapLocation::HID);
    std::thread::sleep(Duration::from_millis(6));
    key_up.post(CGEventTapLocation::HID);
    Ok(())
}

#[tauri::command]
pub async fn paste_clipboard() -> Result<(), String> {
    #[cfg(target_os = "macos")]
    {
        use std::time::Duration;

        post_command_v()?;

        // Give the focused app a moment to consume Command+V, then acknowledge so the
        // sidecar can restore the previous clipboard immediately instead of racing a timer.
        tokio::time::sleep(Duration::from_millis(450)).await;
        let restore_url = format!(
            "http://127.0.0.1:{}/api/clipboard/restore",
            crate::BACKEND_PORT
        );
        let _ = crate::http_client()
            .post(restore_url)
            .timeout(Duration::from_millis(900))
            .send()
            .await;
        Ok(())
    }

    #[cfg(not(target_os = "macos"))]
    {
        Err("Native paste is only used on macOS.".to_string())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn requires_explicit_event_posting_permission() {
        assert!(can_post_events(Some(true)));
        assert!(!can_post_events(Some(false)));
        assert!(!can_post_events(None));
    }
}
