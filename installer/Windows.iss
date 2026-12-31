#ifndef Payload
#error Supply the clean win-x64 publish folder
#endif
[Setup]
AppId=HapticBridge.PerUser
AppName=HapticBridge
AppPublisher=HapticBridge
AppVersion=2.6.5-alpha.4
VersionInfoVersion=2.6.5.4
DefaultDirName={localappdata}\Programs\HapticBridge
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.22000
WizardStyle=modern dynamic
SetupIconFile=..\src\HapticBridge.UI\Assets\RazerDualSenseInstaller.ico
UninstallDisplayIcon={app}\HapticBridge.exe
OutputBaseFilename=HapticBridge-2.6.5-alpha.4-Setup-x64
CloseApplications=yes
RestartApplications=no
DisableWelcomePage=yes
UsePreviousTasks=no
SetupLogging=yes
AllowUNCPath=no
[Tasks]
Name: desktop; Description: "Create a desktop shortcut"; Flags: unchecked; Check: OfferShortcut
Name: desktopupgrade; Description: "A HapticBridge desktop shortcut was not detected. Create one?"; Flags: unchecked; Check: OfferUpgradeDesktopShortcut
[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
[Icons]
Name: "{userprograms}\HapticBridge"; Filename: "{app}\HapticBridge.exe"
Name: "{userdesktop}\HapticBridge"; Filename: "{app}\HapticBridge.exe"; WorkingDir: "{app}"; IconFilename: "{app}\HapticBridge.exe"; Tasks: desktop; Check: OfferShortcut
Name: "{userdesktop}\HapticBridge"; Filename: "{app}\HapticBridge.exe"; WorkingDir: "{app}"; IconFilename: "{app}\HapticBridge.exe"; Tasks: desktopupgrade; Check: CreateUpgradePrimaryShortcut
Name: "{userdesktop}\HapticBridge (App)"; Filename: "{app}\HapticBridge.exe"; WorkingDir: "{app}"; IconFilename: "{app}\HapticBridge.exe"; Tasks: desktopupgrade; Check: CreateUpgradeAlternateShortcut
[Run]
Filename: "{app}\HapticBridge.exe"; Description: "Launch HapticBridge"; Flags: postinstall skipifsilent nowait; Check: LaunchReady
[Code]
const
  UserKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\HapticBridge.PerUser_is1';
  MachineKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\HapticBridge.Desktop_is1';
var
  InstalledDir, InstalledVersion, Operation: String;
  Download: TDownloadWizardPage;
  Ready, Reboot, IsUpgrade: Boolean;
  UpgradeShortcutBase: String;

#include "ShortcutPolicy.iss"

function InitializeSetup: Boolean;
begin
  Result := not IsAdmin and not WizardSilent;
  if not Result then MsgBox('Start Setup normally from your Windows account. Only vendor installers need elevation.', mbError, MB_OK);
end;

function DetectInstall: String;
var BinaryVersion, Candidate: Int64;
begin
  Result := '';
  Operation := 'Install HapticBridge 2.6.5-alpha.4';
  InstalledDir := '';
  IsUpgrade := False;
  if not RegKeyExists(HKCU, UserKey) then begin
    if RegKeyExists(HKLM64, MachineKey) or RegKeyExists(HKLM32, MachineKey) or
       FileExists(ExpandConstant('{commonpf64}\HapticBridge\HapticBridge.exe')) then
      Result := 'An older machine-wide installation was found. Review Windows Installed apps before switching to per-user Setup. No files have been changed.';
    exit;
  end;
  if not RegQueryStringValue(HKCU, UserKey, 'InstallLocation', InstalledDir) or
     (InstalledDir = '') or
     not RegQueryStringValue(HKCU, UserKey, 'DisplayVersion', InstalledVersion) or
     (InstalledVersion = '') then begin
    Result := 'The installed folder or version is missing. Check HapticBridge in Windows Installed apps.';
    exit;
  end;
  InstalledDir := RemoveBackslashUnlessRoot(InstalledDir);
  if not FileExists(AddBackslash(InstalledDir) + 'HapticBridge.exe') or
     not FileExists(AddBackslash(InstalledDir) + 'unins000.dat') or
     not GetPackedVersion(AddBackslash(InstalledDir) + 'HapticBridge.dll', BinaryVersion) or
     not StrToVersion('2.6.5.4', Candidate) then
    Result := 'The registered installation is incomplete. Check ' + InstalledDir + ' before retrying.'
  else if BinaryVersion > Candidate then
    Result := 'A newer version is installed. Setup will not downgrade it.'
  else if BinaryVersion = Candidate then
    Operation := 'Repair HapticBridge 2.6.5-alpha.4'
  else begin
    IsUpgrade := True;
    Operation := 'Update HapticBridge ' + InstalledVersion + ' to 2.6.5-alpha.4';
  end;
end;

procedure InitializeWizard;
var Issue: String;

begin
  Issue := DetectInstall;
  if Issue <> '' then begin
    MsgBox(Issue, mbError, MB_OK);
    Abort;
  end;
  if InstalledDir <> '' then WizardForm.DirEdit.Text := InstalledDir;
  Download := CreateDownloadPage('Microsoft .NET 10 Desktop Runtime', 'Downloading the x64 runtime from Microsoft', nil);
end;

function OfferShortcut: Boolean;
begin
  Result := (InstalledDir = '') and
    not ShortcutOccupied(ExpandConstant('{userdesktop}\HapticBridge.lnk')) and
    not ShortcutOccupied(ExpandConstant('{commondesktop}\HapticBridge.lnk'));
end;

function FindInstalledDesktopShortcut: Boolean;
var Exe: String;
begin
  Exe := AddBackslash(InstalledDir) + 'HapticBridge.exe';
  Result := IsHapticBridgeShortcut(ExpandConstant('{userdesktop}\HapticBridge.lnk'), Exe) or
    IsHapticBridgeShortcut(ExpandConstant('{userdesktop}\HapticBridge (App).lnk'), Exe) or
    IsHapticBridgeShortcut(ExpandConstant('{commondesktop}\HapticBridge.lnk'), Exe) or
    IsHapticBridgeShortcut(ExpandConstant('{commondesktop}\HapticBridge (App).lnk'), Exe);
end;

function DesktopNameOccupied(BaseName: String): Boolean;
begin
  Result := MergedDesktopShortcutOccupied(ExpandConstant('{userdesktop}'), ExpandConstant('{commondesktop}'), BaseName);
end;

function OfferUpgradeDesktopShortcut: Boolean;
var FreeName: String;
begin
  Result := False;
  if not IsUpgrade or FindInstalledDesktopShortcut then exit;
  FreeName := FindFreeShortcutName(
    ExpandConstant('{userdesktop}\HapticBridge'), ExpandConstant('{userdesktop}\HapticBridge (App)'),
    DesktopNameOccupied('HapticBridge'),
    DesktopNameOccupied('HapticBridge (App)'));
  if UpgradeShortcutBase = '' then UpgradeShortcutBase := FreeName;
  Result := ShouldOfferUpgradeShortcut(IsUpgrade, FindInstalledDesktopShortcut, UpgradeShortcutBase) and
    not DesktopNameOccupied(ExtractFileName(UpgradeShortcutBase));
end;

function CreateUpgradeDesktopShortcut(BaseName: String): Boolean;
begin
  Result := (CompareText(UpgradeShortcutBase, ExpandConstant('{userdesktop}\') + BaseName) = 0) and
    ShouldCreateUpgradeShortcut(IsUpgrade, WizardIsTaskSelected('desktopupgrade'),
    FindInstalledDesktopShortcut, DesktopNameOccupied(BaseName));
end;

function CreateUpgradePrimaryShortcut: Boolean;
begin
  Result := CreateUpgradeDesktopShortcut('HapticBridge');
end;

function CreateUpgradeAlternateShortcut: Boolean;
begin
  Result := CreateUpgradeDesktopShortcut('HapticBridge (App)');
end;

procedure RefreshUpgradeDesktopShortcuts;
var Names: TArrayOfString; I, J: Integer; Duplicate, Failed: Boolean; Exe: String;
begin
  if not IsUpgrade then exit;
  Exe := ExpandConstant('{app}\HapticBridge.exe');
  SetArrayLength(Names, 4);
  Names[0] := ExpandConstant('{userdesktop}\HapticBridge.lnk');
  Names[1] := ExpandConstant('{userdesktop}\HapticBridge (App).lnk');
  Names[2] := ExpandConstant('{commondesktop}\HapticBridge.lnk');
  Names[3] := ExpandConstant('{commondesktop}\HapticBridge (App).lnk');
  Failed := WizardIsTaskSelected('desktopupgrade') and not FindInstalledDesktopShortcut;
  for I := 0 to GetArrayLength(Names) - 1 do begin
    Duplicate := False;
    for J := 0 to I - 1 do
      if CompareText(Names[I], Names[J]) = 0 then Duplicate := True;
    if not Duplicate and IsHapticBridgeShortcut(Names[I], Exe) then
      if not RefreshHapticBridgeShortcut(Names[I], Exe) then Failed := True;
  end;
  if Failed then
    MsgBox('Setup installed the updated app, but could not create or refresh one or more desktop shortcuts. Existing unrelated shortcuts were left unchanged. You can create a shortcut from the Start menu.', mbInformation, MB_OK);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := ((PageID = wpSelectDir) and (InstalledDir <> '')) or
    ((PageID = wpSelectTasks) and not OfferShortcut and not OfferUpgradeDesktopShortcut);
end;

procedure CurPageChanged(PageID: Integer);
begin
  if (PageID = wpReady) and (InstalledDir <> '') then begin
    WizardForm.PageNameLabel.Caption := Operation;
    WizardForm.PageDescriptionLabel.Caption := 'Close HapticBridge and end active sessions before continuing.';
    WizardForm.ReadyLabel.Caption := 'Setup will replace the application files in this folder.';
    WizardForm.ReadyMemo.Text := InstalledDir + #13#10#13#10 +
      'Settings and pairings will stay as they are.' + #13#10 +
      'Setup will refresh existing HapticBridge desktop shortcuts on update.' + #13#10 +
      'Setup will check required components and show any that need attention.';
    if IsUpgrade and not FindInstalledDesktopShortcut then begin
      if UpgradeShortcutBase = '' then WizardForm.ReadyMemo.Text := WizardForm.ReadyMemo.Text + #13#10 + 'No desktop shortcut was detected; shortcut names already in use will be left unchanged.'
      else if WizardIsTaskSelected('desktopupgrade') then WizardForm.ReadyMemo.Text := WizardForm.ReadyMemo.Text + #13#10 + 'Create a HapticBridge desktop shortcut.'
      else WizardForm.ReadyMemo.Text := WizardForm.ReadyMemo.Text + #13#10 + 'No desktop shortcut will be created.'
    end;
    if Pos('Repair', Operation) = 1 then WizardForm.NextButton.Caption := '&Repair'
    else WizardForm.NextButton.Caption := '&Update';
  end;
end;

function PowerCheck(Command: String): Boolean;
var Code: Integer;
begin
  Result := Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -NonInteractive -Command "' + Command + '"', '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

function HasStableFramework(Root, FrameworkName, RequiredFile: String): Boolean;
var Search: TFindRec; Base, VersionDir, Patch: String;
begin
  Result := False;
  Base := Root + '\shared\' + FrameworkName + '\';
  if FindFirst(Base + '10.0.*', Search) then begin
    try
      repeat
        Patch := Copy(Search.Name, 6, Length(Search.Name));
        VersionDir := Base + Search.Name + '\';
        if (Copy(Search.Name, 1, 5) = '10.0.') and (StrToIntDef(Patch, -1) >= 0) and
           (IntToStr(StrToIntDef(Patch, -1)) = Patch) and
           FileExists(VersionDir + RequiredFile) and
           FileExists(VersionDir + FrameworkName + '.deps.json') and
           FileExists(VersionDir + FrameworkName + '.runtimeconfig.json') then begin
          Result := True;
          Log('Detected ' + FrameworkName + ' ' + Search.Name);
          exit;
        end;
      until not FindNext(Search);
    finally
      FindClose(Search);
    end;
  end;
end;

function HasDesktop: Boolean;
var Root: String;
begin
  { Use the x64 installation root even when Setup inherited a 32-bit environment. }
  if not RegQueryStringValue(HKLM64, 'SOFTWARE\dotnet\Setup\InstalledVersions\x64', 'InstallLocation', Root) then
    Root := ExpandConstant('{commonpf64}\dotnet');
  Result := FileExists(Root + '\dotnet.exe') and
    HasStableFramework(Root, 'Microsoft.NETCore.App', 'coreclr.dll') and
    HasStableFramework(Root, 'Microsoft.WindowsDesktop.App', 'System.Windows.Forms.dll');
end;

function TargetIssue: String;
var Dir: String; Entry: TFindRec;
begin
  Result := DetectInstall;
  if Result <> '' then exit;
  Dir := RemoveBackslashUnlessRoot(ExpandFileName(WizardDirValue));
  if InstalledDir <> '' then begin
    if CompareText(Dir, InstalledDir) <> 0 then
      Result := 'Use the registered installation folder ' + InstalledDir + '.';
  end else if FindFirst(AddBackslash(Dir) + '*', Entry) then begin
    try
      repeat
        if (Entry.Name <> '.') and (Entry.Name <> '..') then begin
          Result := 'Choose an empty folder. Keep portable copies separate.';
          exit;
        end;
      until not FindNext(Entry);
    finally
      FindClose(Entry);
    end;
  end;
end;

function NextButtonClick(Page: Integer): Boolean;
var Issue: String;
begin
  Result := True;
  if Page = wpSelectDir then begin
    Issue := TargetIssue;
    Result := Issue = '';
    if not Result then MsgBox(Issue, mbError, MB_OK);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code: Integer; FileName, SafeName: String;
begin
  Result := TargetIssue;
  if Result <> '' then exit;
  if HasDesktop then exit;
  Result := 'Install Microsoft .NET 10 Desktop Runtime x64, then retry.';
  if MsgBox('Download and install Microsoft .NET 10 Desktop Runtime x64? Windows may ask for administrator approval.', mbConfirmation, MB_YESNO) <> IDYES then exit;
  Download.Clear;
  Download.Add('https://builds.dotnet.microsoft.com/dotnet/WindowsDesktop/10.0.10/windowsdesktop-runtime-10.0.10-win-x64.exe', 'desktop.exe', '');
  Download.Show;
  try
    try
      Download.Download;
    except
      Result := GetExceptionMessage + ' Check the connection and retry.';
      exit;
    end;
  finally
    Download.Hide;
  end;
  FileName := ExpandConstant('{tmp}\desktop.exe');
  SafeName := FileName;
  StringChangeEx(SafeName, '''', '''''', True);
  if not PowerCheck('$p=''' + SafeName + '''; $s=Get-AuthenticodeSignature -LiteralPath $p; ' +
    'if ($s.Status -eq ''Valid'' -and $s.SignerCertificate.Subject -match ''^CN=(?:\.NET|Microsoft Corporation),\s*O=Microsoft Corporation,'' -and ' +
    '(Get-FileHash -Algorithm SHA512 -LiteralPath $p).Hash -eq ''a5502261c25ba163f35bca7d50611c195e78b8797b16c5bbf2203fbdfff92c0275d36838a3200c08443d2d23a2f6a867c58093d5c239a60dd798a6596df4dc13'') {exit 0}; exit 1') then begin
    Result := 'Microsoft signature or SHA-512 verification failed. Nothing was opened. Check Windows trust and retry.';
    exit;
  end;
  if not ShellExec('open', FileName, '/install /norestart', '', SW_SHOW, ewWaitUntilTerminated, Code) or (Code <> 0) then begin
    if (Code = 3010) or (Code = 1641) then Result := 'Restart Windows and run Setup again.'
    else if (Code = 1223) or (Code = 1602) then Result := 'Runtime installation canceled. Retry when ready.'
    else Result := 'Runtime setup failed (' + IntToStr(Code) + '). Check free space and retry.';
    exit;
  end;
  if HasDesktop then Result := '';
end;

procedure CurStepChanged(Step: TSetupStep);
var Code: Integer;
begin
  if Step = ssPostInstall then begin
    RefreshUpgradeDesktopShortcuts;
    if HasDesktop and Exec(ExpandConstant('{app}\HapticBridge.exe'), '--pc-setup', ExpandConstant('{app}'), SW_SHOW, ewWaitUntilTerminated, Code) then begin
      Ready := Code = 0;
      Reboot := Code = 3010;
    end;
    if Reboot then MsgBox('Restart Windows before starting HapticBridge. Refresh PC Setup after restarting.', mbInformation, MB_OK)
    else if not Ready then MsgBox('Application files installed. Dependencies are incomplete. Reopen PC Setup to retry.', mbInformation, MB_OK);
  end;
end;

function LaunchReady: Boolean;
begin
  Result := Ready and HasDesktop;
end;
