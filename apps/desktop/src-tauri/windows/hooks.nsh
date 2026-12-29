; Ground Control installer hooks, included by windows/installer.nsi through `nsis.installerHooks`.
;
; The file is included before the template defines PRODUCTNAME, INSTDIR helpers and its Vars, so
; everything that uses them lives in macros, which NSIS expands at the point of insertion.
; The sidecar and the Phonon worker are not covered by the template's running-app check,
; which only looks for the main binary.

!define SF_UNINSTALL_ROOT "Software\Microsoft\Windows\CurrentVersion\Uninstall"
!define SF_RUN_KEY "Software\Microsoft\Windows\CurrentVersion\Run"

; The Run autostart value is captured before an old uninstaller runs and restored after the install
Var SfRunPresent
Var SfRunValue

; Remembers the current user's Run value (named after the product) once per install run.
; A second call is ignored once a value was captured, because the old uninstaller has deleted it.
!macro GROUNDCONTROL_CAPTURE_RUN
  ${If} $SfRunPresent != 1
    ClearErrors
    ReadRegStr $SfRunValue HKCU "${SF_RUN_KEY}" "${PRODUCTNAME}"
    ${If} ${Errors}
      StrCpy $SfRunPresent 0
    ${Else}
      StrCpy $SfRunPresent 1
    ${EndIf}
  ${EndIf}
!macroend

; Writes the captured value back only when there was one and it is now absent, so a fresh install
; never gets a value and a value that is still present (or was changed meanwhile) is left alone.
!macro GROUNDCONTROL_RESTORE_RUN
  ${If} $SfRunPresent == 1
    ClearErrors
    ReadRegStr $0 HKCU "${SF_RUN_KEY}" "${PRODUCTNAME}"
    ${If} ${Errors}
      WriteRegStr HKCU "${SF_RUN_KEY}" "${PRODUCTNAME}" "$SfRunValue"
    ${EndIf}
  ${EndIf}
!macroend

; Kills the sidecar and the Phonon worker, then waits up to 5 s for their files to be released.
; ID keeps the labels unique per insertion.
!macro GROUNDCONTROL_STOP_PROCESSES ID
  Push $0
  Push $1
  Push $2
  Push $3
  Push $4
  Push $5
  Push $6

  ; 128 (not running) and access-denied results are expected and ignored
  nsExec::Exec '"$SYSDIR\taskkill.exe" /F /T /IM ground-control-backend.exe'
  Pop $0
  nsExec::Exec '"$SYSDIR\taskkill.exe" /F /T /IM ground-control-phonon-worker.exe'
  Pop $0

  StrCpy $1 0
  sf_lock_retry_${ID}:
    StrCpy $2 0
    !insertmacro GROUNDCONTROL_PROBE_LOCKS ${ID}_a "$INSTDIR" "ground-control-backend.exe"
    !insertmacro GROUNDCONTROL_PROBE_LOCKS ${ID}_b "$INSTDIR\_internal" "*.dll"
    !insertmacro GROUNDCONTROL_PROBE_LOCKS ${ID}_c "$INSTDIR\phonon-worker" "*.exe"
    !insertmacro GROUNDCONTROL_PROBE_LOCKS ${ID}_d "$INSTDIR\phonon-worker\_internal" "*.dll"
    StrCmp $2 0 sf_lock_done_${ID}
    IntOp $1 $1 + 1
    IntCmp $1 10 sf_lock_timeout_${ID} 0 sf_lock_timeout_${ID}
    Sleep 500
    Goto sf_lock_retry_${ID}
  sf_lock_timeout_${ID}:
    DetailPrint "Some ${PRODUCTNAME} files are still in use; continuing."
  sf_lock_done_${ID}:

  Pop $6
  Pop $5
  Pop $4
  Pop $3
  Pop $2
  Pop $1
  Pop $0
!macroend

; Sets $2 to 1 when any file matching DIR\PATTERN cannot be opened for writing. Uses $3-$5.
!macro GROUNDCONTROL_PROBE_LOCKS ID DIR PATTERN
  FindFirst $3 $4 "${DIR}\${PATTERN}"
  sf_probe_next_${ID}:
    StrCmp $4 "" sf_probe_end_${ID}
    ClearErrors
    FileOpen $5 "${DIR}\$4" a
    ${If} ${Errors}
      StrCpy $2 1
    ${Else}
      FileClose $5
    ${EndIf}
    FindNext $3 $4
    Goto sf_probe_next_${ID}
  sf_probe_end_${ID}:
  FindClose $3
!macroend

; Looks for a legacy all-users install (MSI or NSIS) in one HKLM registry view and, in interactive
; mode, offers to remove it. At most one match per view is handled. Uses $0-$8.
!macro GROUNDCONTROL_SCAN_LEGACY VIEW
  SetRegView ${VIEW}
  StrCpy $0 0
  sf_scan_next_${VIEW}:
    EnumRegKey $1 HKLM "${SF_UNINSTALL_ROOT}" $0
    StrCmp $1 "" sf_scan_done_${VIEW}
    IntOp $0 $0 + 1
    ReadRegStr $2 HKLM "${SF_UNINSTALL_ROOT}\$1" "DisplayName"
    StrCmp $2 "${PRODUCTNAME}" 0 sf_scan_next_${VIEW}

    ReadRegDWORD $3 HKLM "${SF_UNINSTALL_ROOT}\$1" "WindowsInstaller"
    StrCpy $4 $1 1
    StrCpy $8 ""
    ${If} $4 == "{"
      StrCpy $5 "msiexec.exe"
      StrCpy $6 "/x $1 /passive /norestart"
    ${ElseIf} $3 = 1
      DetailPrint "Legacy ${PRODUCTNAME} MSI entry $1 has no product code key; not removed."
      Goto sf_scan_done_${VIEW}
    ${Else}
      ReadRegStr $7 HKLM "${SF_UNINSTALL_ROOT}\$1" "UninstallString"
      ReadRegStr $8 HKLM "${MANUPRODUCTKEY}" ""
      ${If} $7 == ""
      ${OrIf} $8 == ""
      ${OrIfNot} ${FileExists} "$8\uninstall.exe"
        DetailPrint "Legacy ${PRODUCTNAME} install $1 has no usable uninstaller; not removed."
        Goto sf_scan_done_${VIEW}
      ${EndIf}
      StrCpy $5 "$8\uninstall.exe"
      ; _?= makes the NSIS uninstaller run in place so that ExecShellWait really waits for it
      StrCpy $6 "/S _?=$8"
    ${EndIf}

    ${If} ${Silent}
    ${OrIf} $UpdateMode = 1
      DetailPrint "Legacy all-users ${PRODUCTNAME} install found ($1); not removed in silent or update mode."
      Goto sf_scan_done_${VIEW}
    ${EndIf}

    MessageBox MB_YESNO|MB_ICONQUESTION "An older all-users installation of ${PRODUCTNAME} was found.$\n$\nIt must be removed before this per-user version is installed. Windows will ask for administrator permission to do this.$\n$\nYour settings and history are kept.$\n$\nRemove the older installation now?" IDYES sf_remove_${VIEW}
    DetailPrint "Legacy all-users ${PRODUCTNAME} install ($1) kept at the user's request."
    Goto sf_scan_done_${VIEW}

    sf_remove_${VIEW}:
    DetailPrint "Removing legacy all-users ${PRODUCTNAME} install ($1)"
    !insertmacro GROUNDCONTROL_CAPTURE_RUN
    ExecShellWait "runas" "$5" "$6" SW_SHOWNORMAL
    ReadRegStr $2 HKLM "${SF_UNINSTALL_ROOT}\$1" "DisplayName"
    ${If} $2 == "${PRODUCTNAME}"
      DetailPrint "The legacy install ($1) is still registered after the uninstaller ran."
      MessageBox MB_OK|MB_ICONEXCLAMATION "The older installation of ${PRODUCTNAME} could not be removed. The new version will still be installed; you can remove the older one later in Windows Settings > Apps."
    ${Else}
      DetailPrint "Legacy install ($1) removed."
      ${If} $8 != ""
        Delete "$8\uninstall.exe"
        RMDir "$8"
      ${EndIf}
    ${EndIf}
  sf_scan_done_${VIEW}:
!macroend

!macro GROUNDCONTROL_MIGRATE_LEGACY
  !if "${INSTALLMODE}" == "currentUser"
    Push $0
    Push $1
    Push $2
    Push $3
    Push $4
    Push $5
    Push $6
    Push $7
    Push $8

    !insertmacro GROUNDCONTROL_SCAN_LEGACY 64
    !insertmacro GROUNDCONTROL_SCAN_LEGACY 32
    ; Restore the registry view and shell context the template expects
    !insertmacro SetContext

    Pop $8
    Pop $7
    Pop $6
    Pop $5
    Pop $4
    Pop $3
    Pop $2
    Pop $1
    Pop $0
  !endif
!macroend

; Runs after SetOutPath and before the template's running-app check and file extraction.
; The main app is closed first (with the template's own prompt) so that the supervisor in the
; shell cannot respawn the sidecar after it has been killed.
!macro NSIS_HOOK_PREINSTALL
  !insertmacro CheckIfAppIsRunning "${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  !insertmacro GROUNDCONTROL_STOP_PROCESSES install
  !insertmacro GROUNDCONTROL_MIGRATE_LEGACY
!macroend

; Runs after the install, so a new install that was cancelled leaves no autostart entry behind.
!macro NSIS_HOOK_POSTINSTALL
  !insertmacro GROUNDCONTROL_RESTORE_RUN
!macroend

; Custom hook (one template line in installer.nsi, not a stock Tauri hook): runs in the NEW installer
; right before it starts the old uninstaller (manual upgrade, same-version reinstall, MSI migration).
; That uninstaller may predate these hooks and deletes the Run value, so the value is captured here.
!macro NSIS_HOOK_PREOLDUNINSTALL
  !insertmacro GROUNDCONTROL_CAPTURE_RUN
!macroend

; Runs before the template's running-app check and before any file is deleted.
!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro CheckIfAppIsRunning "${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  !insertmacro GROUNDCONTROL_STOP_PROCESSES uninstall
!macroend
