"""Draws docs/media/banner.svg, the moving picture at the top of the README. Run: python demo/banner.py OUT.svg

Letters are turned into shapes, so that it looks the same everywhere. Needs fontTools and the Inter font.
"""
import sys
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
SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 440" role="img" aria-label="Cky. Talk to your computer. Cky does the clicking.">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2a1d6b"/><stop offset=".55" stop-color="#7a46e6"/><stop offset="1" stop-color="#ff9464"/></linearGradient>
<filter id="s" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="14" stdDeviation="18" flood-color="#160a45" flood-opacity=".35"/></filter></defs>
<style>
.dot{{animation:go 7s infinite}}.tap{{animation:tap 7s infinite;transform-origin:0 0}}.said{{animation:said 7s infinite}}.on{{animation:on 7s infinite}}.bar{{animation:talk .9s ease-in-out infinite alternate;transform-origin:center;transform-box:fill-box}}
@keyframes go{{0%,34%{{transform:translate(800px,330px);animation-timing-function:cubic-bezier(.5,0,.15,1)}}48%,82%{{transform:translate(1100px,268px);animation-timing-function:cubic-bezier(.5,0,.15,1)}}96%,100%{{transform:translate(800px,330px)}}}}
@keyframes tap{{0%,48%{{transform:scale(.3);opacity:0}}50%{{opacity:.8}}58%,100%{{transform:scale(2);opacity:0}}}}
@keyframes said{{0%,8%{{opacity:0}}16%,88%{{opacity:1}}96%,100%{{opacity:0}}}}
@keyframes on{{0%,49%{{opacity:0}}52%,90%{{opacity:1}}96%,100%{{opacity:0}}}}
@keyframes talk{{from{{transform:scaleY(.35)}}to{{transform:scaleY(1)}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.dot{{transform:translate(1100px,268px)}}.tap{{opacity:0}}}}
</style>
<rect width="1280" height="440" rx="28" fill="url(#g)"/>
{words("Cky", 84, 196, 132, "InterDisplay-Bold", "#fff")}
{words("Talk to your computer.", 88, 272, 40, "InterDisplay-SemiBold", "#fff")}
{words("Cky does the clicking.", 88, 324, 40, "InterDisplay-SemiBold", "#fff", 'opacity=".8"')}
<g filter="url(#s)"><rect x="716" y="70" width="480" height="300" rx="24" fill="#fff"/></g>
<rect x="744" y="98" width="424" height="72" rx="36" fill="#f3efff"/>
<g fill="#7a46e6">{"".join(f'<rect class="bar" style="animation-delay:-{d}s" x="{770 + i * 11}" y="{134 - h / 2}" width="6" height="{h}" rx="3"/>' for i, (h, d) in enumerate([(16, .1), (32, .5), (22, .8), (36, .3), (18, .6)]))}</g>
<g class="said">{words("“Click Saturday”", 842, 143, 26, "Inter-SemiBold", "#1b1830")}</g>
{words("Pick a day", 750, 218, 22, "Inter-SemiBold", "#68638a")}
<g fill="#fff" stroke="#d5cfe8" stroke-width="2"><rect x="748" y="238" width="196" height="60" rx="16"/><rect x="968" y="238" width="196" height="60" rx="16"/></g>
<rect class="on" x="968" y="238" width="196" height="60" rx="16" fill="#e6dcff" stroke="#7a46e6" stroke-width="2.5"/>
{words("Friday", 812, 276, 23, "Inter-SemiBold", "#1b1830")}{words("Saturday", 1016, 276, 23, "Inter-SemiBold", "#1b1830")}
<g class="dot"><circle class="tap" r="24" fill="none" stroke="#f5713a" stroke-width="3"/>{DOT}</g>
</svg>
"""
if __name__ == "__main__":
    Path(sys.argv[1]).write_text(SVG)
