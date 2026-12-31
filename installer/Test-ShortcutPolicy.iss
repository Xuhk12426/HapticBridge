; Build and run only as an isolated test; never install anything.
[Setup]
AppName=HapticBridge shortcut policy tests
AppVersion=1.0
DefaultDirName={tmp}\HapticBridgeShortcutTests
CreateAppDir=no
Uninstallable=no
PrivilegesRequired=lowest
OutputBaseFilename=ShortcutPolicyTests
SetupLogging=yes
[Code]
#include "ShortcutPolicy.iss"

procedure CheckTrue(Value: Boolean; LabelText: String);
begin
  if not Value then RaiseException('Shortcut policy assertion failed: ' + LabelText);
  Log('PASS ' + LabelText);
end;

procedure MakeFixtureShortcut(Name, Target, Args, WorkingDir, Description: String);
var Shell, Link: Variant;
begin
  Shell := CreateOleObject('WScript.Shell');
  Link := Shell.CreateShortcut(Name);
  Link.TargetPath := Target;
  Link.Arguments := Args;
  Link.WorkingDirectory := WorkingDir;
  Link.Description := Description;
  Link.Save;
end;

function InitializeSetup: Boolean;
var Base, Desktop, Common, Exe, OtherExe, UserLink, CommonLink, Alternate: String; Shell, Link: Variant;
begin
  Result := False;
  Base := ExpandConstant('{tmp}\HapticBridgeShortcutTests');
  Desktop := Base + '\OneDrive Desktop';
  Common := Base + '\Common Desktop';
  if not ForceDirectories(Desktop) or not ForceDirectories(Common) then RaiseException('Cannot create fixtures');
  Exe := Base + '\HapticBridge.exe';
  OtherExe := Base + '\Unrelated.exe';
  if not SaveStringToFile(Exe, 'fixture: never execute', False) or
     not SaveStringToFile(OtherExe, 'fixture: never execute', False) then RaiseException('Cannot create targets');
  UserLink := Desktop + '\HapticBridge.lnk';
  CommonLink := Common + '\HapticBridge.lnk';
  Alternate := Desktop + '\HapticBridge (App)';

  CheckTrue(not ShouldOfferUpgradeShortcut(False, False, UserLink), 'fresh install uses separate existing task');
  CheckTrue(not ShouldOfferUpgradeShortcut(False, False, UserLink), 'repair or refused downgrade does not offer update task');
  CheckTrue(ShouldOfferUpgradeShortcut(True, False, UserLink), 'real upgrade without shortcut offers unchecked choice');
  CheckTrue(not ShouldCreateUpgradeShortcut(True, False, False, False), 'declined upgrade leaves desktop alone');
  CheckTrue(ShouldCreateUpgradeShortcut(True, True, False, False), 'accepted missing upgrade creates shortcut');
  CheckTrue(not ShouldCreateUpgradeShortcut(False, True, False, False), 'repair does not create shortcut');
  CheckTrue(not ShouldCreateUpgradeShortcut(True, True, True, False), 'no duplicate when existing link appears');
  CheckTrue(not ShouldCreateUpgradeShortcut(True, True, False, True), 'recheck prevents overwrite');

  CheckTrue(not ShortcutOccupied(UserLink), 'absent link is unoccupied');
  CheckTrue(not MergedDesktopShortcutOccupied(Desktop, Common, 'HapticBridge'), 'absent merged desktop name is free');
  MakeFixtureShortcut(CommonLink, OtherExe, '', Common, 'unrelated common shortcut');
  CheckTrue(MergedDesktopShortcutOccupied(Desktop, Common, 'HapticBridge'), 'common unrelated link occupies merged desktop name');
  CheckTrue(FindFreeShortcutName(Desktop + '\HapticBridge', Alternate,
    MergedDesktopShortcutOccupied(Desktop, Common, 'HapticBridge'),
    MergedDesktopShortcutOccupied(Desktop, Common, 'HapticBridge (App)')) = Alternate, 'common collision chooses alternate');
  CheckTrue(not ShouldCreateUpgradeShortcut(True, True, False,
    MergedDesktopShortcutOccupied(Desktop, Common, 'HapticBridge')), 'common collision recheck blocks creation');
  MakeFixtureShortcut(Common + '\HapticBridge (App).lnk', OtherExe, '', Common, 'another unrelated common shortcut');
  CheckTrue(FindFreeShortcutName(Desktop + '\HapticBridge', Alternate,
    MergedDesktopShortcutOccupied(Desktop, Common, 'HapticBridge'),
    MergedDesktopShortcutOccupied(Desktop, Common, 'HapticBridge (App)')) = '', 'both common names occupied: skip creation');
  CheckTrue(IsHapticBridgeShortcut(CommonLink, OtherExe), 'common unrelated target preserved');
  DeleteFile(Common + '\HapticBridge (App).lnk');
  MakeFixtureShortcut(UserLink, OtherExe, '', Desktop, 'unrelated');
  CheckTrue(not IsHapticBridgeShortcut(UserLink, Exe), 'same-name unrelated link is not recognized');
  CheckTrue(ShortcutOccupied(UserLink), 'same-name collision is occupied');
  CheckTrue(FindFreeShortcutName(Desktop + '\HapticBridge', Alternate, True, False) = Alternate, 'collision chooses distinct free name');
  CheckTrue(FindFreeShortcutName(Desktop + '\HapticBridge', Alternate, True, True) = '', 'both occupied: never overwrite');
  CheckTrue(not RefreshHapticBridgeShortcut(UserLink, Exe), 'unrelated shortcut untouched');
  CheckTrue(IsHapticBridgeShortcut(UserLink, OtherExe), 'unrelated target preserved');

  MakeFixtureShortcut(CommonLink, Exe, '--custom', Common, 'custom description');
  CheckTrue(IsHapticBridgeShortcut(CommonLink, Exe), 'existing common app shortcut with custom args recognized');
  CheckTrue(not ShouldOfferUpgradeShortcut(True, True, Alternate), 'existing app shortcut refreshes, no new shortcut');
  CheckTrue(RefreshHapticBridgeShortcut(CommonLink, Exe), 'refresh existing common fixture');
  Shell := CreateOleObject('WScript.Shell');
  Link := Shell.CreateShortcut(CommonLink);
  CheckTrue(Link.Arguments = '--custom', 'preserve custom args');
  CheckTrue(Link.Description = 'custom description', 'preserve description');
  CheckTrue(CompareText(Link.WorkingDirectory, Common) = 0, 'preserve working directory');
  CheckTrue(RefreshHapticBridgeShortcut(CommonLink, Exe), 'idempotent refresh');

  MakeFixtureShortcut(Alternate + '.lnk', Exe, '', Desktop, 'redirected desktop fixture');
  CheckTrue(IsHapticBridgeShortcut(Alternate + '.lnk', Exe), 'redirected desktop path recognized');
  CheckTrue(RefreshHapticBridgeShortcut(Alternate + '.lnk', Exe), 'redirected desktop link refreshed');
  CheckTrue(not IsHapticBridgeShortcut(Desktop + '\Missing.lnk', Exe), 'missing link not recognized');
  Log('HapticBridge shortcut policy tests passed. No installation requested.');
end;
