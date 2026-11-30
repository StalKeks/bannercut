[Setup]
AppId=BannerCut
AppName=BannerCut
AppVersion=0.8.1
DefaultDirName={localappdata}\Programs\BannerCut
DefaultGroupName=BannerCut
PrivilegesRequired=lowest
OutputDir=..\dist-installers
OutputBaseFilename=BannerCut-windows-x64
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\BannerCut.exe
WizardStyle=modern
SetupIconFile=..\assets\BannerCut.ico
[Files]
Source: "..\dist\BannerCut\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\BannerCut"; Filename: "{app}\BannerCut.exe"
Name: "{userdesktop}\BannerCut"; Filename: "{app}\BannerCut.exe"
[Run]
Filename: "{app}\BannerCut.exe"; Description: "Launch BannerCut"; Flags: nowait postinstall skipifsilent
