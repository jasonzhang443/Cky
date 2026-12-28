import threading
import time

import numpy as np
import pytest

from cky import commands
from cky.eye import Eye, Item, Scene
from cky.hands import Stopped, parse_combo
from cky.runner import NeedsApproval, Runner, guarded
from cky.session import Session
from cky.voice import PhraseCutter, Voice

APPS = {"notepad", "chrome", "spotify"}
find = lambda n: n.lower() if n.lower() in APPS else None
one = lambda words: 1 if words == "save" else 0


@pytest.mark.parametrize("text,want", [
    ("Open Notepad.", [{"do": "open", "target": "Notepad"}]),
    ("Hey Cky, can you please open Chrome?", [{"do": "open", "target": "Chrome"}]),
    ("Hey Cky, open Chrome", [{"do": "open", "target": "Chrome"}]),
    ("Hey Sky. Open Chrome.", [{"do": "open", "target": "Chrome"}]),
    ("CKY. Open Chrome.", [{"do": "open", "target": "Chrome"}]),
    ("Sky, open Chrome", [{"do": "open", "target": "Chrome"}]),
    ("Hey C.K.Y., open Chrome", [{"do": "open", "target": "Chrome"}]),
    ("Hey Kai, can you open Chrome?", [{"do": "open", "target": "Chrome"}]),
    ("Talk lighthouse.", [{"do": "type", "text": "lighthouse"}]),
    ("Talk to me about lighthouses", None), ("talk about it", None),
    ("Cky, scroll down a lot", [{"do": "scroll", "direction": "down", "amount": 20}]),
    ("Scroll down a lot", [{"do": "scroll", "direction": "down", "amount": 20}]),
    ("press control shift T", [{"do": "key", "keys": "ctrl+shift+t", "times": 1}]),
    ("Press enter twice", [{"do": "key", "keys": "enter", "times": 2}]),
    ("go to github.com", [{"do": "open", "target": "https://github.com"}]),
    ("turn the volume up", [{"do": "key", "keys": "volumeup", "times": 5}]),
    ("click Save", [{"do": "click", "target": "save"}]),
    ("double click on the save button", [{"do": "click", "target": "save", "count": 2}]),
    ("Open Notepad and type hello world", [{"do": "open", "target": "Notepad"}, {"do": "settle"},
                                          {"do": "type", "text": "hello world"}]),
    ("type salt and pepper", [{"do": "type", "text": "salt and pepper"}]),
])
def test_local_commands(text, want):
    assert commands.parse(text, find, one) == want


@pytest.mark.parametrize("text", [
    "type up a summary of this page", "type an apology to Sam", "open the email from Sam", "click Cancel order",
    "open notepad and write a poem", "scroll until you see the price", "press the big red button",
    "delete that file", "send it", "search for flights to Tokyo", "what does this page say?",
    "type hello and then email it to Sam", "play some jazz", "save this as budget",
])
def test_left_to_the_model(text):
    assert commands.parse(text, find, one) is None


def test_unfinished():
    assert commands.unfinished("open notepad and")
    assert commands.unfinished("click on the.")
    assert not commands.unfinished("open notepad")
    assert not commands.unfinished("Zoom in.")  # ends in "in", but is whole


def test_combo():
    assert len(parse_combo("ctrl++")) == 2 and len(parse_combo("ctrl+-")) == 2
    with pytest.raises(ValueError):
        parse_combo("ctrl+banana")


def item(text, x, y, kind="text"):
    return Item(kind, text, x, y, 60, 20)


def test_a_mac_without_insert_or_print_screen_can_still_load():
    """The Mac key list has no such keys; 0.1.4 and earlier crashed there at start."""
    import subprocess
    import sys
    code = ("import enum, pynput.keyboard as k\n"
            "names = {m: v.value for m, v in k.Key.__members__.items() if m not in ('insert', 'print_screen')}\n"
            "k.Key = enum.Enum('Key', names)\n"
            "from cky.hands import KEYS\n"
            "assert 'insert' not in KEYS and 'enter' in KEYS and 'f12' in KEYS and 'win' in KEYS")
    subprocess.run([sys.executable, "-c", code], check=True)


def test_focus_goes_back_to_the_last_window_that_is_not_ours():
    from cky.focus import Focus
    fronts, activated = iter(["notepad", None, None]), []
    f = Focus(lambda: next(fronts), activated.append)
    for _ in range(3):
        f.remember()
    f.give_back()
    assert activated == ["notepad"]


def test_scene_numbers_matches_and_changes():
    s = Scene()
    s.update(texts=[item("Save", 100, 100), item("Save as", 200, 100), item("Hello there", 50, 300)],
             controls=[item("Save", 101, 100, "button")], title="A")
    assert [i.kind for i in s.matches("save")] == ["button"]
    hello = s.matches("hello there")[0].id
    before = s.items
    s.update(texts=[item("Save as", 200, 100), item("Hello there", 53, 301), item("Done", 9, 400)])
    assert s.matches(hello)[0].text == "Hello there"
    out = s.changes(before, "A")
    assert "Done" in out and "Hello" not in out
    assert len(s.matches("Hallo there")) == 1
    assert s.matches(9999) == []
    s.update(texts=[item("Changed 1 times", 1, 1)], controls=[])
    assert s.matches("Changed 1 times") and not s.matches("Changed 2 times")


def test_the_model_reads_the_screen_in_rows():
    s = Scene()
    s.update(texts=[item("Total", 40, 101), item("Hello", 40, 300)], controls=[item("Pay", 500, 99, "button")], title="Shop")
    ids = {i.text: i.id for i in s.items}
    assert s.describe() == (f"Front window: Shop\ny99: {ids['Total']}@40 Total | {ids['Pay']}@500 button Pay\n"
                            f"y300: {ids['Hello']}@40 Hello")


def test_phrase_cutter():
    rng = np.random.default_rng(0)
    quiet = lambda n: [rng.normal(0, 0.001, 480).astype("f4") for _ in range(n)]
    loud = lambda n: [rng.normal(0, 0.1, 480).astype("f4") for _ in range(n)]
    cut = PhraseCutter(350)
    out = [p for b in quiet(30) + loud(20) + quiet(20) + loud(10) + quiet(20) if (p := cut.feed(b)) is not None]
    assert len(out) == 2 and len(out[0]) > len(out[1]) >= 480 * 10


class FakeEye:
    area, width, height = {"left": 0, "top": 0}, 1920, 1080

    def __init__(self):
        self.scene = Scene()

    def before_act(self):
        pass

    after_act = before_act

    def catch_up(self, seconds=0, stop=None):
        pass

    def wait_for(self, target, seconds, stop):
        return self.scene.matches(target)


class FakeHands:
    def __init__(self):
        self.stop, self.did, self.stops = threading.Event(), [], 0
        self.shut, self.stoppable = False, lambda: True

    def __getattr__(self, name):
        return lambda *a, **k: self.did.append((name, *a))

    def halt(self):
        self.stops += 1
        self.stop.set()

    def ready(self):
        self.stop.clear()

    def check(self):
        if self.shut or self.stop.is_set() or not self.can_be_stopped():
            raise Stopped

    def can_be_stopped(self):
        return True


class FakeUi:
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        return lambda *a: self.log.append((name, *a))


class FakeBrain:
    def __init__(self):
        self.asked, self.interrupted = [], 0

    def ask(self, text):
        self.asked.append(text)

    def interrupt(self):
        self.interrupted += 1


class FakeApps:
    find = staticmethod(find)

    def open(self, target):
        self.opened = target


@pytest.fixture
def s():
    class T:
        add = staticmethod(lambda *a: 5.0)
    ses = Session(Runner(FakeEye(), FakeHands(), FakeApps()), FakeUi(), T)
    ses.brain = FakeBrain()
    return ses


def test_guarded_keys_need_one_approval_each(s):
    r = s.runner
    for keys in ("shift+delete", "Shift + Del", "ctrl+return", "enter+control"):
        assert guarded({"do": "key", "keys": keys})
        with pytest.raises(NeedsApproval):
            r.run([{"do": "key", "keys": keys}])
    r.approve_once()
    r.run([{"do": "key", "keys": "shift+delete"}])
    with pytest.raises(NeedsApproval):
        r.run([{"do": "key", "keys": "shift+delete"}])


def test_runner_reports_which_step_failed(s):
    s.runner.eye.scene.update(texts=[item("Save", 1, 1), item("Save", 99, 99)])
    with pytest.raises(ValueError, match="step 2 .*several"):
        s.runner.run([{"do": "type", "text": "x"}, {"do": "click", "target": "Save"}, {"do": "type", "text": "y"}])
    assert s.runner.hands.did == [("type", "x")]
    with pytest.raises(ValueError, match="outside"):
        s.runner.run([{"do": "click", "x": 5000, "y": 1}])


def test_local_then_model_gets_a_note(s):
    s.submit("open notepad")
    time.sleep(0.1)
    assert s.runner.apps.opened == "notepad" and not s.brain.asked
    s.submit("write a poem about rain")
    assert "open notepad" in s.brain.asked[0] and s.brain.asked[0].endswith("write a poem about rain")


def test_no_local_actions_while_the_model_works(s):
    s.busy(True)
    s.submit("open chrome")
    assert s.brain.asked == ["open chrome"]


def test_unfinished_phrases_join_and_stop_does_not_wait(s):
    s.heard("find the cheapest flight to")
    assert not s.brain.asked
    s.heard("Tokyo in May")
    assert s.brain.asked == ["find the cheapest flight to Tokyo in May"]
    s.busy(True)
    s.heard("and then")
    s.heard("Stop!")
    assert s.brain.interrupted == 1 and s.runner.hands.stop.is_set()


@pytest.mark.parametrize("say,want", [("approve", True), ("no", False), ("stop", False)])
def test_approval_by_voice(s, say, want):
    s.busy(True)
    got = []
    t = threading.Thread(target=lambda: got.append(s.approval("Send to Sam")))
    t.start()
    time.sleep(0.05)
    s.heard("yes I was telling them about it")  # overheard speech is not an approval
    assert not got
    s.heard(say)
    t.join(1)
    assert got == [want]


def test_a_request_right_after_stop_waits_for_the_old_work_to_end(s):
    s.busy(True)
    s.stop("Stopped.")
    s.submit("continue with the email")
    assert not s.brain.asked and s.runner.hands.stop.is_set()
    s.busy(False)
    assert s.brain.asked == ["continue with the email"] and not s.runner.hands.stop.is_set()


def slow_scroll(s):
    """Makes scrolling take until it is stopped, like a long local command."""
    began, ended = threading.Event(), []

    def scroll(direction, amount, at=None):
        began.set()
        while not s.runner.hands.stop.wait(0.01):
            pass
        time.sleep(0.2)  # still inside the old step when the next request comes
        ended.append(s.runner.hands.stop.is_set())
        raise Stopped
    s.runner.hands.scroll = scroll
    return began, ended


def test_moving_the_mouse_stops_a_local_command(s):
    began, ended = slow_scroll(s)
    s.submit("scroll down")
    assert began.wait(2) and s.working
    s.takeover()
    time.sleep(0.4)
    assert ended == [True] and not s.working and not s.brain.interrupted


def test_a_new_command_after_stop_cannot_revive_the_old_one(s):
    began, ended = slow_scroll(s)
    s.submit("scroll down")
    assert began.wait(2)
    s.submit("press enter")  # waits its turn, so the stop must cover it too
    time.sleep(0.05)
    s.stop("Stopped.")
    s.submit("press tab")
    time.sleep(0.6)
    assert ended == [True]
    assert [d for d in s.runner.hands.did if d[0] == "press"] == [("press", "tab", 1)]


def test_changing_the_request_declines_the_approval(s):
    s.busy(True)
    got = []
    t = threading.Thread(target=lambda: got.append(s.approval("Send to Sam")))
    t.start()
    time.sleep(0.1)
    s.submit("no send it to Bob")
    t.join(2)
    assert got == [False] and s.brain.asked == ["no send it to Bob"]


def test_takeover_only_while_working(s):
    s.takeover()
    assert not s.brain.interrupted
    s.busy(True)
    s.takeover()
    s.takeover()
    assert s.brain.interrupted == 1


def test_the_watcher_recovers_and_forgets_the_old_screen_meanwhile():
    eye = Eye()
    eye.RETRY_S, errors, runs = 0.01, [], []
    eye.on_error = errors.append
    eye.scene.update(texts=[Item("text", "Save", 5, 5, 9, 9)])

    def work():
        runs.append(len(eye.scene.items))
        if len(runs) < 5:
            raise OSError("screen is locked")
        eye._closed = True
    eye._guard(work)
    assert runs == [1, 0, 0, 0, 0] and len(errors) == 1


def test_a_lost_microphone_is_reported(monkeypatch):
    monkeypatch.setattr("cky.voice.load_model", lambda name: None)
    monkeypatch.setattr(Voice, "transcribe", lambda self, phrase: "")

    class Set:
        speech_model, language, pause_ms, mic_off_minutes = "x", "en", 350, 5
    states = []
    v = Voice(Set, print, lambda state, detail: states.append(state), None)
    v._began = True
    v.on.set()
    end = time.monotonic() + 8
    while "lost" not in states and time.monotonic() < end:
        v.audio.put(np.zeros(480, np.float32)) if time.monotonic() < end - 6 else None
        time.sleep(0.03)
    assert "lost" in states and time.monotonic() > end - 3.5
    v._ear = type("E", (), {"close": lambda self: None})()
    v.lost()
    assert states[-1] == "error" and not v.on.is_set() and v._ear is None


def test_everyday_phrases():
    import phrases
    assert not [p for p in phrases.LOCAL if not phrases.run(p)]
    assert not [p for p in phrases.MODEL if phrases.run(p)]
    assert phrases.run("type yes please") == [{"do": "type", "text": "yes please"}]


def test_every_shortcut_has_real_keys_on_both_systems():
    for table in (commands.SHORTCUTS, commands.mac_shortcuts() | commands.MAC):
        for keys in table.values():
            assert parse_combo(keys)


def test_again_repeats_the_last_local_command_only(s):
    s.submit("scroll down")
    s.submit("again")
    time.sleep(0.3)
    assert [d[0] for d in s.runner.hands.did].count("scroll") == 2 and not s.brain.asked
    s.submit("write a poem")
    s.submit("again")
    assert s.brain.asked[-1] == "again"


def test_picks_the_window_that_was_meant():
    from cky.apps import pick_window
    windows = [("How to use Word - Google Chrome", "chrome", 1), ("Report.docx - Word", "WINWORD", 2),
               ("Budget \u2014 Notepad", "Notepad", 3), ("main.py - app - Visual Studio Code", "Code", 4)]
    for said, want in (("Chrome", 1), ("word", 2), ("notepad", 3), ("vs code", 4), ("budget", 3), ("slack", None)):
        assert pick_window(windows, said) == want


def test_switch_step():
    from cky.steps import parse_step
    assert parse_step("switch Google Chrome") == {"do": "switch", "target": "Google Chrome"}


def test_trouble_with_controls_keeps_the_text():
    eye = Eye()
    eye.RETRY_S = 0.01
    eye.scene.update(texts=[Item("text", "Save", 5, 5, 9, 9)], controls=[Item("button", "Old", 50, 50, 9, 9)])
    runs = []

    def broken():
        runs.append([i.text for i in eye.scene.items])
        eye._closed = len(runs) == 3
        raise OSError("no accessibility")
    eye._follow_tree = broken
    eye._guard(eye._follow_tree)
    assert runs[1:] == [["Save"], ["Save"]]


def test_a_very_full_screen_still_lists_every_button():
    s = Scene()
    s.update(title="Budget", controls=[Item("cell", f"{r}.{c}", 100 + c * 120, 100 + r * 22, 110, 20)
                                       for r in range(40) for c in range(14)] +
             [Item("tab", f"Sheet {i}", 100 + i * 80, 1000, 70, 20) for i in range(4)])
    text = s.describe()
    assert "Sheet 3" in text and " 0.0" in text and " 39.13" not in text and "164 more items" in text
    rest = s.describe(from_y=600)
    assert " 39.13" in rest and " 0.0" not in rest and "not listed" not in rest
    assert s.matches("39.13")  # words find it either way


def test_the_word_sky_is_not_always_the_name():
    from cky.commands import CALLED
    assert CALLED.sub("", "Sky news is what I want") == "Sky news is what I want"
    assert CALLED.sub("", "Hey, skyline") == "Hey, skyline"


def test_settings_move_along_with_the_name(monkeypatch, tmp_path):
    from cky import config
    monkeypatch.setattr(config.sys, "platform", "darwin")
    monkeypatch.setattr(config.Path, "home", lambda: tmp_path)
    old = tmp_path / "Library" / "Application Support" / "Updraft"
    old.mkdir(parents=True)
    (old / "settings.json").write_text("{}")
    assert (config.data_dir() / "settings.json").exists() and config.data_dir().name == config.NAME and not old.exists()


@pytest.mark.parametrize("words", ["Hey Cky, stop!", "Hey Sky. Stop.", "CKY. Stop.", "Sky, stop", "Stop!"])
def test_stop_works_with_the_name(s, words):
    stopped = []
    s.stop = stopped.append
    s.heard("find the cheapest flight to")
    s.heard(words)
    assert stopped == ["Stopped."]


def test_a_taught_phrase_runs_like_the_words_it_stands_for(s, tmp_path):
    from cky.taught import Taught
    s.taught = Taught(tmp_path / "taught.json")
    s.submit("When I say wrap up, scroll down")
    assert s.learn("what have you learned") and not s.brain.asked
    ran = []
    s._run_local = lambda text, steps, *_: ran.append((text, steps))
    s.submit("Hey Cky, wrap up.")
    time.sleep(0.05)
    assert ran == [("scroll down", [{"do": "scroll", "direction": "down", "amount": 6}])]
    s.submit("when I say trip, find me a flight to Tokyo")
    s.submit("trip")
    assert "find me a flight to Tokyo" in s.brain.asked[-1]


@pytest.fixture
def did(s, tmp_path):
    from cky.taught import Taught
    s.taught, s.ran = Taught(tmp_path / "taught.json"), []
    s.runner.run = lambda steps, **k: s.ran.append(steps)

    def say(text):
        s.ran.clear()
        s.submit(text)
        time.sleep(0.05)
        return s.ran[0] if s.ran else None
    s.say = say
    return s


def test_undo_that_takes_back_what_was_done(did):
    undo = commands.SHORTCUTS["undo"]
    did.say("scroll down")
    assert did.say("Cky, undo that") == [{"do": "scroll", "direction": "up", "amount": 6}]
    assert did.say("undo that") == [{"do": "key", "keys": undo}]  # nothing of ours left: the app's own undo
    did.say("type hello")
    assert did.say("take that back") == [{"do": "key", "keys": undo, "times": 1}]
    did.say("scroll down")
    assert did.say("undo") == [{"do": "key", "keys": undo}]  # the plain word is always the app's own undo
    assert not did.brain.asked


def test_undo_that_never_presses_undo_for_what_undo_cannot_reach(did):
    did.say("open Chrome")
    assert did.say("undo that") is None and "Undo the last thing" in did.brain.asked[-1] and "open Chrome" in did.brain.asked[-1]
    did.say("copy that")
    assert did.say("undo that") is None and len(did.brain.asked) == 2


def test_undo_that_after_claude_worked_goes_to_claude(did):
    did.submit("book the usual table")
    did.busy(True)
    did.runner.by_model += 1
    did.busy(False)
    assert did.say("undo that") is None and "Undo the last thing" in did.brain.asked[-1]
    did.busy(True)  # this time it only answers
    did.busy(False)
    assert did.say("undo that") == [{"do": "key", "keys": commands.SHORTCUTS["undo"]}]


def test_undo_that_after_teaching(did):
    did.say("remember that my manager is Priya")
    did.say("forget everything I taught you")
    assert did.say("undo that") is None and did.taught.notes == ["my manager is Priya"]
    did.say("what have you learned")
    assert did.say("undo that") is not None and did.taught.notes == ["my manager is Priya"]


def test_undo_that_is_only_for_what_just_happened(did):
    did.say("scroll down")
    did._back_at -= did.BACK_S + 1
    assert did.say("undo that")[0]["do"] == "key"


def test_clicks_the_word_and_not_the_middle_of_the_line():
    from cky.runner import aim
    line = Item("text", "Bayside Walks All walks Contact", 500, 40, 400, 20)
    assert 650 < aim(line, "contact") < 700 and 300 < aim(line, "Bayside") < 370
    assert aim(line, 12) == aim(line, "12") == aim(line, "Bayside Walks All walks Contact") == aim(line, "Contract") == 500
    assert aim(Item("button", "Save all files", 500, 40, 400, 20), "all") == 500


def test_nothing_acts_without_the_stop_keys(s):
    hears = []
    hands = s.runner.hands
    hands.can_be_stopped = lambda: s.can_be_stopped(lambda: not hears)
    s.runner.run([{"do": "type", "text": "a"}, {"do": "open", "target": "notes"}])
    done, opened = list(hands.did), list(s.runner.apps.__dict__.items())
    hears.append("no longer")
    for step in ({"do": "type", "text": "b"}, {"do": "open", "target": "mail"}, {"do": "switch", "target": "mail"},
                 {"do": "click", "x": 5, "y": 5}):
        hands.stop.clear()
        with pytest.raises(Stopped):
            s.runner.run([step], from_user=True)
    assert [d for d in hands.did if d[0] in ("type", "click")] == [d for d in done if d[0] in ("type", "click")]
    assert list(s.runner.apps.__dict__.items()) == opened
    assert hands.stop.is_set()
    assert any("stop keys" in str(line) for line in s.ui.log)
