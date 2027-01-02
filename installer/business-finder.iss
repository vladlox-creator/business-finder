; Makes one file that installs the program: iscc /DVersion=1.4 installer\business-finder.iss
; It needs the folder dist\BusinessFinder, which PyInstaller makes

#ifndef Version
  #error Say the version: /DVersion=1.4
#endif

[Setup]
; Never change this id: with it, a newer installer replaces the old version
AppId={{8C1F4A52-6E0B-4D0E-9B57-3D2A7C90B1E4}
AppName=Business Finder
AppVersion={#Version}
AppPublisher=Vladislav Nikitin
AppPublisherURL=https://github.com/vladlox-creator/business-finder
AppSupportURL=https://github.com/vladlox-creator/business-finder/issues
; Only for this user, so Windows asks for no administrator
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Business Finder
DisableDirPage=yes
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
SetupIconFile=..\business_finder\static\icon.ico
UninstallDisplayIcon={app}\BusinessFinder.exe
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
Compression=lzma2
SolidCompression=yes
OutputDir=..\dist
OutputBaseFilename=BusinessFinder-Setup-{#Version}

[InstallDelete]
; Parts of an older version must not stay
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\BusinessFinder\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Tasks]
Name: desktop; Description: "Put an icon on the desktop"

[Icons]
Name: "{autoprograms}\Business Finder"; Filename: "{app}\BusinessFinder.exe"; AppUserModelID: "vladlox-creator.business-finder"
Name: "{autodesktop}\Business Finder"; Filename: "{app}\BusinessFinder.exe"; AppUserModelID: "vladlox-creator.business-finder"; Tasks: desktop

[Run]
Filename: "{app}\BusinessFinder.exe"; Description: "Start Business Finder"; Flags: nowait postinstall skipifsilent

; The lists and notes are in the folder Business Finder of the user. They stay after uninstalling
