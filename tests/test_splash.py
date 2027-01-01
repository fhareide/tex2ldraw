"""The picture the packaged Windows app shows while it starts (packaging/tex2ldraw.spec)."""
import os
import sys
import types

from tex2ldraw.ui import window

PACKAGING = os.path.join(os.path.dirname(__file__), "..", "packaging")


def test_closing_the_splash_never_stops_the_app(monkeypatch):
    closed = []
    monkeypatch.setitem(sys.modules, "pyi_splash", types.SimpleNamespace(close=lambda: closed.append(1)))
    window.close_splash()
    assert closed == [1]

    def broken():
        raise ConnectionError("gone already")
    monkeypatch.setitem(sys.modules, "pyi_splash", types.SimpleNamespace(close=broken))
    window.close_splash()
    monkeypatch.setitem(sys.modules, "pyi_splash", None)  # not packaged: no such module
    window.close_splash()


def test_the_splash_goes_when_the_browser_is_used_instead(monkeypatch):
    done = []
    monkeypatch.setattr(window, "_webview", lambda url, app: False)
    monkeypatch.setattr(window, "close_splash", lambda: done.append("splash"))
    monkeypatch.setattr(window.webbrowser, "open", lambda url: done.append("browser"))
    monkeypatch.setattr(window, "_tk", lambda url, app: done.append("tk"))
    monkeypatch.setitem(sys.modules, "tkinter", types.ModuleType("tkinter"))
    assert window.run("http://x", None) and done == ["splash", "browser", "tk"]


def test_the_picture_holds_what_the_script_plays():
    import re
    from PIL import Image
    with open(os.path.join(PACKAGING, "splash.tcl"), encoding="utf-8") as f:
        v = {k: int(n) for k, n in re.findall(r"set (\w+) (\d+)(?:;|$)", f.read(), re.M)}
    with Image.open(os.path.join(PACKAGING, "splash.png")) as im:
        assert im.format == "PNG"
        assert im.size == (v["side"] * v["cols"], v["card_h"] + v["side"] * -(-v["frames"] // v["cols"]))
        im = im.convert("RGB")
        x, y, a = v["at_x"], v["at_y"], v["side"]
        first = im.crop((0, v["card_h"], a, v["card_h"] + a))
        assert im.crop((x, y, x + a, y + a)).tobytes() == first.tobytes()  # starts where the card is


def test_the_script_asks_for_an_output_before_anything_else():
    with open(os.path.join(PACKAGING, "splash.tcl"), encoding="utf-8") as f:
        first, then = f.read().split("# -- PyInstaller's own splash script goes here (tex2ldraw.spec) --")
    assert [x for x in first.splitlines() if x and not x.startswith("#")] == ["set asked [expr {![catch {chan configure stdout}]}]"]
    assert "if {$asked} {wm withdraw .}" in then
    with open(os.path.join(PACKAGING, "tex2ldraw.spec"), encoding="utf-8") as f:
        assert "# -- PyInstaller's own splash script goes here (tex2ldraw.spec) --" in f.read()
