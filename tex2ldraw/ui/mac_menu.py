"""The app's menus in the Mac's own menu bar, at the top of the screen.

The page says what is in them (macMenus in index.html: only it knows what can be done now) through
pywebview's js_api, each time that changes; a menu is filled when it opens, or when a key is looked up in it.
What is chosen runs on the page again. A key reaches the page first, so one the page takes itself (Cmd+Z in
Vectors) does not run twice.

In full screen the menu bar stays, as in Kinebrick Studio and LDraw Part Studio. The window's title strip
would come down below it over the page's top row, so it is kept out of sight, and macOS's own window buttons
are at the left of that row instead (macFull in index.html makes the room). Imported on a Mac only.
"""
from __future__ import annotations

import json
import threading

import AppKit
import objc
from PyObjCTools import AppHelper

NAME = "Tex2LDraw"
BUTTONS = (72, 16)  # the room the window's buttons take
TOP_ROW = 42  # the height of the page's top row (#topbar)
# What the system does itself: the page only names it.
SYSTEM = {"cut": "cut:", "copy": "copy:", "paste": "paste:", "selectAll": "selectAll:", "close": "performClose:",
          "minimize": "performMiniaturize:", "zoom": "performZoom:", "fullScreen": "toggleFullScreen:"}
MASKS = {"cmd": AppKit.NSEventModifierFlagCommand, "shift": AppKit.NSEventModifierFlagShift,
         "ctrl": AppKit.NSEventModifierFlagControl, "alt": AppKit.NSEventModifierFlagOption}


def key_of(text: str) -> tuple[str, int]:
    """("z", mask) of "cmd+shift+z"."""
    *mods, key = text.split("+") if text else [""]
    return key, sum(MASKS[m] for m in mods)


class Tex2LDrawMenus(AppKit.NSObject):
    """Fills the menus of the bar and passes on what is chosen."""

    @objc.python_method
    def start(self, run):
        self.run, self.menus, self.open = run, {}, set()
        return self

    def menuNeedsUpdate_(self, menu):
        self.fill(menu)

    def menuWillOpen_(self, menu):
        self.open.add(str(menu.title()))

    def menuDidClose_(self, menu):
        self.open.discard(str(menu.title()))

    def pick_(self, item):
        self.run(str(item.representedObject()))

    @objc.python_method
    def fill(self, menu):
        menu.removeAllItems()
        for e in self.menus.get(str(menu.title()), ()):
            self.add(menu, e)

    @objc.python_method
    def add(self, menu, e: dict, at: int | None = None):
        if e.get("line"):
            item = AppKit.NSMenuItem.separatorItem()
        else:
            key, mask = key_of(e.get("key", ""))
            system = SYSTEM.get(e.get("id"))
            title = e["title"]
            if e.get("id") == "fullScreen" and any(w.styleMask() & AppKit.NSWindowStyleMaskFullScreen
                                                   for w in AppKit.NSApp.windows()):
                title = "Exit Full Screen"
            action = system or ("pick:" if e.get("id") else None)  # no id: a small title over the entries below it
            item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
            item.setKeyEquivalentModifierMask_(mask)
            if not system:
                item.setTarget_(self)
                item.setRepresentedObject_(e.get("id"))
            item.setEnabled_(bool(e.get("id")) and not e.get("off"))
            item.setState_(AppKit.NSControlStateValueOn if e.get("on") else AppKit.NSControlStateValueOff)
        if at is None:
            menu.addItem_(item)
        else:
            menu.insertItem_atIndex_(item, at)


class Tex2LDrawButtons(AppKit.NSView):
    """Close, minimize and full screen, made by AppKit, in the page's top row while in full screen."""

    @objc.python_method
    def fill(self, window):
        self.here = False
        style = (AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskClosable
                 | AppKit.NSWindowStyleMaskMiniaturizable | AppKit.NSWindowStyleMaskResizable)
        kinds = ((AppKit.NSWindowCloseButton, "performClose:"), (AppKit.NSWindowMiniaturizeButton, None),  # not from full screen
                 (AppKit.NSWindowZoomButton, "toggleFullScreen:"))
        for i, (kind, action) in enumerate(kinds):
            b = AppKit.NSWindow.standardWindowButton_forStyleMask_(kind, style)
            b.setFrameOrigin_((3 + 23 * i, round((self.frame().size.height - b.frame().size.height) / 2)))
            b.setTarget_(window)
            b.setAction_(action)
            b.setEnabled_(bool(action))
            self.addSubview_(b)
        self.addTrackingArea_(AppKit.NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            self.bounds(), AppKit.NSTrackingMouseEnteredAndExited | AppKit.NSTrackingActiveAlways
            | AppKit.NSTrackingInVisibleRect, self, None))
        return self

    def _mouseInGroup_(self, _button):  # the buttons ask: they show their signs while the pointer is at any of them
        return self.here
    _mouseInGroup_ = objc.selector(_mouseInGroup_, selector=b"_mouseInGroup:", signature=b"Z@:@")

    def mouseEntered_(self, _event):
        self.pointer(True)

    def mouseExited_(self, _event):
        self.pointer(False)

    @objc.python_method
    def pointer(self, here):
        self.here = here
        for b in self.subviews():  # they keep their picture until something of theirs changes
            on = b.isEnabled()
            b.setEnabled_(not on)
            b.setEnabled_(on)


class Tex2LDrawFullScreen(AppKit.NSObject):
    """The window in full screen, under a menu bar that stays."""

    @objc.python_method
    def start(self, window, tell):
        self.window, self.tell, self.buttons, self.timer, self.over = window, tell, None, None, None
        for name, what in ((AppKit.NSWindowDidEnterFullScreenNotification, "entered:"),
                           (AppKit.NSWindowWillExitFullScreenNotification, "leaving:")):
            AppKit.NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(self, what, name, window)
        return self

    def entered_(self, _note):
        self.tick_(None)
        self.timer = AppKit.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.5, self, "tick:", None, True)  # the title strip is made some time after the start

    def leaving_(self, _note):
        if self.timer:
            self.timer.invalidate()
        if self.buttons:
            self.buttons.removeFromSuperview()
        self.timer = self.buttons = self.over = None
        self.title(False)
        self.tell(False, 0)

    def tick_(self, _timer):
        bar = AppKit.NSApp.mainMenu()
        # macOS can be set to hide the bar in full screen (System Settings); then all is as macOS has it
        if AppKit.NSApp.currentSystemPresentationOptions() & AppKit.NSApplicationPresentationAutoHideMenuBar or bar is None:
            return
        self.title(True)
        # what the bar covers of the window: nothing on a screen with a camera in it, where it starts below the bar
        screen, window = self.window.screen().frame(), self.window.frame()
        over = max(0, window.origin.y + window.size.height - (screen.origin.y + screen.size.height - bar.menuBarHeight()))
        if over != self.over:
            self.over = over
            self.tell(True, over)
        if self.buttons is None:
            view = self.window.contentView()
            self.buttons = Tex2LDrawButtons.alloc().initWithFrame_(((0, 0), BUTTONS)).fill(self.window)
            view.addSubview_(self.buttons)
        view, y = self.buttons.superview(), over + (TOP_ROW - BUTTONS[1]) / 2
        self.buttons.setFrameOrigin_((12, y if view.isFlipped() else view.frame().size.height - y - BUTTONS[1]))

    @objc.python_method
    def title(self, hide):
        """The title strip, a window of its own in full screen: its contents hidden, and clicks go through."""
        for w in AppKit.NSApp.windows():
            if not str(w.className()).endswith("NSToolbarFullScreenWindow") or w.ignoresMouseEvents() == hide:
                continue
            if w.contentView():
                w.contentView().setHidden_(hide)
            w.setOpaque_(not hide)
            if hide:
                w.setBackgroundColor_(AppKit.NSColor.clearColor())
            w.setIgnoresMouseEvents_(hide)


class MacMenus:
    """pywebview's js_api on a Mac: the page calls pywebview.api.menus([[name, entries], ...])."""

    def __init__(self):
        self._window = self._delegate = self._full = None  # underscored: not for the page

    def menus(self, menus: list) -> None:
        AppHelper.callAfter(self._set, menus)

    def _js(self, code: str) -> None:
        # evaluate_js waits for the page, which the main thread has to keep going for
        threading.Thread(target=self._window.evaluate_js, args=(code,), daemon=True).start()

    def _run(self, what: str) -> None:
        self._js(f"macPick({json.dumps(what)})")

    def _set(self, menus: list) -> None:
        bar = AppKit.NSApp.mainMenu()
        if bar is None:
            return
        if self._delegate is None:
            self._delegate = Tex2LDrawMenus.alloc().init().start(self._run)
            # macOS's own setting for a menu bar that stays in full screen, for this app only; as a default it
            # gives way to what is chosen in System Settings.
            AppKit.NSUserDefaults.standardUserDefaults().registerDefaults_({"AppleMenuBarVisibleInFullscreen": True})
            self._full = Tex2LDrawFullScreen.alloc().init().start(
                self._window.native, lambda on, over: self._js(f"macFull({json.dumps(on)}, {over})"))
        d = self._delegate
        d.menus = {name: entries for name, entries in menus}
        app, names = bar.itemAtIndex_(0).submenu(), [name for name, _ in menus if name != "app"]
        app.setAutoenablesItems_(False)
        for item in list(app.itemArray()):  # About, Hide and Quit say the program's file name when run from source
            verb = str(item.title()).split(" ")[0]
            if verb in ("About", "Hide", "Quit") and item.title() != "Hide Others":
                item.setTitle_(f"{verb} {NAME}")
            if item.tag() == 1:  # ours, from last time
                app.removeItem_(item)
        for i, e in enumerate(d.menus.get("app", ())):
            d.add(app, e, i + 1)
            app.itemAtIndex_(i + 1).setTag_(1)
        there = [bar.itemAtIndex_(i).submenu() for i in range(1, bar.numberOfItems())]
        if [str(m.title()) for m in there] == names:
            for m in there:  # filled now, not only when it opens: a key is looked up in what is there
                if str(m.title()) not in d.open:
                    d.fill(m)
            return
        while bar.numberOfItems() > 1:
            bar.removeItemAtIndex_(1)
        for name in names:
            menu = AppKit.NSMenu.alloc().initWithTitle_(name)
            menu.setAutoenablesItems_(False)
            menu.setDelegate_(d)
            d.fill(menu)
            item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(name, None, "")
            item.setSubmenu_(menu)
            bar.addItem_(item)
            if name == "Help":  # with the search field macOS puts there
                AppKit.NSApp.setHelpMenu_(menu)
