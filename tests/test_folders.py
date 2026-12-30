"""The person's folders and their newest download."""
import os

import phrases
import pytest

from cky import folders


@pytest.mark.parametrize("words, name", [
    ("Open my downloads", "Downloads"), ("open the downloads folder", "Downloads"), ("Show me the Documents folder.", "Documents"), ("open downloads", "Downloads"),
    ("go to my pictures folder", "Pictures"), ("open my home folder", "Home"), ("open the trash", "Trash"), ("open the recycle bin", "Trash")])
def test_folders(words, name):
    assert phrases.run(words) == [{"do": "folder", "name": name}]


@pytest.mark.parametrize("words, how", [("Open my last download", "open"), ("open the file I just downloaded", "open"), ("open what I just downloaded", "open"),
                                        ("show me my latest download", "show"), ("Where's the last file I downloaded?", "show")])
def test_newest(words, how):
    assert phrases.run(words) == [{"do": "folder", "name": "Downloads", "newest": how}]


@pytest.mark.parametrize("words", ["empty the trash", "open my documents and find the lease", "open the document Sam sent", "delete my downloads",
                                   "open the music", "open my project folder", "download the file", "open my latest invoice"])
def test_leaves_the_rest_to_claude(words):
    assert phrases.run(words) is None


@pytest.fixture
def place(tmp_path, monkeypatch):
    done = []
    monkeypatch.setattr(folders, "where", lambda name: tmp_path)
    monkeypatch.setattr(folders, "_open", lambda path: done.append(("open", os.path.basename(path))))
    monkeypatch.setattr(folders, "_show", lambda path: done.append(("show", path.name)))
    return tmp_path, done


def put(folder, name, age):
    (folder / name).write_text("x")
    then = (folder / name).stat().st_mtime + 1000 - age  # ahead of the time at which the file was made here
    os.utime(folder / name, (then, then))


NEWEST = {"do": "folder", "name": "Downloads", "newest": "open"}


def test_opens_a_document_but_never_a_program(place):
    folder, done = place
    assert folders.carry_out(NEWEST) == "Your Downloads folder is empty."
    put(folder, "report.pdf", 50)
    put(folder, "older.txt", 90)
    put(folder, "movie.mp4.crdownload", 1)
    put(folder, ".hidden", 0)
    assert folders.carry_out(NEWEST) == "Opened report.pdf."
    for n, name in enumerate(("setup.exe", "Tool.dmg", "run.command", "page.html", "all.zip", "list.pdf.lnk", "noending")):
        put(folder, name, 40 - n)
        assert "I only show it" in folders.carry_out(NEWEST)
        assert done[-1] == ("show", name)
    assert [d for d in done if d[0] == "open"] == [("open", "report.pdf")]
    assert folders.carry_out({**NEWEST, "newest": "show"}) == "noending is the newest. Here it is."


def test_a_missing_folder_is_told(monkeypatch, tmp_path):
    monkeypatch.setattr(folders, "where", lambda name: tmp_path / "none")
    with pytest.raises(ValueError, match="no Music folder"):
        folders.carry_out({"do": "folder", "name": "Music"})
