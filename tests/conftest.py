import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))


def font_file() -> str:
    """A plain font that this system has."""
    from pathlib import Path
    return next(f for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
                            "C:/Windows/Fonts/arial.ttf") if Path(f).exists())
