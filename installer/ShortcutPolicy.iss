{ Only the two reserved HapticBridge link names are eligible. Never follow a
  .lnk reparse point or overwrite a link with an unrelated target. Preserve custom link arguments and other properties. }
function ShortcutFileAttributes(FileName: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function ShortcutOccupied(FileName: String): Boolean;
var Attr: LongWord; ErrorCode: Integer;
begin
  Attr := ShortcutFileAttributes(FileName);
  ErrorCode := DLLGetLastError;
  { Only "file/path not found" is safely unoccupied. Access failures and
    other errors must not turn an existing entry into an overwrite. }
  Result := (Attr <> $FFFFFFFF) or ((ErrorCode <> 2) and (ErrorCode <> 3));
end;

function MergedDesktopShortcutOccupied(UserDesktop, CommonDesktop, BaseName: String): Boolean;
begin
  Result := ShortcutOccupied(AddBackslash(UserDesktop) + BaseName + '.lnk') or
    ShortcutOccupied(AddBackslash(CommonDesktop) + BaseName + '.lnk');
end;
function IsHapticBridgeShortcut(FileName, InstalledExecutable: String): Boolean;
var Attr: LongWord; Shell, Link: Variant; Target: String;
begin
  Result := False;
  Attr := ShortcutFileAttributes(FileName);
  if (Attr = $FFFFFFFF) or ((Attr and $410) <> 0) or (InstalledExecutable = '') then exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    Link := Shell.CreateShortcut(FileName);
    Target := Shell.ExpandEnvironmentStrings(Link.TargetPath);
    if Target = '' then exit;
    Result := CompareText(ExpandFileName(Target), ExpandFileName(InstalledExecutable)) = 0;
  except
    Log('Could not inspect desktop shortcut: ' + FileName);
  end;
end;

function FindFreeShortcutName(Primary, Alternate: String; PrimaryOccupied, AlternateOccupied: Boolean): String;
begin
  Result := '';
  if not PrimaryOccupied then Result := Primary
  else if not AlternateOccupied then Result := Alternate;
end;

function ShouldOfferUpgradeShortcut(Upgrade, ExistingLink: Boolean; FreeName: String): Boolean;
begin
  Result := Upgrade and not ExistingLink and (FreeName <> '');
end;

function ShouldCreateUpgradeShortcut(Upgrade, Approved, ExistingLink, NameOccupied: Boolean): Boolean;
begin
  Result := Upgrade and Approved and not ExistingLink and not NameOccupied;
end;

function RefreshHapticBridgeShortcut(FileName, InstalledExecutable: String): Boolean;
var Shell, Link: Variant;
begin
  Result := False;
  if not IsHapticBridgeShortcut(FileName, InstalledExecutable) then exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    Link := Shell.CreateShortcut(FileName);
    Link.TargetPath := InstalledExecutable;
    Link.IconLocation := InstalledExecutable + ',0';
    if not IsHapticBridgeShortcut(FileName, InstalledExecutable) then exit;
    Link.Save;
    Result := IsHapticBridgeShortcut(FileName, InstalledExecutable);
  except
    Log('Could not refresh the existing desktop shortcut: ' + FileName);
  end;
end;
