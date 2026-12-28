#!/usr/bin/env python
# -*- coding: UTF-8 -*-
# Copyright (c) @Lululla 2026
# overlay.py - Small temperature overlay on top of TV
#
# The position is user-defined (Menu > Temperature Overlay > Position):
#   1-9      quick positions, like a phone keypad (1 = top left,
#            3 = top right, 5 = centre, 7 = bottom left, 9 = bottom right)
#   arrows   fine movement
#   OK/GREEN save, EXIT/RED cancel
# It is stored as a fraction of the screen, so it survives a change of
# resolution (HD / FHD / WQHD).

import json
from os.path import exists, join
from threading import Thread
from enigma import eTimer, getDesktop, ePoint
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Pixmap import Pixmap

from . import _, SYSTEM_DIR, DEBUG, PLUGIN_PATH, get_icon_path, set_pixmap

OVERLAY_ENABLED_FILE = join(SYSTEM_DIR, "overlay_enabled.cfg")
OVERLAY_TEMP_FILE = join(SYSTEM_DIR, "overlay_temp.txt")
OVERLAY_POS_FILE = join(SYSTEM_DIR, "overlay_pos.cfg")

# FHD reference sizes, scaled to the current desktop
# Layout:  [icon] +12°C
#                 City name
_BASE_W, _BASE_H, _BASE_FONT, _BASE_MARGIN = 300, 72, 32, 15
_BASE_ICON, _BASE_CITY_FONT = 60, 21
# The overlay refreshes the weather by itself (the plugin only writes it
# when it is opened): current weather of the last city seen, every 30 min
AUTO_REFRESH_MS = 30 * 60 * 1000

_overlay_screen = None
_overlay_session = None


def _desktop_size():
    size = getDesktop(0).size()
    return size.width(), size.height()


def _overlay_geometry():
    """(width, height, font size, margin) for the current resolution."""
    dw, _dh = _desktop_size()
    f = dw / 1920.0
    return (int(round(_BASE_W * f)), int(round(_BASE_H * f)),
            max(14, int(round(_BASE_FONT * f))),
            int(round(_BASE_MARGIN * f)))


def preset_position(key):
    """Keypad-like preset (1..9) -> (x, y) in pixels."""
    dw, dh = _desktop_size()
    ow, oh, _font, m = _overlay_geometry()
    col = (key - 1) % 3
    row = (key - 1) // 3
    x = (m, (dw - ow) // 2, dw - ow - m)[col]
    y = (m, (dh - oh) // 2, dh - oh - m)[row]
    return x, y


def _clamp(x, y):
    dw, dh = _desktop_size()
    ow, oh, _font, _m = _overlay_geometry()
    return (max(0, min(dw - ow, int(x))), max(0, min(dh - oh, int(y))))


def load_position():
    """Saved position in pixels; default bottom-right (key 9): the top
    corners are where channel logos usually are."""
    dw, dh = _desktop_size()
    try:
        with open(OVERLAY_POS_FILE, "r") as f:
            fx, fy = (float(v) for v in f.read().strip().split(","))
        return _clamp(fx * dw, fy * dh)
    except Exception:
        return preset_position(9)


def save_position(x, y):
    dw, dh = _desktop_size()
    try:
        with open(OVERLAY_POS_FILE, "w") as f:
            f.write("%.5f,%.5f" % (float(x) / dw, float(y) / dh))
    except Exception as e:
        print(f"[Foreca1] overlay position write error: {e}")


def is_enabled():
    """True if the user turned the overlay on."""
    if not exists(OVERLAY_ENABLED_FILE):
        return False
    try:
        with open(OVERLAY_ENABLED_FILE, "r") as f:
            return f.read().strip() == "1"
    except Exception:
        return False


def set_enabled(value):
    """Persist the on/off state to disk."""
    try:
        with open(OVERLAY_ENABLED_FILE, "w") as f:
            f.write("1" if value else "0")
    except Exception as e:
        if DEBUG:
            print(f"[Foreca1] overlay state write error: {e}")
    refresh()


def _read_data():
    """{'temp', 'city', 'symbol', 'loc'} from the data file. Accepts the
    old format too (temperature only)."""
    if not exists(OVERLAY_TEMP_FILE):
        return {}
    try:
        with open(OVERLAY_TEMP_FILE, "r") as f:
            content = f.read().strip()
    except Exception:
        return {}
    if not content:
        return {}
    try:
        data = json.loads(content)
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    return {"temp": content}


def _read_temp():
    return _read_data().get("temp") or None


def write_temperature(text, city=None, symbol=None, location_id=None):
    """Called by the main screen after each weather refresh (today only).
    city / symbol (e.g. 'd200') / location_id are optional; when omitted
    the previous values are kept."""
    data = _read_data()
    data["temp"] = str(text)
    if city is not None:
        data["city"] = city
    if symbol is not None:
        data["symbol"] = symbol
    if location_id is not None:
        data["loc"] = str(location_id)
    try:
        with open(OVERLAY_TEMP_FILE, "w") as f:
            json.dump(data, f)
    except Exception as e:
        if DEBUG:
            print(f"[Foreca1] overlay temp write error: {e}")
    refresh()


def _fetch_current(location_id):
    """Network part of the auto refresh (runs in a thread)."""
    from .foreca_weather_api import ForecaFreeAPI
    from .unit_manager import UnitManager
    units = UnitManager(PLUGIN_PATH)
    current = ForecaFreeAPI(units).get_current_weather(location_id)
    if not current:
        return None
    val, unit = units.convert_temperature(float(current.temp))
    return "{}{}".format(int(val), unit), current.condition


def refresh():
    """Force an immediate overlay redraw (called after toggle or update)."""
    if _overlay_screen is not None:
        try:
            _overlay_screen._refresh()
        except Exception:
            pass


def get_overlay_screen():
    return _overlay_screen


class TempOverlay(Screen):
    """Small always-on-top overlay: weather icon, temperature, city."""

    def __init__(self, session):
        ov_w, ov_h, font, _m = _overlay_geometry()
        f = getDesktop(0).size().width() / 1920.0
        pad = max(3, int(round(6 * f)))
        icon = int(round(_BASE_ICON * f))
        text_x = pad + icon + pad
        text_w = ov_w - text_x - pad
        temp_h = int(round(ov_h * 0.56))
        city_h = ov_h - temp_h - pad // 2
        city_font = max(12, int(round(_BASE_CITY_FONT * f)))
        radius = max(4, int(round(12 * f)))
        x, y = load_position()
        self.skin = f"""
        <screen name="TempOverlay"
                position="{x},{y}"
                size="{ov_w},{ov_h}"
                flags="wfNoBorder"
                backgroundColor="transparent">
            <widget name="overlay_bg" position="0,0" size="{ov_w},{ov_h}"
                    zPosition="0" backgroundColor="#40000000"
                    cornerRadius="{radius}" />
            <widget name="overlay_icon"
                    position="{pad},{(ov_h - icon) // 2}"
                    size="{icon},{icon}" zPosition="2" scale="1"
                    alphatest="blend" transparent="1" />
            <widget name="overlay_temp"
                    position="{text_x},0"
                    size="{text_w},{temp_h}"
                    valign="bottom"
                    halign="left"
                    zPosition="1"
                    font="Regular;{font}"
                    foregroundColor="#00ffd700"
                    backgroundColor="#40000000"
                    transparent="1"
                    noWrap="1"
                    shadowColor="black"
                    shadowOffset="-2,-2"/>
            <widget name="overlay_city"
                    position="{text_x},{temp_h}"
                    size="{text_w},{city_h}"
                    valign="top"
                    halign="left"
                    zPosition="1"
                    font="Regular;{city_font}"
                    foregroundColor="#00e8e8e8"
                    backgroundColor="#40000000"
                    transparent="1"
                    noWrap="1"
                    shadowColor="black"
                    shadowOffset="-1,-1"/>
        </screen>
        """
        Screen.__init__(self, session)
        self["overlay_bg"] = Label("")
        self["overlay_icon"] = Pixmap()
        self["overlay_temp"] = Label("")
        self["overlay_city"] = Label("")
        self._icon_shown = None
        self._fetching = False
        self._auto_timer = eTimer()
        self._auto_timer.callback.append(self._auto_refresh)
        self._auto_timer.start(AUTO_REFRESH_MS)
        self.force_visible = False  # True while the position is edited
        self._timer = eTimer()
        self._timer.callback.append(self._refresh)
        # Defer the first show/hide until Enigma2 has fully attached
        # the dialog to the GUI layer. Calling _refresh() directly in
        # __init__ is too early at session start: the widget is created
        # but show() has no effect, so the overlay stays hidden even
        # when the enabled file contains "1".
        self._init_timer = eTimer()
        self._init_timer.callback.append(self._initial_refresh)
        self._init_timer.start(2500, True)  # 2.5 s, one shot
        self._timer.start(60000)

    def _initial_refresh(self):
        self._refresh()
        # fresh data right after boot, then every AUTO_REFRESH_MS
        self._auto_refresh()

    def move_to(self, x, y):
        x, y = _clamp(x, y)
        if self.instance:
            self.instance.move(ePoint(x, y))
        return x, y

    def position(self):
        if self.instance:
            p = self.instance.position()
            return p.x(), p.y()
        return load_position()

    def _refresh(self):
        # Redraw only what changed: on OpenPLi every show()/setText() on the
        # always-on-top dialog repaints it over the TV picture (flicker).
        data = _read_data()
        temp = data.get("temp") or "--"
        city = data.get("city") or ""
        if temp != self["overlay_temp"].getText():
            self["overlay_temp"].setText(temp)
        if city != self["overlay_city"].getText():
            self["overlay_city"].setText(city)
        self._set_icon(data.get("symbol"))
        visible = bool(self.force_visible or is_enabled())
        if visible != getattr(self, "_visible", None):
            self._visible = visible
            if visible:
                self.show()
            else:
                self.hide()

    def _set_icon(self, symbol):
        path = get_icon_path("%s.png" % symbol) if symbol else None
        if path == self._icon_shown:
            return
        self._icon_shown = path
        try:
            if path and self["overlay_icon"].instance:
                set_pixmap(self["overlay_icon"], path)
                self["overlay_icon"].show()
            else:
                self["overlay_icon"].hide()
        except Exception as e:
            if DEBUG:
                print(f"[Foreca1] overlay icon error: {e}")

    def _auto_refresh(self):
        """Update the current weather of the last city (overlay enabled
        only, network in a thread)."""
        if self._fetching or not is_enabled():
            return
        loc = _read_data().get("loc")
        if not loc:
            return
        self._fetching = True

        def worker():
            result = None
            try:
                result = _fetch_current(loc)
            except Exception as e:
                print(f"[Foreca1] overlay auto refresh error: {e}")
            from twisted.internet import reactor
            reactor.callFromThread(self._auto_done, loc, result)

        Thread(target=worker).start()

    def _auto_done(self, loc, result):
        self._fetching = False
        # The user may have opened another city meanwhile: keep it
        if result and _read_data().get("loc") == loc:
            write_temperature(result[0], symbol=result[1])


class OverlayPositioner(Screen):
    """Move the temperature overlay with the remote control."""

    def __init__(self, session):
        dw, dh = _desktop_size()
        f = dw / 1920.0
        w, h = int(900 * f), int(150 * f)
        fs1 = max(14, int(30 * f))
        self.skin = f"""
        <screen name="OverlayPositioner" position="center,center"
                size="{w},{h}" flags="wfNoBorder" backgroundColor="#30000000">
            <widget name="help" position="{int(20 * f)},{int(10 * f)}"
                    size="{w - int(40 * f)},{h - int(20 * f)}"
                    font="Regular;{fs1}" halign="center" valign="center"
                    foregroundColor="#00ffffff" transparent="1" />
        </screen>
        """
        Screen.__init__(self, session)
        self["help"] = Label(
            _("Overlay position") + "\n" +
            _("1-9: quick position   Arrows: move") + "\n" +
            _("OK: save   EXIT: cancel"))
        self.step = max(4, int(round(20 * f)))
        self.overlay = get_overlay_screen()
        self.start_pos = self.overlay.position() if self.overlay else None
        self["actions"] = ActionMap(
            ["ForecaActions"],
            {
                "left": lambda: self._nudge(-self.step, 0),
                "leftRepeated": lambda: self._nudge(-self.step, 0),
                "right": lambda: self._nudge(self.step, 0),
                "rightRepeated": lambda: self._nudge(self.step, 0),
                "up": lambda: self._nudge(0, -self.step),
                "down": lambda: self._nudge(0, self.step),
                "ok": self.save,
                "green": self.save,
                "cancel": self.cancel,
                "red": self.cancel,
                "1": lambda: self._preset(1), "2": lambda: self._preset(2),
                "3": lambda: self._preset(3), "4": lambda: self._preset(4),
                "5": lambda: self._preset(5), "6": lambda: self._preset(6),
                "7": lambda: self._preset(7), "8": lambda: self._preset(8),
                "9": lambda: self._preset(9),
            },
            -1)
        self.onLayoutFinish.append(self._begin)

    def _begin(self):
        if self.overlay:
            self.overlay.force_visible = True
            self.overlay._refresh()
        else:
            self["help"].setText(
                _("The overlay is not active: restart the GUI after "
                  "enabling it."))

    def _nudge(self, dx, dy):
        if self.overlay:
            x, y = self.overlay.position()
            self.overlay.move_to(x + dx, y + dy)

    def _preset(self, key):
        if self.overlay:
            self.overlay.move_to(*preset_position(key))

    def _finish(self):
        if self.overlay:
            self.overlay.force_visible = False
            self.overlay._refresh()
        self.close()

    def save(self):
        if self.overlay:
            save_position(*self.overlay.position())
        self._finish()

    def cancel(self):
        if self.overlay and self.start_pos:
            self.overlay.move_to(*self.start_pos)
        self._finish()


def autostart(reason, **kwargs):
    """Called by Enigma2 at session start / end."""
    global _overlay_screen, _overlay_session

    if reason != 0:
        return

    session = kwargs.get("session")
    if session is None:
        if DEBUG:
            print("[Foreca1] overlay autostart: no session")
        return

    _overlay_session = session
    try:
        _overlay_screen = session.instantiateDialog(TempOverlay)
        if DEBUG:
            print("[Foreca1] overlay instantiated")
    except Exception as e:
        if DEBUG:
            print(f"[Foreca1] overlay autostart error: {e}")
