# Distribution & Packaging

This document covers how Ground Control is built, packaged, and distributed as a Windows desktop application; the macOS equivalents are described in [MACOS.md](MACOS.md).

## Build Modes

| Mode        | Command                      | Output          | Purpose                     |
| ----------- | ---------------------------- | --------------- | --------------------------- |
| Dev         | `pnpm tauri dev`             | Live reload     | Development with hot reload |
| Dev backend | `python -m groundcontrol`       | Running process | Backend development in venv |
| Prod build  | `pnpm tauri build --bundles msi` | MSI installer | Full production build     |
| Portable    | `scripts/build-portable.ps1` | Zip archive     | No-install distribution     |

## Embedded Python Runtime

In production, the Python backend is **not** run from a venv. It is compiled into a standalone executable using PyInstaller.

### PyInstaller Build

```powershell
cd backend
pyinstaller groundcontrol.spec
```

The `.spec` file controls:

- Entry point: `groundcontrol/__main__.py`
- Hidden imports: all groundcontrol submodules, faster-whisper, llama-cpp-python
- Binary includes: CUDA runtime DLLs, ctranslate2 libraries
- Data includes: Silero VAD model, default config
- Excludes: test dependencies, dev tools
- One-file mode: produces a single `ground-control-backend.exe`

### Sidecar Naming

Tauri expects the sidecar binary at a specific path relative to the app executable. The PyInstaller output must be named:

- `ground-control-backend-x86_64-pc-windows-msvc.exe` (Tauri sidecar naming convention)

This is handled automatically by the build script.

### Phonon Worker (frozen, separate from the sidecar)

The Phonon-2 engine runs in its own process (`groundcontrol_phonon_worker`: torch + fermion), so the main sidecar never imports torch. It is frozen as a one-folder PyInstaller build from the dedicated `.venv-phonon` interpreter:

```powershell
scripts\build-phonon-worker.ps1 [-PythonExe .venv-phonon\Scripts\python.exe] [-Clean]
```

- Spec: `backend/ground-control-phonon-worker.spec` (entry `groundcontrol_phonon_worker/__main__.py`, `console=True`, UPX off).
- The script verifies the pinned versions (defined once at its top), runs PyInstaller, copies `backend/dist/ground-control-phonon-worker/` to `apps/desktop/src-tauri/phonon-worker/` (git-ignored) and runs a frozen smoke: hello, load of `backend/_bundled_models/phonon-2`, and a transcription of `backend/tests/fixtures/audio/en_dictation_5s.wav` that must score WER <= 10%.
- Resolver layout: the frozen sidecar looks for `phonon-worker/ground-control-phonon-worker.exe` next to its own executable (`PHONON_WORKER_DIR_NAME`, `PHONON_WORKER_EXE_NAME` in `groundcontrol/system/paths.py`).
- Size: about 504 MB on disk (torch ~363 MB, transformers ~40 MB, numpy ~6 MB plus numpy.libs, the rest Python runtime and fermion). The build prints the payload size before and after trimming `torch/include`, `torch/share`, `torch/bin` (`protoc.exe`), `functorch`, `scipy.libs` and every `*.lib` (482 MB to 460 MB).
- Still required at runtime, so not excluded: `transformers`, `scipy` (only locatable; its submodules are excluded because fermion uses `scipy.signal` solely to resample file input), `soundfile`, `safetensors`, `colorama`, `torch.testing` and `torchgen`. fermion's gate probes the first four, and `torch.autograd` and the torch import chain need the last two.
- Excluded after a per-package uninstall spike: `sympy`, `mpmath`, `networkx`, `jinja2`, `markupsafe`, `huggingface_hub`, `hf_xet`, `tokenizers`, `fsspec`, `regex`, `yaml`, `tqdm`, `typer`, `rich`, `click`, `zstandard`, `cffi`, `httpx`, `anyio`, `setuptools`.
- Onedir means one process per worker (no bootloader parent), so killing the worker on timeout leaves no orphan.
- torch prints a "Visual C++ Redistributable is not installed" line to stderr in the frozen build because `ctypes.CDLL` does not search `_internal`; the runtime DLLs are bundled and loading works.

### Voice Worker (frozen, separate from the sidecar)

The Voice Agent's text-to-speech runs in its own process (`groundcontrol_voice_worker`: kokoro-onnx, onnxruntime, sounddevice, phonemizer and espeak-ng). It is the only component allowed to contain the GPL-3.0 phonemizer/espeak-ng stack; the main sidecar spec excludes `kokoro_onnx`, `phonemizer`, `espeakng_loader` and `groundcontrol_voice_worker`, and `build-sidecar.ps1` fails if any of them lands in the sidecar `_internal`. It is frozen from the main `.venv` (needs the `voice` extra):

```powershell
scripts\build-voice-worker.ps1 [-PythonExe .venv\Scripts\python.exe] [-Clean]
```

- Spec: `backend/ground-control-voice-worker.spec` (entry `groundcontrol_voice_worker/__main__.py`, `console=True`, UPX off).
- The script runs PyInstaller, adds `licenses/voice-worker/*` (GPL-3.0, Apache-2.0, NOTICE, SOURCE-OFFER) and the licence file of each bundled package, runs a frozen smoke (hello, load of `backend/_bundled_models/kokoro-82m`, speak one sentence into the silent `--null-audio` sink, shutdown) and copies the result to `apps/desktop/src-tauri/voice-worker/` (git-ignored).
- Resolver layout: the frozen sidecar looks for `voice-worker/ground-control-voice-worker.exe` next to its own executable (`resolve_voice_worker_command()` in `groundcontrol/system/paths.py`).
- The Kokoro-82M q8f16 model (82 MB) and voices pack (27 MB) are not shipped. The app downloads them on demand from **Speech Models → Voice** and verifies the pinned SHA-256 digests; `scripts/fetch-kokoro-model.ps1` only stages a copy under `backend/_bundled_models/kokoro-82m/` for the frozen worker smoke test.
- Size: about 113 MB on disk (onnxruntime, numpy, espeak-ng data).
- The sidecar's `taskkill /T /F` shutdown path ends the voice worker as part of the process tree, like the Phonon worker.

## Installer Configuration

### MSI Installer (`.msi`)

Tauri is configured to emit MSI only. The WiX MSI installs per-machine, prompts for UAC/admin approval, and is available to all Windows users. Runtime user data remains in `%APPDATA%\Ground Control\` and `%LOCALAPPDATA%\Ground Control\`; the application does not write to its read-only install directory.

Version 1.1.0 is the NSIS-to-MSI transition. Users with the existing per-user NSIS installation must uninstall Ground Control from Windows Settings before running the MSI. Leave the NSIS uninstaller's "Delete app data" option unchecked, then approve the MSI's UAC prompt. This is a manual transition, not an in-place NSIS upgrade; the MSI does not remove or migrate AppData.

The MSI keeps Tauri's default-derived WiX UpgradeCode: do not set an explicit `upgradeCode`, and do not change `productName`. A read-only comparison on 2026-10-25 confirmed the released `GROUNDCONTROL_1.0.0_x64_en-US.msi` and the local candidate share UpgradeCode `{BC98A9AA-0333-50F6-A3C9-638DACAB2046}`. The released filename is 1.0.0, but its embedded MSI `ProductVersion` is 0.1.0. This confirms installer identity only; MSI-to-MSI upgrade behavior remains unverified. The isolated upgrade test is optional for 1.1.0 under the user waiver below.

### Legacy NSIS Installer (`.exe`)

The following NSIS settings describe existing per-user installations only; they are not included in new builds.

- Per-user install (`installMode: currentUser`): no admin rights, no UAC prompt
- Start Menu shortcut in `Ground Control` folder
- Optional Desktop shortcut
- Uninstall registration in Windows Add/Remove Programs
- File associations: none (Ground Control is not a file handler)
- Estimated size displayed in Add/Remove Programs
- Run after install option
- Custom template `apps/desktop/src-tauri/windows/installer.nsi` (`nsis.template`): the stock Tauri 2.11.4 template with two deliberate changes: (a) `SetCompressor /SOLID "{{compression}}"` becomes non-solid `SetCompressor "{{compression}}"`, and (b) the `NSIS_HOOK_PREOLDUNINSTALL` block in `reinst_uninstall:` (see "Custom template changes" below). The staged payload is over 2 GB, and a solid LZMA stream over ~1.8 GB makes makensis fail with `error mmapping file ... out of range`. Non-solid LZMA compresses each file separately. When upgrading the Tauri CLI, re-derive the template from the new stock one and re-apply both changes.
- Installer hooks `apps/desktop/src-tauri/windows/hooks.nsh` (`nsis.installerHooks`): stop the sidecar and Phonon worker before install and uninstall, and migrate a legacy all-users install. See [Legacy NSIS upgrades](#legacy-nsis-upgrades).

## Tauri Bundle Configuration

The `tauri.conf.json` bundle section controls installer generation:

```json
{
  "bundle": {
    "active": true,
    "targets": ["msi"],
    "icon": ["icons/32x32.png", "icons/128x128.png", "icons/icon.ico"],
    "externalBin": ["binaries/ground-control-backend"],
    "resources": ["_internal", "phonon-worker", "voice-worker", "resources/THIRD_PARTY_NOTICES.txt"]
  }
}
```
No WiX `upgradeCode` is configured; Tauri derives it from the unchanged product identity.

## Build Pipeline

### Local Build

```powershell
# 1. Install all build dependencies (includes PyInstaller)
uv pip install -e "backend/[build]"

# 2. Build the Python sidecar
scripts/build-sidecar.ps1

# 3. Build the MSI installer
cd apps/desktop
pnpm tauri build --bundles msi
```

Alternatively, use the all-in-one build script:

```powershell
scripts/build-installer.ps1 -PythonExe ".venv\Scripts\python.exe" -BundleTarget msi
```

Output location: `apps/desktop/src-tauri/target/release/bundle/msi/`.

### CI Build (GitHub Actions)

The release workflow automates:

1. Lint and test (frontend + backend)
2. Build PyInstaller sidecar on Windows runner
3. Build Tauri MSI with sidecar included
4. Upload artifacts (MSI installer, portable zip)
5. Create GitHub Release with assets (on tag push)

## Release Flow

The release scripts select the signed MSI, its `.sig`, and `latest.json`; they do not select or publish NSIS installers. The isolated updater regression uses the MSI platform target `windows-x86_64-msi`. Production Settings remains browser-managed and does not consume this feed.

### MSI Release Flow

The release flow builds the per-machine MSI, signs it for the isolated Tauri updater regression, and attaches the MSI, signature, and manifest to a GitHub release.

```powershell
scripts\release.ps1 -Version 0.2.0 -DryRun   # build and validate; nothing permanent
scripts\release.ps1 -Version 0.2.0           # commit, tag, push, publish (two confirmations)
```

Environment variables (presence is checked; values are never printed or stored):

| Variable                             | Purpose                                                                |
| ------------------------------------ | ---------------------------------------------------------------------- |
| `GH_TOKEN`                           | Optional GitHub token for the `gh` CLI; `gh auth login` also works     |
| `TAURI_SIGNING_PRIVATE_KEY`          | Updater private key (key content or path to the key); read by Tauri    |
| `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` | Key password; needed when the key is password-protected                |

`TAURI_SIGNING_PRIVATE_KEY` is the only accepted key variable: `scripts\release.ps1` fails the pre-flight without it, and `tauri build` needs it to produce the `.sig`.

Steps: pre-flight (env, `tauri.conf.json` updater settings, clean tree, free tag) → `scripts\set-version.ps1` → move `[Unreleased]` to `[X.Y.Z] - date` in `CHANGELOG.md` → `scripts\build-installer.ps1 -BundleTarget msi` → `scripts\new-update-manifest.ps1` writes and validates `latest.json` → commit `chore(release): vX.Y.Z`, tag, push → create the release and upload the files.

The non-empty `[Unreleased]` check is not part of the pre-flight: it runs inside the CHANGELOG move, after the version bump. If it fails, the script stops and restores the bumped files (a dry run restores them too), so nothing is left behind.

**Dry-run isolation.** `-DryRun` saves the bytes of every version file (and `CHANGELOG.md`) before bumping and restores them at the end, also on failure. It never commits, tags, pushes or makes release or package-registry writes, and still needs the env variables so that the pre-flight is realistic. The normal build still runs and may download dependencies (for example crates, npm packages and Python wheels). `-SkipBuild`, `-ArtifactDir`, `-SkipUpdaterConfigCheck` and the hidden `-RepoRoot` exist for offline tests and are rejected without `-DryRun`.

**Update manifest.** `latest.json` is uploaded next to the installer:

```json
{
  "version": "0.2.0",
  "notes": "<CHANGELOG section for 0.2.0>",
  "pub_date": "2026-01-01T00:00:00Z",
  "platforms": {
    "windows-x86_64-msi": {
      "signature": "<contents of the .sig file>",
      "url": "https://github.com/GautamVhavle/Ground-Control/releases/download/v0.2.0/GROUNDCONTROL_0.2.0_x64_en-US.msi"
    }
  }
}
```

Validate any manifest with `scripts\new-update-manifest.ps1 -Validate -ManifestPath <file>`.

**Uploads.** `scripts\release.ps1` creates the GitHub release and attaches `GROUNDCONTROL_X.Y.Z_x64_en-US.msi`, its `.sig` and `latest.json` as release assets. The optional `-PortableZip` is attached as an extra asset. `scripts\upload-release.ps1` uploads a single asset to an existing release (replacing an asset of the same name). The updater's stable manifest endpoint is `https://github.com/GautamVhavle/Ground-Control/releases/latest/download/latest.json`.

**Release host.** The releases download base URL is the single constant `$UPDATE_RELEASES_BASE_URL` in `scripts\new-update-manifest.ps1` (`https://github.com/GautamVhavle/Ground-Control/releases/download`). The updater endpoint in `tauri.conf.json` must point at the matching `latest.json` asset.

**Dry run with a throwaway key.** To exercise signing without the real key (after P5.1 enables `createUpdaterArtifacts`):

```powershell
$keyDir = Join-Path (Resolve-Path .).Path "temp\release-dryrun\keys"   # from the repo root
pnpm --dir apps/desktop tauri signer generate --ci -w "$keyDir\dryrun.key"
$env:TAURI_SIGNING_PRIVATE_KEY = "$keyDir\dryrun.key"   # absolute: the build runs from apps\desktop
scripts\release.ps1 -Version 0.2.0 -DryRun
Remove-Item $keyDir -Recurse -Force
```

## AppData Directory Creation

On first launch, the backend creates required directories:

```
%LOCALAPPDATA%\Ground Control\models\speech\
%LOCALAPPDATA%\Ground Control\models\llm\
%LOCALAPPDATA%\Ground Control\cache\
%LOCALAPPDATA%\Ground Control\logs\
%APPDATA%\Ground Control\config\
```

The SQLite database is created at `%APPDATA%\Ground Control\groundcontrol.db`.

## Uninstall Behavior

The uninstaller removes:

- The files it installed (listed individually; no recursive delete of the install directory)
- Start Menu shortcuts
- Desktop shortcut (if created)
- Registry entries (startup, uninstall)

The uninstaller does **not** remove user data in `%APPDATA%\Ground Control\` and `%LOCALAPPDATA%\Ground Control\` (database, config, models, cache, logs). The "Delete app data" checkbox only removes the identifier-based folders `%APPDATA%\com.groundcontrol.app\` and `%LOCALAPPDATA%\com.groundcontrol.app\` (webview data). See [Legacy NSIS upgrades](#legacy-nsis-upgrades).

## Legacy NSIS Upgrades

Findings from reading the custom template `windows/installer.nsi` (Tauri 2.11.4 stock, non-solid compression) and the behaviour added by `windows/hooks.nsh`. Line numbers refer to the template.

**Existing-install detection.** Keyed by product name, not by the identifier. The template reads `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Ground Control` (`UninstallString`, `DisplayVersion`) and restores the previous install directory from the default value of `HKCU\Software\Gautam Vhavle\Ground Control` (`RestorePreviousInstallLocation`, L902). The identifier `com.groundcontrol.app` is only used for the app-data folders the uninstaller can delete. A WiX (MSI) install is detected separately (`PageReinstall`, L189): it scans the 64-bit view of `HKLM\...\Uninstall` for `DisplayName` + `Publisher` equal to the product name + manufacturer and an `UninstallString` containing `msiexec`.

**Same, older and newer versions** (`SemverCompare` of the installer version against `DisplayVersion`; `allowDowngrades` defaults to true and is true in the generated template):

| Installed vs installer | Interactive reinstall page (no `/UPDATE`)                                  |
| ---------------------- | -------------------------------------------------------------------------- |
| Same version           | "Add/Reinstall" (default) or "Uninstall"                                   |
| Older installed        | "Uninstall before installing" (default) or "Do not uninstall"              |
| Newer installed        | Same two choices; "Do not uninstall" stays enabled because downgrades are allowed |

Choosing "uninstall before installing" runs the old `uninstall.exe` with `_?=<dir>` (no `/UPDATE`), which shows the uninstaller's own pages including the "Delete app data" checkbox. That checkbox only deletes the identifier folders, so the real user data is not at risk (see below). A detected WiX install is always uninstalled first (`WixMode`).

**`/UPDATE` flag.** `tauri-plugin-updater` 2.12.0 (`src/updater.rs`, `updater_parameters`) builds the NSIS command line from the install mode (default `passive`, configurable) and appends the restart flags: `/P /UPDATE` for passive mode (`/S /UPDATE` for `quiet`, `/UPDATE` alone for `basicUi`), followed by `/R /ARGS <args of the running app>` when `restart_after_install` is on (plugin default: on). So the usual argument string is `/P /UPDATE /R /ARGS ...`, and `/UPDATE` is the only flag that changes the template's logic:

- `PageLeaveReinstall` (L311) never uninstalls the old version in update mode (L320) and installs over it, except in `WixMode`.
- An uninstaller started with `/UPDATE` keeps shortcuts, the Run-key autostart value and the app-data folders (L828, L869, L876).
- `/P` hides the pages and auto-closes; `/R` relaunches the app after success (`.onInstSuccess`, L748) in passive and silent mode.

**Running-app check.** `CheckIfAppIsRunning` (L650 install, L787 uninstall) only looks for the main binary `groundcontrol.exe` (current user's processes), prompts in interactive mode and kills it. It does not cover `ground-control-backend.exe` or `ground-control-phonon-worker.exe`. The hooks add that coverage.

**Install directory versus data directory.** For `installMode: currentUser` the default install directory is `$LOCALAPPDATA\Ground Control` (L519), the same folder that holds the app's local data (`cache`, `logs`, `models`, locks). Existing installs keep their recorded `InstallLocation`, so nothing changes for them. Mixing is not a risk today:

- The uninstaller deletes the files it installed one by one and uses non-recursive `RMDir` for the install directory and `RMDir /REBOOTOK` for the resource folders (L823-L825), so `cache`, `models` and the database are never touched.
- The "Delete app data" checkbox runs `RmDir /r` only on `$APPDATA\${BUNDLEID}` and `$LOCALAPPDATA\${BUNDLEID}` (L887-L888), i.e. `com.groundcontrol.app`, not on `Ground Control`. It is skipped in update mode.
- An upgrade (`/UPDATE`) never runs an uninstaller; the interactive "uninstall before installing" path runs one that shows the checkbox, which only affects the identifier folders.
- Install and data subfolders do not collide (`_internal`, `phonon-worker`, executables versus `models`, `cache`, `logs`).

Consequence: a manual uninstall never removes the real data folders, even with the checkbox ticked; the user deletes `%APPDATA%\Ground Control` and `%LOCALAPPDATA%\Ground Control` by hand. Making the checkbox delete them is a product decision that is not part of the installer hooks.

**Hooks (`windows/hooks.nsh`).**

- `NSIS_HOOK_PREINSTALL` runs after `SetOutPath`, before the template's own running-app check and before any file is extracted. It (1) closes the main app with the template's check, so the shell's sidecar supervisor cannot respawn the sidecar, (2) runs `taskkill /F /T /IM` for `ground-control-backend.exe` and `ground-control-phonon-worker.exe` (results ignored), (3) waits up to 5 s until the sidecar and worker executables and the top-level DLLs of `_internal` and `phonon-worker\_internal` can be opened for writing, then continues with a log line, and (4) runs the legacy migration below.
- `NSIS_HOOK_PREOLDUNINSTALL` runs just before the template starts an old uninstaller (WiX or NSIS). It only records the current user's Run value (see below). It is the one hook that the stock template does not provide.
- `NSIS_HOOK_POSTINSTALL` restores the Run value when needed (see below).
- `NSIS_HOOK_PREUNINSTALL` runs the same main-app check, process kill and lock wait.
- Nothing in the hooks deletes any folder, registry value or AppData content.

**Custom template changes.** There are two changes to the stock `windows/installer.nsi`. (a) `SetCompressor /SOLID "{{compression}}"` becomes the non-solid `SetCompressor "{{compression}}"` (see the compression note above). (b) The block in `reinst_uninstall:` (L350-L353: the comment `; Ground Control: custom hook so the Run value can be saved before the old uninstaller deletes it` and the `!ifmacrodef NSIS_HOOK_PREOLDUNINSTALL` / `!insertmacro` / `!endif` lines). Change (b) shifts every later template line number quoted above by +4. When the template is re-derived from the stock one after a Tauri CLI upgrade, re-apply both.

**Autostart (Run) value across upgrades.** The app registers autostart as the value `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\Ground Control` (named after the product). The old uninstaller deletes it unless it runs with `/UPDATE`, so a manual (non-`/UPDATE`) upgrade would silently turn autostart off. The NEW installer therefore:

1. reads the value once, before the old uninstaller runs (`NSIS_HOOK_PREOLDUNINSTALL`, and the legacy-migration path before the elevated removal);
2. in `NSIS_HOOK_POSTINSTALL` writes it back only if it existed before and is absent after.

A fresh install never gets the value, and a value that is still present is left unchanged. The restore handles `REG_SZ` values only, which is the type the Tauri autostart code writes. Coverage: hook-less old version to hook-ful new version works (the capture and the restore are both done by the new installer); hook-ful to hook-ful works. It cannot cover a hook-less NEW installer: downgrading to a hook-less build through its interactive page (default "uninstall before installing") loses the value, because that installer cannot capture it. A silent downgrade (`/S`) keeps it, because no uninstaller runs.

**Reinstall page default.** For an older or newer installed version the interactive page defaults to "uninstall before installing" (the old uninstaller runs with `_?=<dir>`, shows its pages and removes shortcuts, the Run value and the uninstall key before the new files go in). "Delete app data" on those pages only removes the `com.groundcontrol.app` identifier folders (`%APPDATA%\com.groundcontrol.app`, `%LOCALAPPDATA%\com.groundcontrol.app`), never `%APPDATA%\Ground Control` or `%LOCALAPPDATA%\Ground Control`.

**Legacy all-users install (0.1.0 WiX MSI, or a per-machine NSIS install).** The hook scans the 64-bit and the 32-bit `HKLM` Uninstall views for `DisplayName` equal to the product name (`${PRODUCTNAME}`, so a test build with another product name never matches the real product). A GUID key name is removed with `msiexec.exe /x {GUID} /passive /norestart`; an NSIS key is removed with its `uninstall.exe /S _?=<install dir>`. Both run through an elevated shell call, so **Windows shows a UAC prompt** (the installer itself stays per-user). In interactive mode a message box first explains this, says that settings and history are kept, and lets the user decline; if removal fails the install continues and the user is told how to remove the old one in Windows Settings. In silent (`/S`) and update (`/UPDATE`) mode the legacy install is only logged with `DetailPrint`. For the 0.1.0 MSI the template's own WiX handling (`WixMode`, above) usually removes it first, on the reinstall page and without the hook's message; the hook then finds nothing.

Known limitations: the lock probe only covers top-level DLLs and executables (a locked file in a deeper folder is still reported by the template's `File` retry dialog); `taskkill` only succeeds for the current user's processes; the hook does not change the default install directory.

**Optional MSI upgrade matrix (user waiver, 2026-10-26).** The MSI install, update, and upgrade validation below is not a release blocker for 1.1.0. Results have not been run and must not be described as passing. `scripts\test-upgrade-matrix.ps1` tests an isolated UpdateTest identity by default. It validates MSI product identity, version, ProductCode, and shared UpgradeCode before installing. Cases cover fresh install, same-version repair, MSI-to-MSI upgrade, downgrade, and uninstall/AppData preservation. The harness launches only the installed backend sidecar, and only after the disposable-VM and elevation gates, with process-scoped overrides for both Ground Control data roots and the Windows AppData environment variables. It requires the backend to create its overridden roaming `config` and local `logs` directories, then seeds markers in those exact roots and checks their hashes after each operation. All install files and marker data are isolated under `temp\upgrade-matrix`; MSI registration is per-machine. If run, use only a disposable VM from an elevated PowerShell with both explicit safety switches. Pass the released `GROUNDCONTROL_1.0.0_x64_en-US.msi` as `InstallerA` and set `-VersionA 0.1.0` (its embedded `ProductVersion`) with the production identity switches to exercise the real UpgradeCode transition:

```powershell
.\scripts\test-upgrade-matrix.ps1 -InstallerA <GROUNDCONTROL_1.0.0_x64_en-US.msi> -InstallerB <GROUNDCONTROL_1.1.0_x64_en-US.msi> `
  -VersionA 0.1.0 -VersionB 1.1.0 -ProductName Ground Control -Identifier com.groundcontrol.app -ProductionIdentity `
  -DisposableVm -AllowMachineInstall
```

The production-identity run is restricted to a disposable VM because it registers the real product identity in HKLM. The script refuses to launch UAC; an already elevated shell is required. The prior 30/30 NSIS `.exe` result is not MSI evidence. Per the user waiver, current MSI outcomes remain unverified and are optional for the 1.1.0 release.

Matrix cases and current evidence:

| Case | Path | Expected result | Status |
| --- | --- | --- | --- |
| 1 | Fresh MSI install | Candidate registers at the isolated install path | Not run; optional, unverified |
| 2 | Same-version MSI repair | Version and marker data remain intact | Not run; optional, unverified |
| 3 | Released 1.0.0 MSI to candidate MSI | Shared UpgradeCode upgrades in place; data markers remain intact | Not run; optional, unverified |
| 4 | Candidate MSI downgrade to baseline MSI | Older version registers; data markers remain intact (`AllowDowngrades=yes`) | Not run; optional, unverified |
| 5 | MSI uninstall | MSI registration and install files are removed; data markers remain | Not run; optional, unverified |

## Auto-Update

macOS production builds check the stable feed at `https://github.com/GautamVhavle/Ground-Control/releases/latest/download/latest.json` four seconds after launch and every six hours while the app stays open. A manual **Check for updates** action lives in **Settings → Software update**. Automatic network failures stay quiet; manual failures show a retry action and never claim the app is current.

When a newer semantic version is available, Ground Control starts the signed download automatically and shows progress in a compact floating card. `download_update` uses the Tauri updater plugin to verify the minisign signature, then writes the archive atomically under `~/Library/Caches/Ground Control/updates/` with mode `0600`. The verified SHA-256 is retained separately.

Installation happens only after the user selects **Restart to update**. `install_update` rehashes the staged archive, stops the Python sidecar process tree, snapshots `groundcontrol.db`, its SQLite WAL files, and the imported-model manifest under `~/Library/Caches/Ground Control/update-backups/`, then calls the platform installer. On macOS it relaunches with `AppHandle::restart`. Only the `.app` bundle is replaced. Settings, history, imported model references, downloaded weights, provider credentials, and permissions remain in their existing directories.

The release workflow at `.github/workflows/release.yml` runs for tags matching `v*`. It builds on an Apple silicon `macos-26` runner, compiles the optional FoundationModels helper, creates the signed app archive, writes and validates `latest.json`, and publishes the DMG, `.app.tar.gz`, `.sig`, and manifest to GitHub Releases. It requires the repository secrets `TAURI_SIGNING_PRIVATE_KEY` and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`. `plugins.updater.requireSignedVersion` is enabled so a manifest cannot pair a newer version string with an older signed archive.

Ground Control 1.2 predates this production UI and is not updater-capable. Installing the first release that contains this section is a one-time manual upgrade. Releases from that version forward update through the in-app flow.

## Code Signing

Authenticode code signing (Windows SmartScreen trust) is not done yet. See [CODE_SIGNING.md](CODE_SIGNING.md). It is separate from the updater signature above.

## Size Budget

| Component                       | Estimated Size  |
| ------------------------------- | --------------- |
| Tauri shell (Ground Control.exe)    | ~5 MB           |
| React frontend (bundled)        | ~2 MB           |
| Python sidecar (PyInstaller)    | ~12 MB exe + ~260 MB libraries |
| CUDA runtime packages           | ~914 MB        |
| **Total sidecar (with CUDA)**   | ~1,538 MB      |
| Phonon-2 worker (frozen, with torch) | ~46 MB exe + libraries |
| **Measured legacy installer (NSIS, non-solid LZMA)** | 1,181,099,091 bytes (~1,126 MiB) |

The sidecar ships no model weights; speech and voice models are downloaded on
demand when the user selects them. NVIDIA headers and import libraries are
excluded from the spec. Installer compression reduces the shipped size. On Windows,
CUDA DLLs are discovered under `_internal/nvidia/<package>/bin` in the frozen bundle and
under `site-packages/nvidia/<package>/bin` in a development environment.

---

## Production Build Checklist & Known Pitfalls

This section documents every gotcha discovered through real production builds. Read this before making a release.

### 1. PyInstaller Spec - Hidden Imports

PyInstaller's static analysis misses dynamically-imported modules. Every module that is loaded via `importlib.import_module()`, string-based plugin systems, or indirect imports must be listed in `hidden_imports` inside `ground-control-backend.spec`.

**Modules that MUST be in hidden_imports** (discovered the hard way):

```python
hidden_imports = [
    # All groundcontrol submodules - PyInstaller does not recurse into packages
    # that use dynamic import patterns
    "groundcontrol.__main__",
    "groundcontrol.clipboard",
    "groundcontrol.notifications",
    "groundcontrol.plugins",
    "groundcontrol.utils",
    # Database migrations - loaded via importlib.import_module() at runtime;
    # pkgutil.iter_modules() cannot discover these inside a frozen bundle.
    # Add every new migration file here when it is created.
    "groundcontrol.database.migrations",
    "groundcontrol.database.migrations.0001_initial",
    "groundcontrol.database.migrations.0002_drop_logs_table",
    "groundcontrol.database.migrations.0003_transcript_stt_latency",
    # ... (see spec file for full list)
]
```

**Rule**: When you add a new migration file (`NNNN_something.py`), you MUST add `groundcontrol.database.migrations.NNNN_something` to `hidden_imports` in the spec file at the same time.

### 2. Database Migrations in Frozen Bundles

`pkgutil.iter_modules()` does not work inside PyInstaller frozen bundles - it can find no sub-modules. The migration runner works around this with a `_KNOWN_MIGRATIONS` fallback list in `_migrations.py`:

```python
_KNOWN_MIGRATIONS = [
    "0001_initial",
    "0002_drop_logs_table",
    "0003_transcript_stt_latency",
    # ADD EVERY NEW MIGRATION NAME HERE
]
```

This list must be kept in sync with the actual migration files. When you add `0002_add_tags.py`, add `"0002_add_tags"` to both `_KNOWN_MIGRATIONS` and `hidden_imports` in the spec.

**What happens if you forget**: The migration runner silently skips all migrations (no tables created), and every database-backed API endpoint returns 500 with "no such table: X".

### 3. Migration Errors Are Silent Before Logging Is Configured

In `startup/bootstrap.py`, migrations run **before** `configure_logging()` is called (logging must come after settings are loaded, which depends on the database being ready). This means any exception thrown by the migration runner is caught and logged via loguru's default stderr handler - which Tauri does not capture.

**Consequence**: A migration failure produces no visible error in the log file. The app starts normally, but all history/transcript API calls fail with 500.

**How to diagnose**:

1. Check `%APPDATA%\Ground Control\groundcontrol.db` exists and has the expected tables (should be 10: `_migrations`, `benchmarks`, `downloads`, `favorites`, `llm_models`, `recent_searches`, `settings`, `speech_models`, `sqlite_sequence`, `transcripts`).
2. If the database only has `Settings`, migrations never ran.
3. Run the sidecar directly with stdout/stderr redirected to files to capture output before loguru is configured.

### 4. CORS Origins - Tauri 1 vs Tauri 2

Tauri 1 served the WebView frontend from `tauri://localhost`.  
Tauri 2 on Windows serves from `http://tauri.localhost` (and `https://tauri.localhost` in some configs).  
Tauri 2 on macOS and Linux serves from `tauri://localhost` - the same origin string as Tauri 1, and the one the macOS WebView actually sends.

The FastAPI CORS middleware in `config/settings.py` must include **all** of them:

```python
allowed_origins: list[str] = [
    "http://localhost:1420",       # Vite dev server
    "https://tauri.localhost",     # Tauri 2 production (Windows variant)
    "http://tauri.localhost",      # Tauri 2 production (Windows)
    "tauri://localhost",           # Tauri 2 production (macOS/Linux)
]
```

`tauri://localhost` was missing from the defaults at one point: on macOS every REST call
failed with a CORS error ("Failed to connect to http://127.0.0.1:8741/...") while WebSockets
still worked. Body-less `POST` calls such as `/api/recording/start` were still executed by
the backend (simple requests skip preflight), so the backend started recording while the
UI reported a connection failure. Keep `tauri://localhost` in the list.

**What happens if wrong**: Every `fetch()` call from the frontend silently fails with a CORS error. The backend logs show requests arriving and returning 200, but the browser blocks the response. The UI shows a perpetual loading/error state with no useful error message.

### 5. PyInstaller Output Layout - `_internal/` Subdirectory

PyInstaller 6+ places all support files (DLLs, `.pyc` files, data) into an `_internal/` subdirectory next to the `.exe`. This is different from PyInstaller 5 which placed everything flat.

The Tauri sidecar configuration and build scripts must account for this layout. The `ground-control-backend.spec` spec uses `COLLECT` (not `onefile` mode) so the output is a directory, not a single `.exe`.

**When copying the sidecar to the Tauri binaries directory**, copy the entire `dist/ground-control-backend/` folder, not just the `.exe`. The `build-installer.ps1` script handles this automatically.

**What happens if you copy only the `.exe`**: The sidecar crashes immediately with `Failed to load Python DLL ... python312.dll ... The specified module could not be found`.

### 6. NSIS Compression Takes a Long Time

The payload (sidecar, CUDA libraries, Whisper and Phonon-2 models, Phonon worker) is ~2.3 GB uncompressed and compresses to ~1.13 GiB. `makensis.exe` takes 25-65 minutes on a development machine (CPU-bound, single thread, no progress output, no disk writes in the final phase).

Do not assume the build has hung. Wait for `makensis.exe` to exit naturally.

The stock Tauri template uses `SetCompressor /SOLID lzma`, which fails above ~1.8 GB with `error mmapping file ... is out of range`. `bundle.windows.nsis.template` therefore points to `windows/installer.nsi`, a copy of the Tauri 2.11.4 template using non-solid LZMA. After upgrading the Tauri CLI, re-derive the template from the new stock one.

### 7. Build Script - `-SkipSidecar` Flag

`build-installer.ps1` accepts a `-SkipSidecar` flag. When set, it skips the PyInstaller build and uses whatever is already in `apps/desktop/src-tauri/binaries/`. Use this when:

- You only changed frontend or Rust code (Python sidecar unchanged)
- You want faster iteration on the Tauri bundle

Do **not** use `-SkipSidecar` when you have changed any Python code.

### 8. Fresh Install vs Upgrade

The database migration system is forward-only and idempotent. On a fresh install, all pending migrations are applied. On an upgrade, only unapplied migrations run. The `_migrations` table tracks applied versions.

**If a user had a previous install** with a corrupt or partial schema, the migration runner may fail schema validation after applying migrations (it checks that all required tables exist). In this case, the safest recovery is to delete `%APPDATA%\Ground Control\groundcontrol.db` and let the app recreate it from scratch. A backup is automatically created at `groundcontrol.db.backup` before any migration batch.

### 9. Complete Pre-Release Verification Steps

Run these before tagging a release:

```powershell
# 1. TypeScript - zero errors
cd apps/desktop
pnpm typecheck

# 2. Frontend lint - zero warnings
pnpm lint

# 3. Python types - zero errors
cd ../../backend
pyright

# 4. Python lint
ruff check .

# 5. Python tests - coverage >= 85%
python -m pytest tests/ -v --cov=groundcontrol

# 6. Full installer build (sidecar + Tauri)
cd ..
.\scripts\build-installer.ps1 -PythonExe ".venv\Scripts\python.exe"

# 7. Smoke test on a clean database (delete groundcontrol.db first)
Remove-Item "$env:APPDATA\Ground Control\groundcontrol.db*" -Force -ErrorAction SilentlyContinue
# Install the NSIS installer, launch the app, then:
$eps = @("health","settings","audio/devices","speech/status","llm/status","recording/status","history?page=1&per_page=1","downloads")
foreach ($ep in $eps) {
    try { $r = Invoke-WebRequest "http://127.0.0.1:8741/api/$ep" -ErrorAction Stop; Write-Host "OK  $ep" }
    catch { Write-Host "FAIL $ep - $($_.Exception.Message)" }
}

# 8. Verify database schema
# All 10 tables must be present: _migrations, benchmarks, downloads, favorites,
# llm_models, recent_searches, settings, speech_models, sqlite_sequence, transcripts
```

All 8 smoke test endpoints must return 200 before a release is cut.
