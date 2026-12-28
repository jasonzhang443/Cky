# Other people's work

Cky's own code is under the [MIT license](LICENSE).

## In this repository

- `cky/models/PP-OCRv6_rec_tiny.onnx`, a text recognition model from PaddleOCR, as distributed by RapidOCR. Apache License 2.0. The license and notice are in [cky/models](cky/models).

## Downloaded when you first start the app

These are not in this repository. Each has its own license.

| Part | License |
| --- | --- |
| Claude Agent SDK, which brings the Claude Code program | SDK: MIT. Claude Code: [Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance) |
| PySide6 (Qt) | LGPL 3.0 |
| pynput | LGPL 3.0 |
| faster-whisper, CTranslate2, ONNX Runtime, mss, sounddevice, comtypes, PyObjC | MIT |
| Whisper speech models | MIT |
| RapidOCR and its models, OpenCV | Apache 2.0 |
| NumPy | BSD 3-Clause and others |

They bring further packages of their own. The full list is in `requirements-windows.txt` and `requirements-mac.txt`.

## Ideas

[Opensky](https://github.com/saadkamal/opensky) (MIT) inspired how the app shares the pointer with the person. No code was copied from it.

## Videos

The voice is synthetic: [Piper](https://github.com/rhasspy/piper) with its LJSpeech voice, whose training recordings are in the public domain.

The photo of Earth over the Moon in `demo/site` was taken by the crew of Apollo 8 (NASA, AS08-14-2383). NASA does not endorse Cky.
