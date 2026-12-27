#!/bin/bash
# Starts the virtual desktop the tests need on Linux: source tests/desktop.sh
export DISPLAY=:9
pgrep -x Xvfb >/dev/null || { rm -f /tmp/.X9-lock; setsid Xvfb :9 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 2; }
pgrep -x openbox >/dev/null || { setsid openbox >/dev/null 2>&1 & sleep 1; }
