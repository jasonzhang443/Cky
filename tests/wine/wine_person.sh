#!/bin/bash
# A person's mouse and keys (sent with xdotool) against the Windows version: bash tests/wine/wine_person.sh
# Uses a Wine desktop window, because otherwise Wine does not pass such input on.
W=${WIN_DIR:-/home/user/win}; D=$(cd "$(dirname "$0")" && pwd); log=$W/person.log; rm -f "$log"
bash "$D/wine.sh" -c "print('Wine is ready')"
export DISPLAY=:9 PATH=$W/hq/opt/wine-stable/bin:$PATH WINEPREFIX=$W/prefix WINEDEBUG=-all PERSON_LOG="Z:$log"
wine explorer /desktop=t,1900x1000 "Z:$W/py/python.exe" "Z:$D/wine_person.py" >/dev/null 2>&1 &
until_line() { for _ in $(seq 100); do grep -q "$1" "$log" 2>/dev/null && return; sleep 0.2; done; }
until_line "now mouse"; for x in 300 360 420 480; do xdotool mousemove $x 400; sleep 0.05; done
until_line "now escape"; xdotool key --delay 60 Escape Escape
until_line "now hotkey"; xdotool key ctrl+alt+space
wait
cat "$log"
