import os
import shutil
import subprocess
import sys
from pathlib import Path
from version import VERSION

root=Path(__file__).resolve().parent
os.chdir(root)
if sys.platform=='win32':
    compiler=Path(r'C:\Program Files (x86)\Inno Setup 6\ISCC.exe')
    subprocess.run([str(compiler),'packaging/windows.iss'],check=True)
    shutil.copy2('dist-installers/BannerCut-windows-x64.exe','BannerCut-windows-x64.exe')
elif sys.platform=='darwin':
    stage=root/'dist-dmg'
    stage.mkdir(exist_ok=True)
    shutil.copytree('dist/BannerCut.app',stage/'BannerCut.app',symlinks=True,dirs_exist_ok=True)
    (stage/'Applications').symlink_to('/Applications',target_is_directory=True)
    subprocess.run(['hdiutil','create','-volname','BannerCut','-srcfolder',str(stage),'-ov','-format','UDZO','BannerCut-macos-arm64.dmg'],check=True)
else:
    stage=root/'dist-deb'
    application=stage/'opt/BannerCut'
    shutil.copytree('dist/BannerCut',application,symlinks=True,dirs_exist_ok=True)
    metadata=stage/'DEBIAN';metadata.mkdir(exist_ok=True)
    (metadata/'control').write_text(f'Package: bannercut\nVersion: {VERSION}\nArchitecture: amd64\nMaintainer: StalKeks\nDepends: libgl1, libegl1, libxkbcommon0, libx11-6, libfontconfig1, xdg-utils\nDescription: BannerCut desktop video studio\n')
    icons=stage/'usr/share/icons/hicolor/256x256/apps';icons.mkdir(parents=True,exist_ok=True)
    shutil.copy2('assets/BannerCut.png',icons/'bannercut.png')
    desktop=stage/'usr/share/applications';desktop.mkdir(parents=True,exist_ok=True)
    (desktop/'bannercut.desktop').write_text('[Desktop Entry]\nType=Application\nName=BannerCut\nIcon=bannercut\nExec=/opt/BannerCut/BannerCut\nTerminal=false\nCategories=AudioVideo;Video;\n')
    subprocess.run(['dpkg-deb','-Zgzip','-z3','--build','--root-owner-group',str(stage),'BannerCut-linux-x64.deb'],check=True)
