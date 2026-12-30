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


@pytest.mark.parametrize("words, step", [
    ("Find the file called budget", ("budget", "file", False)), ("open my spreadsheet called Budget 2026", ("Budget 2026", "spreadsheet", True)),
    ("Where's the PDF named lease agreement?", ("lease agreement", "pdf", False)), ("open the folder called Taxes", ("Taxes", "folder", True)),
    ("find the file called notes dot txt", ("notes .txt", "file", False))])
def test_asks_for_a_file(words, step):
    assert phrases.run(words) == [dict(zip(("do", "find", "kind", "open"), ("folder", *step)))]


@pytest.fixture
def home(tmp_path, monkeypatch, place):
    for name in ("Desktop", "Documents/Taxes 2026/old", "Downloads", "Pictures", "Movies", "Music"):
        (tmp_path / name).mkdir(parents=True)
    monkeypatch.setattr(folders, "where", lambda name: tmp_path / name)
    monkeypatch.setattr(folders, "_found", [])
    return tmp_path, place[1]


def test_finds_and_opens_a_file(home):
    top, done = home
    put(top / "Documents/Taxes 2026/old", "Lease_Agreement-final.pdf", 5)
    put(top / "Downloads", "lease.exe", 5)
    look = lambda text: folders.carry_out(phrases.run(text)[0])
    assert look("open the file called lease agreement") == "Opened Lease_Agreement-final.pdf." and done[-1] == ("open", "Lease_Agreement-final.pdf")
    assert "I only show it" in look("open the file called lease.exe") and done[-1] == ("show", "lease.exe")
    assert look("find the pdf called lease") == "Here is Lease_Agreement-final.pdf."
    assert look("open the folder called taxes") == "Opened Taxes 2026." and done[-1] == ("open", "Taxes 2026")
    assert look("find the file called easy").startswith("I found no file called “easy”")  # whole words, or their beginnings


def test_a_program_that_looks_like_a_folder_is_only_shown(home):
    top, done = home
    for name in ("Tool.app", "Setup.pkg", "Plain v1.2"):
        (top / "Downloads" / name).mkdir()
    (top / "Downloads/a setup link").symlink_to(top / "nowhere")
    for name in ("tool", "setup"):
        folders.carry_out({"do": "folder", "find": name, "kind": "folder", "open": True})
        assert done[-1][0] == "show"
    folders.carry_out({"do": "folder", "find": "plain", "kind": "folder", "open": True})
    assert done[-1] == ("open", "Plain v1.2")
    assert folders.find("setup link", "file", [top / "Downloads"]) == ([], True)


def test_lists_several_and_takes_one(home):
    top, done = home
    put(top / "Desktop", "budget old.xlsx", 900)
    put(top / "Documents", "Budget.xlsx", 500)
    put(top / "Downloads", "budget new.xlsx", 5)
    assert phrases.run("the second one") is None
    told = folders.carry_out(phrases.run("find the file called budget")[0])
    assert "1. Budget.xlsx in Documents; 2. budget new.xlsx in Downloads; 3. budget old.xlsx in Desktop" in told and not done
    assert phrases.run("the fifth one") is None
    assert folders.carry_out(phrases.run("the second one")[0]) == "Opened budget new.xlsx."
    (top / "Documents/Budget.xlsx").unlink()
    assert folders.carry_out(phrases.run("open the first one")[0]) == "Budget.xlsx is no longer there."


def test_looking_can_be_stopped(home):
    from cky.hands import Stopped

    def stop():
        raise Stopped
    with pytest.raises(Stopped):
        folders.carry_out({"do": "folder", "find": "x", "kind": "file", "open": False}, stop)
