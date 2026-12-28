"""Draws docs/media/banner.png, the picture at the top of the README. Run: python demo/banner.py OUT.png

Needs fontTools, the Inter font and Google Chrome.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

FONTS = Path("/usr/share/fonts/opentype/inter")


def words(text: str, x: float, y: float, size: float, font: str, fill: str, more: str = "") -> str:
    face = TTFont(FONTS / f"{font}.otf")
    glyphs, names, scale = face.getGlyphSet(), face.getBestCmap(), size / face["head"].unitsPerEm
    pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    tight = -0.02 if size > 60 else -0.01
    for letter in text:
        name = names[ord(letter)]
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
        x += glyphs[name].width * scale + size * tight
    return f'<path fill="{fill}" {more} d="{pen.getCommands()}"/>'


DOT = '<circle r="30" fill="#8f3ff0" opacity=".25"/><circle r="17" fill="#8f3ff0"/><circle r="12" fill="#f5713a"/>'
SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 440" width="1280" height="440" role="img" aria-label="Cky. Talk to your computer. Cky does the clicking.">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2a1d6b"/><stop offset=".55" stop-color="#7a46e6"/><stop offset="1" stop-color="#ff9464"/></linearGradient>
<filter id="s" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="14" stdDeviation="18" flood-color="#160a45" flood-opacity=".35"/></filter></defs>
<rect width="1280" height="440" rx="28" fill="url(#g)"/>
{words("Cky", 84, 196, 132, "InterDisplay-Bold", "#fff")}
{words("Talk to your computer.", 88, 272, 40, "InterDisplay-SemiBold", "#fff")}
{words("Cky does the clicking.", 88, 324, 40, "InterDisplay-SemiBold", "#fff", 'opacity=".8"')}
<g filter="url(#s)"><rect x="716" y="70" width="480" height="300" rx="24" fill="#fff"/></g>
<rect x="744" y="98" width="424" height="72" rx="36" fill="#f3efff"/>
<g fill="#7a46e6">{"".join(f'<rect x="{770 + i * 11}" y="{134 - h / 2}" width="6" height="{h}" rx="3"/>' for i, h in enumerate((16, 32, 22, 36, 18)))}</g>
<g>{words("“Click Saturday”", 842, 143, 26, "Inter-SemiBold", "#1b1830")}</g>
{words("Pick a day", 750, 218, 22, "Inter-SemiBold", "#68638a")}
<g fill="#fff" stroke="#d5cfe8" stroke-width="2"><rect x="748" y="238" width="196" height="60" rx="16"/><rect x="968" y="238" width="196" height="60" rx="16"/></g>
<rect x="968" y="238" width="196" height="60" rx="16" fill="#e6dcff" stroke="#7a46e6" stroke-width="2.5"/>
{words("Friday", 812, 276, 23, "Inter-SemiBold", "#1b1830")}{words("Saturday", 1016, 276, 23, "Inter-SemiBold", "#1b1830")}
<g transform="translate(1122 292)"><circle r="42" fill="none" stroke="#f5713a" stroke-width="3" opacity=".55"/>{DOT}</g>
</svg>
"""
if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder) / "banner.html"
        page.write_text(f"<body style='margin:0'>{SVG}")
        subprocess.run(["google-chrome", "--headless", "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=1.25", "--window-size=1280,440",
                        "--default-background-color=00000000", f"--screenshot={Path(sys.argv[1]).resolve()}", page.as_uri()], check=True, capture_output=True)
