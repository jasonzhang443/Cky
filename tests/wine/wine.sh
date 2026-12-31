#!/bin/bash
# Runs the Windows version of the app here, under Wine: bash tests/wine/wine.sh [python arguments]
# (KMP_AFFINITY is set because Wine lacks a processor call that the speech library makes.)
# Without arguments it runs the self-test. The first run downloads about 500 MB into ~/win.
# Differences from a real PC: Wine can list controls (with a type library made here from its own headers) but not
# say which one is at a point or ask it to act, and it types a lower case accent without the accent. Qt 6.12 needs a Windows library Wine lacks, so 6.7 is used.
set -e
W=${WIN_DIR:-/home/user/win}; APP=$(cd "$(dirname "$0")/../.." && pwd); UV=$(command -v uv)
source "$APP/tests/desktop.sh"
mkdir -p "$W/py" "$W/site"; cd "$W"
if [ ! -d hq/opt ]; then
  # Ubuntu's own Wine 9 crashes at start on this machine.
  curl -sfO https://dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine/wine-stable-amd64_11.0.0.0~noble-1_amd64.deb
  curl -sfO https://dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine/wine-stable_11.0.0.0~noble-1_amd64.deb
  for f in wine-stable*.deb; do dpkg-deb -x "$f" hq; done
fi
export KMP_AFFINITY=disabled PATH=$W/hq/opt/wine-stable/bin:$PATH WINEPREFIX=$W/prefix WINEDEBUG=-all WINEARCH=win64 WINEDLLOVERRIDES="mscoree=;mshtml="
if [ ! -f py/python.exe ]; then
  curl -sfo py.zip https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip && unzip -qo py.zip -d py
fi
printf 'python312.zip\n.\n..\\site\nZ:%s\nimport site\n' "${APP//\//\\}" > py/python312._pth
echo "import site; site.addsitedir(r'Z:$W/site')" > py/sitecustomize.py
if [ ! -f uia.tlb ]; then
  curl -sfO https://dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine/wine-stable-dev_11.0.0.0~noble-1_amd64.deb
  dpkg-deb -x wine-stable-dev*.deb dev
  I=dev/opt/wine-stable/include/wine/windows; L=$W/hq/opt/wine-stable
  # comtypes cannot read lists of these objects, and the app does not use them.
  sed -E 's/SAFEARRAY *\( *(IUI|IRaw|IUnk)[A-Za-z]* *\*? *\)/SAFEARRAY(int)/g' $I/uiautomationclient.idl > $I/uia.idl
  LD_LIBRARY_PATH=$L/lib64:$L/lib $L/bin/widl -m64 -t -I$I -L$L/lib/wine/x86_64-windows -o uia.tlb $I/uia.idl
fi
cat > py/wine_uia.py <<EOF
"""Gives comtypes the type library that Wine lacks, and stands in for calls that Wine does not have."""
import comtypes.client as client
real = client.GetModule
def get_module(name):
    if name != "UIAutomationCore.dll":
        return real(name)
    module = real(r"Z:$W/uia.tlb")
    module.IUIAutomationElement.CachedHelpText = module.IUIAutomationElement.CachedAutomationId = ""
    module.IUIAutomation.CreateAndCondition = lambda self, a, b: self.CreateTrueCondition()
    return module
client.GetModule = get_module
EOF
echo "import sys; sys.platform == 'win32' and __import__('wine_uia')" >> py/sitecustomize.py
if [ ! -d site/numpy ]; then
  P="--target site --python-platform x86_64-pc-windows-msvc --python-version 3.12 --only-binary :all:"
  "$UV" pip install -q $P -r "$APP/requirements-windows.txt"
  rm -rf site/PySide6 site/shiboken6 site/*yside6*info site/shiboken6*info
  "$UV" pip install -q $P --no-deps PySide6_Essentials==6.7.3 shiboken6==6.7.3
fi
[ -d prefix ] || wineboot -i >/dev/null 2>&1
[ $# -gt 0 ] || set -- -m cky.check --no-model
wine py/python.exe "$@" 2>&1 | grep --line-buffered -v "^ALSA\|libEGL"
