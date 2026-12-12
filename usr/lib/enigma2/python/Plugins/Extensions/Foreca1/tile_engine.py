#!/usr/bin/env python
# -*- coding: UTF-8 -*-
# Copyright (c) @Lululla 2026
# tile_engine.py - shared helpers for the slippy-map viewers
# (RainViewer, Foreca API maps, Foreca SVG maps)
#
#  * view_geometry(): the tiles that cover exactly the map widget, centred
#    on a lat/lon, plus the crop box -> no stretching, no resize
#  * download_tile(): cached download, atomic write, OSM connection limit
#  * run_parallel(): small thread pool, results in input order
#  * compose(): paste tile layers and crop to the widget size

import hashlib
from concurrent.futures import ThreadPoolExecutor
from math import cos, floor, log, pi, radians, tan
from os import remove, rename
from os.path import exists, join
from threading import BoundedSemaphore

import requests

TILE_SIZE = 256
MAX_LAT = 85.0
DEFAULT_WORKERS = 6
# OpenStreetMap tile usage policy: keep the number of parallel connections
# low. Shared by every viewer of the plugin.
OSM_SEMAPHORE = BoundedSemaphore(2)


def is_osm_url(url):
    return 'openstreetmap.org' in url or 'openrailwaymap.org' in url


def view_geometry(center_lat, center_lon, zoom, width, height):
    """Tiles covering a width x height view centred on (lat, lon).

    Returns a dict:
      zoom, cols, rows,
      tiles: [(col, row, x, y)]  col/row in the composed grid, x/y tile ids
      crop:  (left, top, right, bottom) in the composed grid pixels
    Rows outside the world (polar areas) are skipped and stay black,
    columns wrap around the date line.
    """
    n = 2 ** zoom
    w = max(1, int(width))
    h = max(1, int(height))
    lat = max(-MAX_LAT, min(MAX_LAT, float(center_lat)))
    lat_rad = radians(lat)
    px = (float(center_lon) + 180.0) / 360.0 * n * TILE_SIZE
    py = (1.0 - log(tan(lat_rad) + 1.0 / cos(lat_rad)) / pi) / 2.0 \
        * n * TILE_SIZE
    left, top = px - w / 2.0, py - h / 2.0
    tx0, ty0 = int(floor(left / TILE_SIZE)), int(floor(top / TILE_SIZE))
    tx1 = int(floor((left + w - 1) / TILE_SIZE))
    ty1 = int(floor((top + h - 1) / TILE_SIZE))
    tiles = []
    for ty in range(ty0, ty1 + 1):
        if ty < 0 or ty >= n:
            continue
        for tx in range(tx0, tx1 + 1):
            tiles.append((tx - tx0, ty - ty0, tx % n, ty))
    crop_x = int(round(left - tx0 * TILE_SIZE))
    crop_y = int(round(top - ty0 * TILE_SIZE))
    return {
        "zoom": zoom,
        "cols": tx1 - tx0 + 1,
        "rows": ty1 - ty0 + 1,
        "tiles": tiles,
        "crop": (crop_x, crop_y, crop_x + w, crop_y + h),
    }


def tile_cache_path(cache_dir, url, prefix="tile", ext="png"):
    digest = hashlib.md5((prefix + url).encode()).hexdigest()
    return join(cache_dir, "%s_%s.%s" % (prefix, digest, ext))


def download_tile(url, cache_dir, prefix="tile", headers=None, timeout=8,
                  log_tag="[TileEngine]"):
    """Return the cached file for `url`, downloading it if needed."""
    cache_file = tile_cache_path(cache_dir, url, prefix)
    if exists(cache_file):
        return cache_file
    try:
        if is_osm_url(url):
            with OSM_SEMAPHORE:
                r = requests.get(url, headers=headers, timeout=timeout)
        else:
            r = requests.get(url, headers=headers, timeout=timeout)
        if r.status_code == 200 and r.content:
            tmp = cache_file + ".part"
            with open(tmp, "wb") as f:
                f.write(r.content)
            rename(tmp, cache_file)
            return cache_file
        print("%s HTTP %s for %s" % (log_tag, r.status_code, url))
    except Exception as e:
        print("%s download error %s: %s" % (log_tag, url, e))
        try:
            if exists(cache_file + ".part"):
                remove(cache_file + ".part")
        except OSError:
            pass
    return None


def run_parallel(func, items, workers=DEFAULT_WORKERS, should_stop=None):
    """func(item) for every item in a thread pool; results in input order.
    When should_stop() becomes True the remaining items return None."""
    def guarded(item):
        if should_stop and should_stop():
            return None
        try:
            return func(item)
        except Exception as e:
            print("[TileEngine] job error:", e)
            return None

    items = list(items)
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(items)))) \
            as pool:
        return list(pool.map(guarded, items))


def compose(layers, cols, rows, crop, out_path, quality=90):
    """Paste tile layers (lists of (col, row, png_path), bottom first) on a
    black canvas, crop to the view and save as JPEG. Returns out_path."""
    from PIL import Image
    canvas = Image.new("RGBA", (cols * TILE_SIZE, rows * TILE_SIZE),
                       (0, 0, 0, 255))
    for layer in layers:
        for col, row, path in layer:
            try:
                tile = Image.open(path).convert("RGBA")
            except Exception as e:
                print("[TileEngine] bad tile %s: %s" % (path, e))
                continue
            canvas.paste(tile, (col * TILE_SIZE, row * TILE_SIZE), tile)
    if crop:
        canvas = canvas.crop(crop)
    canvas.convert("RGB").save(out_path, "JPEG", quality=quality)
    return out_path
