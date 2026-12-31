"""The Mac's own menu bar (ui/mac_menu.py), filled from what the page says."""
import sys

import pytest

if sys.platform != "darwin":
    pytest.skip("Macs only", allow_module_level=True)
AppKit = pytest.importorskip("AppKit")
from tex2ldraw.ui import mac_menu  # noqa: E402


def test_a_menu_shows_the_pages_entries_and_passes_on_the_choice():
    AppKit.NSApplication.sharedApplication()
    picked = []
    d = mac_menu.Tex2LDrawMenus.alloc().init().start(picked.append)
    d.menus = {"File": [{"id": "save", "title": "Save", "key": "cmd+s"}, {"line": True},
                        {"id": "addSet", "title": "Add Set…", "off": True}, {"id": "v:3d", "title": "3D", "on": True},
                        {"title": "Turn the Part To"}, {"id": "copy", "title": "Copy", "key": "cmd+c"}]}
    menu = AppKit.NSMenu.alloc().initWithTitle_("File")
    menu.setAutoenablesItems_(False)
    for _ in range(2):  # filled again each time it opens
        d.menuNeedsUpdate_(menu)
    save, line, add, view, head, copy = menu.itemArray()
    assert (save.keyEquivalent(), save.keyEquivalentModifierMask()) == ("s", AppKit.NSEventModifierFlagCommand)
    assert line.isSeparatorItem() and view.state() and not save.state()
    assert [i.isEnabled() for i in (save, add, view, head)] == [True, False, True, False]
    assert copy.action() == "copy:" and copy.target() is None  # the system's own, for the field that has the keyboard
    menu.performActionForItemAtIndex_(0)
    menu.performActionForItemAtIndex_(3)
    assert picked == ["save", "v:3d"]


def test_keys():
    cmd, shift = AppKit.NSEventModifierFlagCommand, AppKit.NSEventModifierFlagShift
    assert mac_menu.key_of("cmd+shift+z") == ("z", cmd | shift)
    assert mac_menu.key_of("cmd+,") == (",", cmd) and mac_menu.key_of("") == ("", 0)
