"""The settings window: changes count at once, are kept, and follow what is asked by voice."""
import json
import sys
import threading
import time

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from cky import account, commands, config, ear, hands, login, voice
from cky.config import Settings, key_problem
from cky.look import Look, Looks, skin
from cky.settings_window import LOOK_PAGE, POINTER_PAGE, SettingsWindow
from cky.taught import Taught
from cky.ui import Bar


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(ear, "microphones", lambda: ["Desk mic", "Headset"])
    monkeypatch.setattr(login.Path, "home", lambda: tmp_path)
    looks, taught = Looks(tmp_path / "look.json", fonts=["Inter"]), Taught(tmp_path / "taught.json")
    w = SettingsWindow(Settings(), looks, taught)
    looks.on_change = lambda look: w.set_look(look, skin(look, False))
    looks.on_change(looks.now)
    w.heard = []
    w.changed.connect(w.heard.append)
    w.open()
    wait(app, lambda: w.microphones.count() == 3)
    yield w
    w.close()


def wait(app, done, s=5):
    end = time.monotonic() + s
    while not done() and time.monotonic() < end:
        app.processEvents()
        time.sleep(.005)
    assert done()


def choose(box, value):
    i = box.findData(value)
    assert i >= 0
    box.setCurrentIndex(i)
    box.activated.emit(i)


def test_every_part_of_the_look_is_there():
    from dataclasses import fields
    assert {f.name for f in fields(Look)} == set(LOOK_PAGE) | set(POINTER_PAGE)


def test_the_look_changes_at_once_and_is_kept(app, window):
    show, slider = window._show["opacity"]
    slider.setValue(93)
    assert window.looks.now.opacity == pytest.approx(.07)
    window._show["pointer_shape"][1].buttons()[5].click()
    window._show["accent"][1].dots[4].click()
    window.compact.click()
    window.words["ready"].setText("Here I am")
    window.words["ready"].editingFinished.emit()
    now = window.looks.now
    assert (now.pointer_shape, now.accent, now.compact, now.word("ready")) == ("star", "#3b82f6", True, "Here I am")
    assert Looks(window.looks.path).now == now


def test_the_voice_and_the_window_stay_in_step(app, window):
    window.looks.said("make yourself 50% transparent")
    window.looks.said("make your cursor a green heart")
    window.looks.moved(300, 200)
    assert window._show["opacity"][1].value() == 50
    assert window._show["pointer_shape"][1].checkedButton().name == "heart"
    assert window._show["pointer"][1].color == window.looks.now.pointer
    assert window.places.currentIndex() == -1 and window.looks.now.spot == "300,200"  # showing it must not change it


def test_a_whole_drag_of_a_slider_is_one_step_back(app, window):
    slider = window._show["scale"][1]
    slider.setSliderDown(True)
    for v in range(101, 160):
        slider.setValue(v)
    slider.setSliderDown(False)
    assert window.looks.now.scale == 1.59
    window.looks.undo()
    assert window.looks.now.scale == 1 and slider.value() == 100


def test_a_click_on_a_slider_goes_there(app, window):
    slider = window._show["opacity"][1]
    QTest.mouseClick(slider, Qt.MouseButton.LeftButton, pos=QPoint(slider.width() - 2, slider.height() // 2))
    assert window.looks.now.opacity == pytest.approx(.07) and not slider.isSliderDown()
    window.looks.undo()
    assert window.looks.now.opacity == 1


def test_reset_leaves_the_other_page_alone(app, window):
    window.looks.set({"scale": 1.5, "pointer_shape": "star", "words": {"ready": "Yo"}})
    [b for b in window.findChildren(type(window.keys).__mro__[1]) if b.text() == "Reset the look"][0].click()
    assert window.looks.now == Look(pointer_shape="star")


def test_other_settings_are_saved_and_passed_on(app, window):
    choose(window.microphones, "Headset")
    assert window.heard == ["microphone"] and Settings.load().microphone == "Headset"
    window._show_microphones(["Desk mic"])
    assert window.microphones.currentText() == "Headset (not plugged in)" and window.settings.microphone == "Headset"


@pytest.mark.skipif(sys.platform == "darwin", reason="Qt's made-up keys carry no native code there")
def test_new_keys(app, window):
    window.pages.setCurrentIndex(4)
    window.show()
    window.keys._start()
    QTest.keyClick(window.keys, Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    assert window.settings.hotkey == "<ctrl>+<shift>+k" == Settings.load().hotkey and window.heard == ["hotkey"]
    window.keys._start()
    QTest.keyClick(window.keys, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)  # copying must not start it
    assert window.settings.hotkey == "<ctrl>+<shift>+k" and "typing" in window.said.text()
    window.keys._start()
    QTest.keyClick(window.keys, Qt.Key.Key_Escape)
    assert window.isVisible() and not window.keys.catching and window.keys.text() == "Ctrl + Shift + K"


def test_there_are_always_keys_that_stop_it(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    for bad in ("", "a", "<shift>+a", "<ctrl>+c", "<ctrl>+<alt>", "<esc>", "<ctrl>+<ctrl>+a", "+", "<space>"):
        assert key_problem(bad)
        (tmp_path / "settings.json").write_text(json.dumps({"hotkey": bad}))
        assert Settings.load().hotkey == Settings.hotkey
    for good in ("<f8>", "<ctrl>+<space>", "<ctrl>+<alt>+<space>", "<alt>+<shift>+5", "<cmd>+<f1>"):
        assert not key_problem(good)


@pytest.mark.skipif(sys.platform != "linux", reason="presses keys on the test desktop")
def test_keys_change_while_it_listens():
    import subprocess
    pressed = []
    w = hands.Watcher(hands.Hands(False), lambda: None, lambda: None, hotkey="<ctrl>+<alt>+<space>", on_hotkey=lambda: pressed.append(1))
    w.start()
    time.sleep(.5)
    w.set_hotkey("<ctrl>+<shift>+k")
    time.sleep(.5)
    subprocess.run(["xdotool", "key", "ctrl+alt+space"], check=True)
    time.sleep(.3)
    assert not pressed
    subprocess.run(["xdotool", "key", "ctrl+shift+k"], check=True)
    time.sleep(.3)
    assert pressed == [1]
    w.close()


def test_what_was_taught(app, window):
    window.when.setText("good morning")
    window.then.setText("open Slack")
    window.then.returnPressed.emit()
    window.note.setText("my password is 1234")
    window.note.returnPressed.emit()
    assert "passwords" in window.said.text() and not window.taught.notes
    window.taught.said("remember that my sister is called Mia")  # by voice
    wait(app, lambda: len(window._lines) == 4)
    window._lines[1].click()
    assert not window.taught.phrases and window.taught.notes
    window.forget.click()
    assert window.taught.notes  # asks once more
    window.forget.click()
    assert not window.taught.notes


def test_the_key_is_never_shown(app, window, monkeypatch):
    monkeypatch.setattr(account, "personal", None)
    key = "sk-ant-" + "x" * 30 + "WXYZ"  # made up
    monkeypatch.setenv("ANTHROPIC_API_KEY", key)
    window.set_account(True)
    shown = [w.text() for w in window.findChildren(type(window.said))]
    assert any("ending in WXYZ" in t for t in shown) and not any("xxxx" in t for t in shown)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "short")
    assert account.key_end() == ""


def test_removing_the_key(tmp_path, monkeypatch):
    monkeypatch.setattr(account, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(account.sys, "platform", "linux")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x" * 30)
    account.save_key("x" * 30)
    account.forget_key()
    assert not account.saved_key() and not account.key_end()


@pytest.mark.skipif(sys.platform == "darwin", reason="only the packaged app can do this there")
def test_start_at_login(app, window):
    assert not login.starts()
    window.at_login.click()
    assert login.starts() and window.at_login.isChecked()
    window.at_login.click()
    assert not login.starts() and not window.at_login.isChecked()


def test_opens_beside_the_bar(app, window):
    bar = Bar()
    bar.show()
    window.hide()
    window.open(bar)
    wait(app, lambda: window.box is not None)
    assert not window.geometry().intersects(bar.geometry())
    x, y, w, h = window.box
    assert window.covers(x + w // 2, y + h // 2) and not window.covers(x - 5, y)
    window.close()
    assert window.box is None and not window.covers(x + 5, y + 5)
    assert bar.gear.isVisible() and bar.gear.accessibleName() == "Settings"
    bar.close()


def test_asking_for_it():
    for text in ("open your settings", "Cky settings", "hey Cky, open your settings please", "show me Cky's settings", "Close your settings."):
        m = commands.SETTINGS.fullmatch(commands.plain(text))
        assert m and bool(m[1]) == text.startswith("Close"), text
    for text in ("open settings", "open my settings", "settings", "open your settings and turn on wifi", "open the Slack settings"):
        assert not commands.SETTINGS.fullmatch(commands.plain(text)), text


def test_speech_follows_the_settings(monkeypatch):
    loaded, states = [], []

    class Model:
        window, SPARE = 0, 0

        def transcribe(self, phrase, language, **_):
            loaded.append(language)
            return [type("P", (), {"text": {"es": "¡Alto!", "ru": "привет"}.get(language, "you"), "no_speech_prob": 0, "compression_ratio": 1})], None

    def load(name):
        if name == "small":
            raise OSError("no internet")
        loaded.append(name)
        return Model()
    monkeypatch.setattr(voice, "load_model", load)
    settings = Settings()
    v = voice.Voice(settings, lambda t: None, lambda *s: states.append(s), type("T", (), {"add": lambda *_: 0}))
    assert v._loaded.wait(5)
    settings.language = "es"
    v.refresh("language")
    end = time.monotonic() + 5
    while loaded[-2:] != ["base", "es"] and time.monotonic() < end:
        time.sleep(.01)
    assert loaded[-2:] == ["base", "es"]
    assert v.transcribe(voice.np.zeros(10)) == "Stop"
    settings.language = "ru"
    assert v.transcribe(voice.np.zeros(10)) == "привет"
    settings.speech_model = "small.en"
    v.refresh("speech_model")
    while not any(s[0] == "problem" for s in states) and time.monotonic() < end:
        time.sleep(.01)
    assert any(s[0] == "problem" for s in states) and v.transcribe(voice.np.zeros(10)) == "привет"


def test_a_model_that_was_chosen_stays(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    assert (Settings().model, Settings().effort) == ("claude-sonnet-5-6", "low")
    (tmp_path / "settings.json").write_text(json.dumps({"model": "claude-opus-5-6", "effort": "high"}))
    assert (Settings.load().model, Settings.load().effort) == ("claude-opus-5-6", "high")
