; The Windows installer. Built by build.py, which passes VERSION, SOURCE, OUTPUT and SIZE_KB.
; One click: no choices, no administrator rights, installs for the signed-in user and starts the app.
Unicode true
ManifestDPIAware true
ManifestSupportedOS Win10
!ifdef FAST
  SetCompressor zlib
!else
  SetCompressor /SOLID lzma
  SetCompressorDictSize 64
!endif
!include LogicLib.nsh
!include x64.nsh
!include WinVer.nsh
!include FileFunc.nsh

Name "${NAME}"
OutFile "${OUTPUT}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\${NAME}"
Icon "${ICON}"
UninstallIcon "${ICON}"
BrandingText "${NAME} ${VERSION}"
AutoCloseWindow true
ShowInstDetails nevershow
ShowUninstDetails nevershow
VIProductVersion "${VERSION}.0"
VIAddVersionKey ProductName "${NAME}"
VIAddVersionKey FileDescription "${NAME} installer"
VIAddVersionKey FileVersion "${VERSION}"
VIAddVersionKey ProductVersion "${VERSION}"
VIAddVersionKey LegalCopyright "${NAME} contributors"
!define UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\${NAME}"

Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

!macro CloseApp
  ; A running copy keeps its files locked, and so do the Claude Code and the microphone process it started. Only programs
  ; from this folder are closed. This asks Windows (CIM) where they are, because this installer is a 32-bit program, and
  ; the PowerShell it gets can't see that for 64-bit programs by itself. The folder goes in a variable, since it may
  ; hold an apostrophe.
  System::Call 'kernel32::SetEnvironmentVariable(t "CKY_DIR", t "$INSTDIR\")'
  nsExec::Exec `powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $$_.ExecutablePath -and $$_.ExecutablePath.StartsWith($$env:CKY_DIR, 'OrdinalIgnoreCase') -and $$_.Name -notlike 'Uninstall*' } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }"`
  Pop $0
  ; Windows lets go of the files a moment later. If it never does, nothing else is touched.
  StrCpy $1 0
  ${DoWhile} ${FileExists} "$INSTDIR\${NAME}.exe"
    Delete "$INSTDIR\${NAME}.exe"
    IntOp $1 $1 + 1
    ${If} $1 > 20
      MessageBox MB_ICONSTOP "${NAME} is still open. Close it, then try again." /SD IDOK
      SetErrorLevel 2
      Quit
    ${EndIf}
    Sleep 500
  ${Loop}
!macroend

!macro RemoveProgram
  ; Only what the installer put there, in case someone chose a folder that holds other things.
  RMDir /r "$INSTDIR\Lib"
  RMDir /r "$INSTDIR\DLLs"
  RMDir /r "$INSTDIR\site"
  Delete "$INSTDIR\*.dll"
  Delete "$INSTDIR\python312._pth"
  Delete "$INSTDIR\LICENSE*.txt"
  Delete "$INSTDIR\${NAME}.exe"
!macroend

Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "${NAME} needs 64-bit Windows 10 or 11." /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

Section
  ${If} ${FileExists} "$INSTDIR\${NAME}.exe"
    !insertmacro CloseApp
    ; Everything the app keeps is in %APPDATA%\${NAME}, so the old program folder can go.
    !insertmacro RemoveProgram
  ${EndIf}
  SetOutPath "$INSTDIR"
  File /r "${SOURCE}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall ${NAME}.exe"
  CreateShortcut "$SMPROGRAMS\${NAME}.lnk" "$INSTDIR\${NAME}.exe"
  CreateShortcut "$DESKTOP\${NAME}.lnk" "$INSTDIR\${NAME}.exe"
  ; For people who use their own Claude Code, see addon/README.md.
  CreateShortcut "$SMPROGRAMS\${NAME} with Claude Code.lnk" "$INSTDIR\${NAME}.exe" "-m cky.addon --start"
  WriteRegStr HKCU "${UNINSTALL}" DisplayName "${NAME}"
  WriteRegStr HKCU "${UNINSTALL}" DisplayVersion "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL}" DisplayIcon "$INSTDIR\${NAME}.exe"
  WriteRegStr HKCU "${UNINSTALL}" InstallLocation "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL}" UninstallString '"$INSTDIR\Uninstall ${NAME}.exe"'
  WriteRegStr HKCU "${UNINSTALL}" QuietUninstallString '"$INSTDIR\Uninstall ${NAME}.exe" /S'
  WriteRegDWORD HKCU "${UNINSTALL}" EstimatedSize ${SIZE_KB}
  WriteRegDWORD HKCU "${UNINSTALL}" NoModify 1
  WriteRegDWORD HKCU "${UNINSTALL}" NoRepair 1
SectionEnd

Function .onInstSuccess
  ${IfNot} ${Silent}
    Exec '"$INSTDIR\${NAME}.exe"'
  ${EndIf}
FunctionEnd

Section Uninstall
  !insertmacro CloseApp
  !insertmacro RemoveProgram
  Delete "$INSTDIR\Uninstall ${NAME}.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${NAME}.lnk"
  Delete "$DESKTOP\${NAME}.lnk"
  Delete "$SMPROGRAMS\${NAME} with Claude Code.lnk"
  DeleteRegKey HKCU "${UNINSTALL}"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "${NAME}"
  ; Settings and the saved API key stay in %APPDATA%\${NAME} unless the person agrees to delete them.
  MessageBox MB_YESNO|MB_ICONQUESTION "Also delete your ${NAME} settings and saved API key?" /SD IDNO IDNO keep
  RMDir /r "$APPDATA\${NAME}"
  keep:
SectionEnd
