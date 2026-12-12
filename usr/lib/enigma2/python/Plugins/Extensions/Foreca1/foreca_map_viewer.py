#!/usr/bin/env python
# -*- coding: UTF-8 -*-
# Copyright (c) @Lululla 2026
# foreca_map_viewer.py - Foreca map viewer with OSM background and Foreca
# tiles overlay

import requests
from datetime import datetime
from threading import Thread
from os.path import exists, join
from os import makedirs, listdir, remove
from math import log, tan, pi, radians, cos

from enigma import getDesktop
from twisted.internet import reactor

from Screens.Screen import Screen
from Screens.HelpMenu import HelpableScreen
from Components.ActionMap import HelpableActionMap
from Components.Pixmap import Pixmap
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from PIL import Image

from .map_legend import MapLegendOverlay, MapLegendOverlayImage
from . import tile_engine
from . import (
    _,
    DEBUG,
    CACHE_BASE,
    load_skin_for_class,
    apply_global_theme,
    HEADERS,
    OSM_HEADERS,
    enforce_cache_limit
)

TILE_SIZE = 256
DOWNLOAD_WORKERS = 6
OSM_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"

# OSM Tile Cache Directory
OSM_CACHE_DIR = join(CACHE_BASE, "osm")
if not exists(OSM_CACHE_DIR):
    makedirs(OSM_CACHE_DIR)


class ForecaMapViewer(Screen, HelpableScreen):
    def __init__(self, session, api, layer, unit_system='metric', region='eu'):
        self.skin = load_skin_for_class(ForecaMapViewer)
        Screen.__init__(self, session)
        HelpableScreen.__init__(self)

        self.api = api
        self.layer = layer
        self.layer_id = layer['id']
        self.layer_title = layer.get('title', 'Map')
        self.unit_system = unit_system
        self.region = region.lower()

        self.setTitle(f"Foreca: {self.layer_title}")

        # Get layer extent if available
        extent = layer.get('extent', {})
        if extent and 'minLat' in extent and 'maxLat' in extent and 'minLon' in extent and 'maxLon' in extent:
            self.center_lat = (
                extent['minLat'] + extent['maxLat']) / 2.0
            self.center_lon = (
                extent['minLon'] + extent['maxLon']) / 2.0
            self.min_zoom = extent.get('minZoom', 2)
            self.max_zoom = extent.get('maxZoom', 21)
            if DEBUG:
                print(f"[ForecaMapViewer] Layer extent: {extent}")
        else:
            # Fallback to known coordinates (Europe)
            self.center_lat = 50.0
            self.center_lon = 10.0
            self.min_zoom = 2
            self.max_zoom = 21
            if DEBUG:
                print("[ForecaMapViewer] No extent, using default center (50,10)")

        # Grid based on screen resolution
        desktop = getDesktop(0)
        self.screen_w = desktop.size().width()
        self.screen_h = desktop.size().height()
        if self.screen_h <= 720:
            self.grid_cols = 5
            self.grid_rows = 3
        elif self.screen_h <= 1080:
            self.grid_cols = 5
            self.grid_rows = 5
        else:
            self.grid_cols = 7
            self.grid_rows = 7

        self.map_w = self.grid_cols * TILE_SIZE
        self.map_h = self.grid_rows * TILE_SIZE

        # Initial Zoom
        self.zoom_level = 4
        self.zoom_level = max(
            self.min_zoom, min(
                self.max_zoom, self.zoom_level))

        # Timestamps layer
        self.timestamps = layer.get('times', {}).get('available', [])
        self.current_time_index = layer.get('times', {}).get('current', 0)

        self._downloading = False
        self._pending_refresh = False
        self._closed = False

        self["map"] = Pixmap()
        self["title"] = Label(self.layer_title)
        self["layerinfo"] = Label("")
        self["time"] = Label(_("Loading..."))
        self["info"] = Label(_("Use ←/→/↑/↓ to move | OK to exit"))
        self["osm_attribution"] = Label(
            "© OpenStreetMap contributors, Style: OpenRailwayMap CC-BY-SA 2.0"
        )
        self['key_red'] = StaticText(_("Exit"))
        self['key_green'] = StaticText(_("Zoom+"))
        self['key_yellow'] = StaticText(_("Zoom-"))
        self['key_blue'] = StaticText()
        self['zoom_label'] = Label(_("Zoom: ") + str(self.zoom_level))
        self["background_plate"] = Label("")
        self["selection_overlay"] = Label("")
        # self.legend = self.session.instantiateDialog(
        # MapLegendOverlay, 'precip')
        # self.legend_active = False
        self.legend = None
        self.legend_active = False
        self["actions"] = HelpableActionMap(
            self, "ForecaActions",
            {
                "cancel": (self.handle_cancel, _("Exit / Close legend")),
                "red": (self.handle_red, _("Exit / Close legend")),
                "ok": (self.handle_ok, _("Close legend")),
                "left": (self.pan_left, _("Pan left")),
                "right": (self.pan_right, _("Pan right")),
                "up": (self.pan_up, _("Pan up")),
                "down": (self.pan_down, _("Pan down")),
                "pageUp": (self.prev_time, _("Previous time")),
                "pageDown": (self.next_time, _("Next time")),
                "green": (self.zoom_in, _("Zoom+")),
                "yellow": (self.zoom_out, _("Zoom-")),
                "nextBouquet": (self.zoom_in, _("Zoom+")),
                "prevBouquet": (self.zoom_out, _("Zoom-")),
                "showEventInfo": (self.toggle_legend, _("Toggle legend")),
            },
            -1
        )

        self.clear_cache()
        self.widget_width = 1819
        self.widget_height = 853
        self.onLayoutFinish.append(self.get_widget_size)
        self.onLayoutFinish.append(self._apply_theme)
        self.onLayoutFinish.append(self.load_current_tile)
        self.onClose.append(self._mark_closed)
        self.onClose.append(self.clear_cache)

        self.onLayoutFinish.append(self._create_legend)

    def _mark_closed(self):
        self._closed = True

    def _create_legend(self):
        if self.legend is None:
            self.legend = self.session.instantiateDialog(
                MapLegendOverlay, 'precip')

    def _apply_theme(self):
        apply_global_theme(self)

    def handle_cancel(self):
        if self.legend_active:
            self.legend.hide()
            self.legend_active = False
        else:
            self.exit()

    def handle_red(self):
        self.handle_cancel()

    def handle_ok(self):
        if self.legend_active:
            self.legend.hide()
            self.legend_active = False

    def exit(self):
        if self.legend:
            self.session.deleteDialog(self.legend)
            self.legend = None
        self.close()

    def get_widget_size(self):
        if "map" in self and self["map"].instance:
            size = self["map"].instance.size()
            self.widget_width = size.width()
            self.widget_height = size.height()
            if DEBUG:
                print(
                    f"[ForecaMapViewer] Widget size: {self.widget_width}x{self.widget_height}")

    def clear_cache(self):
        """Remove the composed images only. OSM base tiles (osm_*) do not
        change and are kept between sessions (size bounded by
        enforce_cache_limit): deleting them made every opening slow."""
        try:
            if exists(OSM_CACHE_DIR):
                for f in listdir(OSM_CACHE_DIR):
                    if f.startswith("osm_"):
                        continue
                    if f.endswith('.png') or f.endswith('.jpg'):
                        remove(join(OSM_CACHE_DIR, f))
                if DEBUG:
                    print("[ForecaMapViewer] Cache cleaned (OSM tiles kept)")
        except Exception as e:
            print(f"[ForecaMapViewer] Error cleaning cache: {e}")

    def latlon_to_tile(self, lat, lon, zoom):
        lat_rad = radians(lat)
        n = 2.0 ** zoom
        x = int((lon + 180.0) / 360.0 * n)
        y = int((1.0 - log(tan(lat_rad) + 1.0 / cos(lat_rad)) / pi) / 2.0 * n)
        return x, y

    def download_tile(self, url, prefix=''):
        """Download a tile with appropriate headers (cached)."""
        headers = OSM_HEADERS if tile_engine.is_osm_url(url) else HEADERS
        return tile_engine.download_tile(
            url, OSM_CACHE_DIR, prefix or "tile", headers,
            log_tag="[ForecaMapViewer]")

    def get_foreca_tile(self, x, y, z, timestamp):
        return self.api.get_tile(
            self.layer_id,
            timestamp,
            z,
            x, y,
            self.unit_system
        )

    def load_current_tile(self):
        if self._closed:
            return
        if self._downloading:
            # Keep the last request (zoom/pan/time pressed while loading):
            # it runs as soon as the current download ends.
            self._pending_refresh = True
            return
        self._downloading = True
        self._pending_refresh = False

        if not self.timestamps:
            now = datetime.utcnow().strftime("%d.%m.%YT%H:%M:%SZ")
            self.timestamps = [now]
            self.current_time_index = 0
            self["time"].setText(_("Using current time"))

        if self.current_time_index >= len(self.timestamps):
            self.current_time_index = 0

        timestamp = self.timestamps[self.current_time_index]
        try:
            dt = datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ")
            display_time = dt.strftime("%d.%m.%Y %H:%M UTC")
        except BaseException:
            display_time = timestamp

        self["time"].setText(f"{display_time}")
        self["zoom_label"].setText(f"Zoom: {self.zoom_level}")
        self["info"].setText(_("Downloading tiles..."))
        self.download_tile_grid_async(timestamp)

    def download_legend(self):
        """
        Download the legend image for the current layer.
        Returns path to the downloaded image, or None if failed.
        """
        token = self.api.get_token()
        if not token:
            return None

        # Determine color scheme based on unit system
        if hasattr(self, 'unit_system'):
            if self.unit_system == 'metric':
                colorscheme = 'default'
            else:
                # For temperature layer (id=2), use fahrenheit scheme
                if self.layer_id == 2:
                    colorscheme = 'temp-fahrenheit-noalpha'
                else:
                    colorscheme = 'default'
        else:
            colorscheme = 'default'

        # Build URL
        url = f"https://{self.api.map_server}/api/v1/legend/{colorscheme}/{self.layer_id}"
        params = {"token": token}

        # Cache file
        cache_key = f"legend_{self.layer_id}_{colorscheme}.png"
        cache_file = join(CACHE_BASE, cache_key)

        if exists(cache_file):
            return cache_file

        try:
            response = requests.get(
                url, params=params, headers=OSM_HEADERS, timeout=10)
            if response.status_code == 200:
                with open(cache_file, 'wb') as f:
                    f.write(response.content)
                return cache_file
            else:
                if DEBUG:
                    print(
                        f"[ForecaMapViewer] Legend download error: {response.status_code}")
        except Exception as e:
            print(f"[ForecaMapViewer] Legend exception: {e}")
        return None

    def toggle_legend(self):
        if self.legend_active:
            if self.legend:
                self.legend.hide()
            self.legend_active = False
            return
        if getattr(self, "_legend_loading", False):
            return
        # The legend image is downloaded in a thread (first time only:
        # it is cached), the dialog is created on the GUI thread
        self._legend_loading = True
        self["info"].setText(_("Loading legend..."))

        def worker():
            path = None
            try:
                path = self.download_legend()
            except Exception as e:
                print(f"[ForecaMapViewer] legend error: {e}")
            reactor.callFromThread(self._show_legend, path)

        Thread(target=worker).start()

    def _show_legend(self, legend_path):
        self._legend_loading = False
        if self._closed:
            return
        # replace the previous dialog instead of leaking a new one each time
        if self.legend:
            try:
                self.legend.hide()
                self.session.deleteDialog(self.legend)
            except Exception:
                pass
            self.legend = None
        if legend_path:
            self.legend = self.session.instantiateDialog(
                MapLegendOverlayImage,
                layer_type='temp',
                image_path=legend_path
            )
        else:
            self.legend = self.session.instantiateDialog(
                MapLegendOverlay,
                layer_type='temp'
            )
        self.legend.show()
        self.legend_active = True
        self["info"].setText("")

    def download_tile_grid_async(self, timestamp):
        def download_thread():
            try:
                g = tile_engine.view_geometry(
                    self.center_lat, self.center_lon, self.zoom_level,
                    self.widget_width or 1819, self.widget_height or 853)
                z = g["zoom"]
                # One token request before the parallel downloads
                try:
                    self.api.get_token()
                except Exception as e:
                    print(f"[ForecaMapViewer] token error: {e}")
                jobs = []
                for col, row, x, y in g["tiles"]:
                    jobs.append(("osm", col, row, x, y))
                    jobs.append(("foreca", col, row, x, y))

                def fetch(job):
                    kind, col, row, x, y = job
                    if kind == "osm":
                        path = self.download_tile(
                            OSM_URL.format(z=z, x=x, y=y), prefix="osm")
                    else:
                        path = self.get_foreca_tile(x, y, z, timestamp)
                    if path and exists(path):
                        return kind, col, row, path
                    return None

                results = tile_engine.run_parallel(
                    fetch, jobs, DOWNLOAD_WORKERS,
                    should_stop=lambda: self._closed)
                if self._closed:
                    return
                osm_tiles = [(r[1], r[2], r[3]) for r in results
                             if r and r[0] == "osm"]
                foreca_tiles = [(r[1], r[2], r[3]) for r in results
                                if r and r[0] == "foreca"]
                enforce_cache_limit(OSM_CACHE_DIR, max_files=1500)
                if DEBUG:
                    print("[ForecaMapViewer] %d OSM, %d Foreca tiles" %
                          (len(osm_tiles), len(foreca_tiles)))
                if osm_tiles:
                    merged = self.merge_tile_grid(
                        osm_tiles, foreca_tiles, g["cols"], g["rows"],
                        g["crop"])
                    if merged:
                        reactor.callFromThread(self.show_map, merged)
                    else:
                        reactor.callFromThread(
                            lambda: self["info"].setText(_("Merge failed")))
                else:
                    reactor.callFromThread(
                        lambda: self["info"].setText(_("No OSM tiles")))
            except Exception as e:
                print(f"[ForecaMapViewer] download error: {e}")
                reactor.callFromThread(
                    lambda: self["info"].setText(_("Download error")))
            finally:
                reactor.callFromThread(self._reset_download_flag)

        Thread(target=download_thread).start()

    def _reset_download_flag(self):
        self._downloading = False
        if self._pending_refresh and not self._closed:
            self.load_current_tile()

    def merge_tile_grid(self, osm_tiles, foreca_tiles, cols=None, rows=None,
                        crop=None):
        try:
            # SVG tiles (wind layer) cannot be pasted: PNG only
            foreca_png = [t for t in foreca_tiles
                          if not t[2].lower().endswith('.svg')]
            out_path = join(
                OSM_CACHE_DIR,
                f"merged_{self.layer_id}_{self.zoom_level}.jpg")
            return tile_engine.compose(
                [osm_tiles, foreca_png],
                cols or self.grid_cols, rows or self.grid_rows, crop,
                out_path)
        except Exception as e:
            print(f"[ForecaMapViewer] merge error: {e}")
            return None

    def show_map(self, path):
        try:
            if not self.widget_width or not self.widget_height:
                self.get_widget_size()

            img = Image.open(path)
            if img.size == (self.widget_width, self.widget_height):
                self["map"].instance.setPixmapFromFile(path)
            elif hasattr(self, 'widget_width') and self.widget_width > 0:
                img = img.resize(
                    (self.widget_width,
                     self.widget_height),
                    Image.Resampling.LANCZOS)
                resized_path = path.replace('.jpg', '_widget.jpg')
                img.save(resized_path)
                self["map"].instance.setPixmapFromFile(resized_path)
            else:
                self["map"].instance.setPixmapFromFile(path)
            self["map"].instance.show()
            self["map"].instance.invalidate()
            self["info"].setText(_("Map loaded"))
        except Exception as e:
            print(f"[ForecaMapViewer] Error showing map: {e}")
            self["info"].setText(_("Error loading map"))

    def zoom_in(self):
        if self.zoom_level < self.max_zoom:
            self.zoom_level += 1
            self['zoom_label'].setText(_("Zoom: ") + str(self.zoom_level))
            self.load_current_tile()

    def zoom_out(self):
        if self.zoom_level > self.min_zoom:
            self.zoom_level -= 1
            self['zoom_label'].setText(_("Zoom: ") + str(self.zoom_level))
            self.load_current_tile()

    def prev_time(self):
        if len(self.timestamps) > 1:
            self.current_time_index = (
                self.current_time_index - 1) % len(self.timestamps)
            self.load_current_tile()

    def next_time(self):
        if len(self.timestamps) > 1:
            self.current_time_index = (
                self.current_time_index + 1) % len(self.timestamps)
            self.load_current_tile()

    """
    Adjust the base step
    The 0.5 value in the formula is empirical.
    You can adjust it to achieve the desired sensitivity.
    If you want the movement to be faster, increase the value;
    if you want it to be slower, decrease it.
    """

    def _get_pan_step(self):
        tile_size_lon = 360.0 / (2 ** self.zoom_level)
        step = tile_size_lon * 0.8
        if DEBUG:
            print(
                f"[ForecaMapViewer] _get_pan_step: zoom={self.zoom_level}, step={step:.4f}°")
        return step

    def pan_left(self):
        step = self._get_pan_step()
        new_lon = self.center_lon - step
        old_lon = self.center_lon

        if hasattr(self, 'layer_extent') and self.layer_extent:
            min_lon = self.layer_extent.get('minLon', -180)
            self.center_lon = max(min_lon, new_lon)
        else:
            self.center_lon = max(-180, min(180, new_lon))

        if DEBUG:
            print(
                f"[ForecaMapViewer] pan_left: old={old_lon:.4f}, new={self.center_lon:.4f}, step={step:.4f}")
        self.load_current_tile()

    def pan_right(self):
        step = self._get_pan_step()
        new_lon = self.center_lon + step
        old_lon = self.center_lon

        if hasattr(self, 'layer_extent') and self.layer_extent:
            max_lon = self.layer_extent.get('maxLon', 180)
            self.center_lon = min(max_lon, new_lon)
        else:
            self.center_lon = max(-180, min(180, new_lon))

        if DEBUG:
            print(
                f"[ForecaMapViewer] pan_right: old={old_lon:.4f}, new={self.center_lon:.4f}, step={step:.4f}")
        self.load_current_tile()

    def pan_up(self):
        step = self._get_pan_step() * 2
        new_lat = self.center_lat + step
        old_lat = self.center_lat
        self.center_lat = min(90, new_lat)
        if DEBUG:
            print(
                f"[ForecaMapViewer] pan_up: old={old_lat:.4f}, new={self.center_lat:.4f}, step={step:.4f}")
        self.load_current_tile()

    def pan_down(self):
        step = self._get_pan_step() * 2
        new_lat = self.center_lat - step
        old_lat = self.center_lat
        self.center_lat = max(-90, new_lat)
        if DEBUG:
            print(
                f"[ForecaMapViewer] pan_down: old={old_lat:.4f}, new={self.center_lat:.4f}, step={step:.4f}")
        self.load_current_tile()
