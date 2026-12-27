import numpy as np
from PIL import Image, ImageDraw, ImageFont

from conftest import font_file
from cky.eye import text_lines


def boxes(size, lines, gap):
    img = Image.new("L", (1000, 700), 255)
    font = ImageFont.load_default(size)
    for i in range(lines):
        ImageDraw.Draw(img).text((40, 40 + i * gap), "Several plain words on this line", fill=20, font=font)
    return text_lines(np.array(img))


def test_a_dense_paragraph_stays_separate_lines():
    assert len(boxes(14, 12, 17)) == 12


def test_a_heading_is_one_box():
    found = boxes(44, 1, 0)
    assert len(found) == 1 and found[0][2] > 500


def test_a_corrected_line_keeps_its_number_and_is_reported():
    from cky.eye import Item, Scene
    s = Scene()
    s.update(texts=[Item("text", "Total 1.284", 50, 50, 60, 12), Item("text", "Pay now", 50, 90, 60, 12)] +
                   [Item("text", f"line {n}", 50, 100 + 20 * n, 60, 12) for n in range(5)])
    before, number = s.items, s.matches("Total 1.284")[0].id
    s.update(corrected={"Total 1.284": "Total 1,284"}, texts=[
        Item("text", "Total 1,284", 50, 50, 60, 12), *before[1:]])
    assert s.matches("Total 1,284")[0].id == number
    assert "Total 1,284" in s.changes(before, "") and "Pay now" not in s.changes(before, "")


def test_many_lines_are_read_quickly_then_checked():
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    from cky.eye import Reader
    font = ImageFont.truetype(font_file(), 14)
    lines = ["Total 1,284.50", "Meeting notes", "Reply to all", "Search settings", "Sign out", "Order 7731 shipped"]
    crops = []
    for text in lines:
        img = Image.new("RGB", (round(font.getlength(text)) + 8, 22), "white")
        ImageDraw.Draw(img).text((4, 2), text, font=font, fill="black")
        crops.append(np.ascontiguousarray(np.array(img)[:, :, ::-1]))
    r = Reader()
    assert r.read(crops) == lines
    doubt = [c for c in crops if r.in_doubt(c)]
    r.check(doubt)
    assert not r.doubtful and r.read(crops) == lines
