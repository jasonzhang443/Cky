"""The person's own folders and the newest download, as Windows names them."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from cky import folders  # noqa: E402

for name in ("Downloads", "Documents", "Desktop", "Pictures", "Music", "Movies", "Home"):
    print(name, folders.where(name), folders.where(name).is_dir())
place = folders.where("Downloads")
place.mkdir(exist_ok=True)
file = place / "cky test 1.zip"
file.write_text("x")
print("newest:", folders.newest(place) == file)
print(folders.carry_out({"do": "folder", "name": "Downloads", "newest": "open"}))
print(folders.carry_out({"do": "folder", "name": "Documents"}))
file.unlink()
