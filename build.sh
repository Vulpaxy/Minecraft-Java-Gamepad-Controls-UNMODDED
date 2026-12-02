#!/bin/sh
# Builds the mapper on macOS (an .app in dist/) or Linux (a single binary
# in dist/). PyInstaller can't cross-compile, so run this on the target OS.
set -e
cd "$(dirname "$0")"
python3 -m pip install -r requirements.txt pyinstaller
COMMON="--noconfirm --clean --name MC-Controller-Mapper --add-data assets/icon.ico:. --exclude-module numpy"
if [ "$(uname)" = "Darwin" ]; then
  python3 -m PyInstaller $COMMON --windowed --icon assets/icon.png \
    --osx-bundle-identifier com.vulpaxy.mccontrollermapper "MC Controller Mapper.pyw"
  echo "Built: dist/MC-Controller-Mapper.app"
else
  python3 -m PyInstaller $COMMON --onefile --windowed \
    --hidden-import pystray._xorg --hidden-import Xlib.ext.xtest "MC Controller Mapper.pyw"
  echo "Built: dist/MC-Controller-Mapper"
fi
