# Contributing

Reports from real Windows PCs and Macs help most. Run the self-test (see the README) and open an issue with `check-report.txt`.

## Where things are

| Folder | What is in it |
| --- | --- |
| `cky/` | The app |
| `tests/` | Tests. `tests/wine/` runs the Windows version under Wine |
| `benchmarks/` | Measurements of speed and reading |
| `demo/` | Records the videos: `python demo/record.py voice out.mp4`, on the pages in `demo/site`. Draws the banner and the pictures of the pointers and the setup guide too |
| `packaging/` | Builds the Mac app and the Windows installer |
| `docs/` | How it works, and the videos |

## Run the tests

On Linux, with `xvfb`, `openbox`, `xdotool`, `espeak-ng`, `libportaudio2` and `libegl1` installed:

```bash
uv venv --python 3.12 .venv
grep -v pyobjc requirements.in | uv pip install --python .venv/bin/python -r - pytest pillow
source tests/desktop.sh
.venv/bin/python -m pytest -q tests
```

The tests use a stand-in for Claude, so they need no key and cost nothing. The speech tests download a model the first time.

## Rules that must hold

- Pictures of the screen go to the model only during a request, only after the person agreed, and never with a place for passwords that Cky can find. Nothing on the screen is saved.
- Stopping always works: Escape twice, "stop" and the Stop button.
- Anything that sends, buys, deletes for good or installs needs the person's approval first.
- Say what you measured, on what, and what you did not test.
