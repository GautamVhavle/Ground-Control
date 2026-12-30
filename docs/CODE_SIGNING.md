# Ground Control Code Signing Guide

This document covers Windows code signing requirements, the certificate procurement process, CI integration, and how to verify that release artifacts are correctly signed.

---

## Why Code Signing Matters

Windows Defender SmartScreen displays a "Windows protected your PC" warning for any unsigned executable from an unknown publisher. An Extended Validation (EV) certificate eliminates the warning immediately upon first launch because EV certificates carry instant SmartScreen reputation. A standard OV (Organization Validation) certificate removes the warning only after the binary has accumulated sufficient download volume across users.

For a shipping desktop product, an EV certificate is strongly recommended.

---

## Certificate Requirements

| Property       | Requirement                                                                                               |
| -------------- | --------------------------------------------------------------------------------------------------------- |
| Type           | EV (Extended Validation) Code Signing - preferred; OV accepted                                            |
| Algorithm      | RSA 4096-bit or ECC P-256 (SHA-256 digest)                                                                |
| Standard       | Authenticode (Microsoft PE signing)                                                                       |
| Validity       | 1–3 years (renew before expiry; SmartScreen reputation transfers)                                         |
| Hardware token | EV certificates are always issued to a hardware HSM (USB token) - the private key never leaves the device |
| Timestamping   | Required - ensures signatures remain valid after certificate expiry                                       |

### Recommended Certificate Authorities

- **DigiCert** - most widely used; direct GitHub Actions integration available
- **Sectigo** (formerly Comodo) - cost-effective; strong SmartScreen reputation
- **GlobalSign** - good for enterprise procurement workflows

---

## Procurement Process

1. **Choose a CA** from the list above and start an EV order.
2. **Verify your organisation** - the CA will contact your registered business address and phone. This typically takes 1-5 business days.
3. **Receive the USB HSM token** - the CA ships a hardware token (e.g., SafeNet eToken) pre-loaded with the private key.
4. **Install the token driver** on the signing machine (driver provided by the CA).
5. **Export the public certificate** from the token as a `.p7b` or `.cer` file for CI use (the private key stays on the token).

For cloud CI (GitHub Actions), use a cloud-based signing service such as:

- **DigiCert KeyLocker** - HSM-as-a-service; integrates directly with GitHub Actions via `digicert/sm-utils-action`
- **Azure Trusted Signing** - Microsoft's signing service with GitHub Actions support

---

## Local Signing (Development / Testing)

For local testing on a developer machine with the USB token inserted:

```powershell
# Sign a single binary
signtool sign `
  /tr http://timestamp.digicert.com `
  /td sha256 `
  /fd sha256 `
  /a `
  ".\apps\desktop\src-tauri\target\release\Ground Control.exe"

# Verify the signature
signtool verify /pa /v ".\apps\desktop\src-tauri\target\release\Ground Control.exe"
```

`signtool.exe` ships with the Windows SDK and is available in the standard Windows developer environment.

---

## CI Signing with DigiCert KeyLocker (Recommended)

### 1. Store Secrets in GitHub

Add the following repository secrets (Settings → Secrets and variables → Actions):

| Secret                           | Description                                      |
| -------------------------------- | ------------------------------------------------ |
| `SM_API_KEY`                     | DigiCert KeyLocker API key                       |
| `SM_CLIENT_CERT_FILE_B64`        | Base64-encoded PKCS#12 client certificate        |
| `SM_CLIENT_CERT_PASSWORD`        | Password for the PKCS#12 client certificate      |
| `SM_CODE_SIGNING_CERT_SHA1_HASH` | SHA-1 thumbprint of the code signing certificate |

### 2. Add Signing Step to `release.yml`

In the `build` job, after `pnpm tauri build`, add:

```yaml
- name: Set up DigiCert KeyLocker client
  uses: digicert/sm-init-tools-action@v1
  with:
    api_key: ${{ secrets.SM_API_KEY }}
    client_cert_file: ${{ secrets.SM_CLIENT_CERT_FILE_B64 }}
    client_cert_file_password: ${{ secrets.SM_CLIENT_CERT_PASSWORD }}

- name: Sign Tauri binaries
  shell: pwsh
  env:
    SM_CODE_SIGNING_CERT_SHA1_HASH: ${{ secrets.SM_CODE_SIGNING_CERT_SHA1_HASH }}
  run: |
    $bundleDir = "apps/desktop/src-tauri/target/release/bundle"
    $binaries = Get-ChildItem -Path $bundleDir -Recurse -Include "*-setup.exe" | Where-Object { $_.Length -gt 1MB }
    foreach ($binary in $binaries) {
      smctl sign --keypair-alias $env:SM_CODE_SIGNING_CERT_SHA1_HASH `
        --input $binary.FullName `
        --tool signtool `
        -- /tr http://timestamp.digicert.com /td sha256 /fd sha256
      Write-Host "Signed: $($binary.Name)"
    }
```

### 3. Signing the Tauri Updater Signature (separate from Authenticode)

The in-app updater verifies a minisign signature that is independent of Authenticode:

| | Updater key (minisign) | Authenticode certificate |
| --- | --- | --- |
| Checked by | The app, before it runs the installer | Windows SmartScreen and the OS |
| Protects | Update integrity and origin; a tampered or foreign installer is never run | Publisher identity shown to the user |
| Public half | `plugins.updater.pubkey` in `tauri.conf.json` (committed) | Embedded in the signed binary |
| Private half | `TAURI_SIGNING_PRIVATE_KEY` (+ password), supplied only through environment variables at release time | Certificate or signing service credentials |
| Missing | `tauri build` cannot produce updater artifacts, and clients reject unsigned updates | Installer still works but shows an unknown-publisher warning |

Generate the updater key pair once, outside the repository:

```powershell
# In apps/desktop/
pnpm tauri signer generate -w $HOME\.tauri\ground-control-updater.key
```

Put the public key in `tauri.conf.json` → `plugins.updater.pubkey`. Keep the private key and its password out of the repository, logs and chat; scripts read them only from `TAURI_SIGNING_PRIVATE_KEY` and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` and never echo them. `bundle.createUpdaterArtifacts` makes `tauri build` emit the installer signature that `scripts/new-update-manifest.ps1` puts into `latest.json`.

For the macOS production workflow, store the same two values as repository Actions secrets named `TAURI_SIGNING_PRIVATE_KEY` and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`. The workflow uses `scripts/macos/build-update-manifest.py` and `scripts/macos/release-update.sh`, and fails if either secret is missing. `plugins.updater.requireSignedVersion` is enabled so the signature must carry the version announced by `latest.json`.

Rotating the updater key strands existing installs: they only accept updates signed with the key whose public half they shipped with. Rotate only if the private key is compromised, and ship a release signed with the old key that carries the new public key first.

Ground Control 1.2 never invoked its in-app updater and did not publish `latest.json`. The first updater-capable release therefore uses the production key configured in the repository and is installed manually once from the GitHub Release. Later releases can use the normal in-app update flow.

Update artifacts are served over HTTPS from the release host named in `plugins.updater.endpoints`. The updater runs the installer in `passive` mode; the installer is per-user NSIS, so no administrator rights are involved.

---

## Azure Trusted Signing (Alternative)

Microsoft's managed signing service supports GitHub Actions natively and does not require a hardware token.

1. Create an **Azure Trusted Signing account** in the Azure portal.
2. Configure a **Certificate Profile** (Public Trust, for software distribution).
3. Add an Azure service principal with the **Trusted Signing Certificate Profile Signer** role.
4. Store the following as GitHub secrets:

| Secret                            | Description                          |
| --------------------------------- | ------------------------------------ |
| `AZURE_TENANT_ID`                 | Azure AD tenant ID                   |
| `AZURE_CLIENT_ID`                 | Service principal client ID          |
| `AZURE_CLIENT_SECRET`             | Service principal client secret      |
| `AZURE_CODE_SIGNING_ACCOUNT_URI`  | Trusted Signing account endpoint URI |
| `AZURE_CODE_SIGNING_CERT_PROFILE` | Certificate profile name             |

5. Use `azure/trusted-signing-action@v0` in the release workflow.

---

## Verifying Signed Artifacts

After release, verify that artifacts are correctly signed before announcing:

```powershell
# Check Authenticode signature
Get-AuthenticodeSignature ".\Ground Control-1.0.0-setup.exe" | Format-List

# Expected output:
# SignerCertificate  : [Subject: CN=Ground Control Ltd, ...]
# Status             : Valid
# StatusMessage      : Signature verified.
```

A `Status` of `Valid` with no `UnknownError` or `HashMismatch` confirms the binary is correctly signed.

---

## Certificate Renewal

EV certificate renewal typically takes 1–5 business days. Add a calendar reminder **90 days before expiry**.

- SmartScreen reputation carries over to renewed certificates from the same organisation.
- Always timestamp signatures so existing installs continue to verify after the signing certificate expires.
- Update `TAURI_SIGNING_PRIVATE_KEY` if the Tauri updater key is rotated (rare - rotate only if the private key is compromised).

---

## Related Files

| File                                     | Purpose                                                                   |
| ---------------------------------------- | ------------------------------------------------------------------------- |
| `.github/workflows/release.yml`          | CI release pipeline (add signing steps here)                              |
| `apps/desktop/src-tauri/tauri.conf.json` | Tauri updater public key (`plugins.updater.pubkey`)                       |
| `scripts/build-installer.ps1`            | Local build script (run `signtool` manually post-build for local testing) |
| `docs/DISTRIBUTION_TESTING.md`           | Post-sign checklist (Section 6: System Integration → Defender check)      |

---

## macOS signing and notarization

macOS uses Apple's code signing instead of Authenticode. For local development the macOS build
scripts ad-hoc sign every Mach-O file (`codesign --force --sign -`), which is enough for Apple
Silicon to execute the binaries.

Ad-hoc signatures normally use the binary's cdhash as the designated requirement, so macOS
privacy grants (Accessibility, Screen Recording, Microphone) stop matching after every rebuild.
To avoid that, `scripts/macos/build-app.sh` signs the ad-hoc bundle with identifier-only
designated requirements - `com.groundcontrol.app` for the app, `com.groundcontrol.app.backend`,
`com.groundcontrol.app.phonon-worker` and `com.groundcontrol.app.voice-worker` for the nested binaries -
so TCC grants persist across rebuilds. Developer ID builds (`APPLE_SIGNING_IDENTITY` set) use
the standard certificate-based requirements.

For distribution, see [MACOS.md](MACOS.md#signing-and-notarization-release). Summary:

| Item | Value |
| --- | --- |
| Certificate | Developer ID Application (Apple Developer Program) |
| Entitlements | `apps/desktop/src-tauri/entitlements.plist` (audio input, Apple Events, JIT, unsigned executable memory, library-validation exemption) |
| Signing | `APPLE_SIGNING_IDENTITY` environment variable; `hardenedRuntime: true` in `tauri.macos.conf.json` for release |
| Notarization | `xcrun notarytool submit <archive> --keychain-profile <profile> --wait` then `xcrun stapler staple` |
| Updater | Tauri `.app.tar.gz` + `.sig`; manifest platform key `darwin-aarch64` |

Windows signing sections above remain unchanged.
