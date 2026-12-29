# Ground Control Distribution Testing Checklist

This checklist is intended for a **clean Windows machine** (no Ground Control development tools installed). A "clean machine" means: a fresh Windows install or a snapshot-restored VM that has never had Python, Rust, Node, or Ground Control developer dependencies installed. Sections explicitly marked optional are not release blockers. For the 1.1.0 release, the user waived the MSI install/upgrade and updater runtime checks on 2026-10-26; those results remain unverified.

Required items must be checked off with the tester's name and date before the GitHub release is published.

---

## 1. Environment Requirements

| Item          | Requirement                                                                    |
| ------------- | ------------------------------------------------------------------------------ |
| OS            | Windows 10 22H2 (x64) **and** Windows 11 23H2 (x64) - both must pass           |
| Machine state | Fresh install or restored clean snapshot - no dev tools present                |
| User account  | Standard user (non-administrator) **and** local administrator - both must pass |
| Antivirus     | Windows Defender enabled with real-time protection on                          |
| Network       | Connected for initial model download; then test offline mode                   |
| Display       | 1920×1080 minimum; also test 125% and 150% DPI scaling                         |

---

## 2. Installer Tests

### 2.1 MSI Installer (`.msi`) - Optional for 1.1.0 (user waiver)

The following machine-install checks were waived for the 1.1.0 release and have not been run. Do not interpret the unchecked items as passing evidence.

- [ ] MSI launches with a UAC/admin approval prompt for per-machine installation
- [ ] Installation completes without errors or warnings
- [ ] Correct version number shown in installer UI and Windows "Add or Remove Programs"
- [ ] Application is installed under the machine-wide install directory and is available to all users
- [ ] Start menu shortcut created and launches the application
- [ ] Desktop shortcut created (if selected) and launches the application
- [ ] Application data directories created on first launch:
  - [ ] `%APPDATA%\Ground Control\` exists
  - [ ] `%LOCALAPPDATA%\Ground Control\` exists
  - [ ] `%LOCALAPPDATA%\Ground Control\logs\` exists
- [ ] MSI uninstall removes installed files, shortcuts, and its Add/Remove Programs registration
- [ ] MSI uninstall does NOT delete `%APPDATA%\Ground Control\` or `%LOCALAPPDATA%\Ground Control\` (user data preserved)
- [ ] After uninstall, "Add or Remove Programs" entry is gone

### 2.2 MSI Upgrade and Downgrade (disposable VM) - Optional for 1.1.0 (user waiver)

The released baseline artifact is `GROUNDCONTROL_1.0.0_x64_en-US.msi`; its embedded MSI
`ProductVersion` is `0.1.0`. Use `-VersionA 0.1.0` when testing this file. The filename does not
match its embedded version.

- [ ] Fresh install of the candidate MSI registers the expected version
- [ ] Same-version MSI repair completes and preserves test data
- [ ] Released `GROUNDCONTROL_1.0.0_x64_en-US.msi` (embedded version `0.1.0`) upgrades to the candidate MSI with the same UpgradeCode
- [ ] Candidate MSI downgrades to the released `GROUNDCONTROL_1.0.0_x64_en-US.msi`; version `0.1.0` and test data are preserved
- [ ] MSI uninstall removes the install and registration while preserving AppData markers
- [ ] Existing per-user NSIS install is manually uninstalled from Windows Settings before MSI install; leave "Delete app data" unchecked and verify AppData survives

### 2.3 Updater Regression Artifacts

To build the isolated signed MSI pair without installing either MSI, launching Ground Control, or
starting the mock feed, run from the repository root:

```powershell
.\scripts\test-update-e2e.ps1 -BuildOnly
```

The script prints the exact `.msi` and `.msi.sig` paths under `temp\update-test\installers\`.
It uses a generated disposable test key and removes the key, overlays, staging files, and test data
after the build. This is artifact preparation only, not updater E2E evidence. The signed updater
regression run is optional for 1.1.0 per the user waiver; its outcome remains unverified.

### 2.4 Portable Zip

- [ ] Zip extracts without errors to a path with spaces (e.g., `C:\Users\Test User\Downloads\Ground Control Portable\`)
- [ ] `Ground Control.exe` launches directly from extracted folder without installation
- [ ] All functionality works from a non-`Program Files` path
- [ ] Deleting the extracted folder leaves no orphaned registry entries or scheduled tasks

---

## 3. First Launch

- [ ] Application launches within 10 seconds on first run (cold start, no model downloaded)
- [ ] First-run onboarding wizard appears automatically
- [ ] Onboarding wizard: microphone permission step detects available audio devices
- [ ] Onboarding wizard: model download step shows available models and initiates download
- [ ] Onboarding wizard: test transcription step records and transcribes audio correctly
- [ ] After wizard completion, main window shows with all controls functional
- [ ] System tray icon appears and right-click menu works
- [ ] Application does **not** phone home, make outbound network requests (verify with Wireshark or Windows Firewall log)

---

## 4. Core Feature Tests

### 4.1 Audio Capture

- [ ] Default audio input device detected and displayed in Settings > Audio
- [ ] Changing input device in settings takes effect immediately (no restart required)
- [ ] Record button activates recording; release stops and triggers transcription
- [ ] Global hotkey (default: `Ctrl+Shift+Space`) triggers recording from any foreground application
- [ ] Cancel hotkey stops recording without transcribing
- [ ] VAD indicator responds to voice input in real time

### 4.2 Transcription

- [ ] Speech-to-text produces output for a 5-second audio clip
- [ ] Transcription result appears in the main window history
- [ ] "Auto-paste" mode pastes transcription into the previously focused text field
- [ ] Language detection (auto mode) correctly identifies English input
- [ ] Transcription history persists across application restarts

### 4.3 Model Management

- [ ] Models page lists available models with size and description
- [ ] Download progress bar updates continuously during download
- [ ] Partially downloaded model can be cancelled and re-started
- [ ] Downloaded model is selectable in Settings > Speech
- [ ] Selected model is used for transcription (verify by switching models and comparing output)

### 4.4 LLM Post-Processing (optional - requires model)

- [ ] LLM toggle in Settings is OFF by default
- [ ] Enabling LLM and configuring a model applies corrections to transcription output
- [ ] Disabling LLM reverts to raw transcription output
- [ ] Application functions fully with LLM disabled

### 4.5 Settings Persistence

- [ ] All settings survive application restart
- [ ] Settings survive a Windows restart
- [ ] Factory reset via Settings > Reset clears all user settings

---

## 5. Error & Edge Cases

- [ ] Launching a second instance of the application shows a "already running" message and exits (single-instance guard)
- [ ] Disconnecting the active audio device mid-recording triggers a graceful error (not a crash)
- [ ] Reconnecting the audio device restores normal operation without restart
- [ ] Starting the app with no audio devices installed shows a clear error message
- [ ] No crash when the `%APPDATA%\Ground Control\` directory is manually deleted while the app is not running - directory is recreated on next launch
- [ ] Starting the app when disk space is critically low (< 1 GB free) logs a warning (visible in Settings > Logs) and continues
- [ ] Starting the app when disk space is under 500 MB shows an actionable warning in the UI

---

## 6. System Integration

- [ ] Windows Defender does not quarantine any file after installation (check Defender history)
- [ ] Defender SmartScreen warning, if shown, passes after user clicks "More info → Run anyway"
- [ ] Application appears in Windows Task Manager as "Ground Control" (not as a suspicious process)
- [ ] Startup Apps shows an entry "Ground Control" (Task Manager → Startup; Settings → Apps → Startup)
- [ ] Toggling startup from Task Manager reflects in-app on next launch (registry → DB sync works)
- [ ] Application closes cleanly from Task Manager "End task" without leaving zombie processes
- [ ] Application properly releases the audio device on exit (verify by opening another app that uses the mic)
- [ ] Hotkeys do not conflict with Windows system shortcuts (Win+Space, PrintScreen, etc.)
- [ ] Application respects Windows "Focus Assist" / "Do Not Disturb" by not stealing focus

---

## 7. Accessibility & Display

- [ ] All controls are reachable by keyboard alone (Tab, Enter, Space, Arrow keys)
- [ ] Interactive elements show visible focus rings
- [ ] Application layout does not break at 125% DPI scaling
- [ ] Application layout does not break at 150% DPI scaling
- [ ] Text remains legible on a 1920×1080 display at 100% DPI

---

## 8. Upgrade Path - Optional for 1.1.0 (user waiver)

The following MSI upgrade and transition checks are waived for 1.1.0 and remain unverified.

- [ ] On a disposable VM, install the released 1.0.0 MSI and upgrade to the candidate MSI
- [ ] Verify both MSIs share the same UpgradeCode and the candidate upgrades in place
- [ ] Verify previous transcription history and settings are preserved
- [ ] Downgrade to the released MSI; verify the older version registers and data is preserved
- [ ] For an existing per-user NSIS install, manually uninstall from Windows Settings, keep "Delete app data" unchecked, then install the per-machine MSI and verify AppData

---

## 9. Logging & Diagnostics

- [ ] Log files created in `%LOCALAPPDATA%\Ground Control\logs\`
- [ ] Log file names follow the pattern `groundcontrol_YYYY-MM-DD.log`
- [ ] In-app log viewer (Settings > Logs) shows recent entries
- [ ] Crash reports written to `%LOCALAPPDATA%\Ground Control\logs\crashes\` when the app crashes
- [ ] Crash report JSON contains: timestamp, version, exception type, traceback, system info

---

## 10. Sign-off

| Test area        | Tester | OS     | Date | Result |
| ---------------- | ------ | ------ | ---- | ------ |
| Installer (MSI)  |        | Win 10 |      |        |
| Installer (MSI)  |        | Win 11 |      |        |
| Portable zip     |        | Win 10 |      |        |
| Portable zip     |        | Win 11 |      |        |
| Core features    |        | Win 10 |      |        |
| Core features    |        | Win 11 |      |        |
| Edge cases       |        | Win 11 |      |        |
| Accessibility    |        | Win 11 |      |        |
| Upgrade path     |        | Win 11 |      |        |

**Release approved by:** _________________________ **Date:** _____________
