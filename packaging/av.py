"""Stands in for PyAV, which is large. faster-whisper imports it, but uses it only to open sound files, and Cky never does that."""


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    raise RuntimeError("PyAV is left out of the installed app, so sound files can't be opened.")
