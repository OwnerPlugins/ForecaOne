#!/usr/bin/env python
# -*- coding: UTF-8 -*-
# Copyright (c) @Lululla 2026

from Tools.Directories import resolveFilename, SCOPE_PLUGINS
from Components.Language import language
from os.path import exists, join, dirname, isfile, getmtime
from enigma import getDesktop, gRGB
from skin import parseColor
from os import makedirs, environ, rmdir, walk, remove, listdir
import gettext
import codecs
import shutil
import re

# ============================================================
# CONFIGURATION IMPORTS FOR TRANSLATION ENGINE
# ============================================================
from Components.config import config, ConfigSubsection, ConfigBoolean, ConfigSelection

# Ensure config namespace exists (idempotent: do not recreate on re-import)
if not hasattr(config.plugins, 'foreca'):
    config.plugins.foreca = ConfigSubsection()

# Translation engine: False = gettext (local .po files), True = Google
# Translate
if not hasattr(config.plugins.foreca, 'translation_engine'):
    config.plugins.foreca.translation_engine = ConfigBoolean(default=False)

# Target language for Google Translate (ISO 639-1 codes)
# 'auto' means use system language
LANGUAGE_CHOICES = [
    ('auto', 'Auto (System Language)'),
    ('af', 'Afrikaans'),
    ('sq', 'Albanian'),
    ('am', 'Amharic'),
    ('ar', 'Arabic'),
    ('hy', 'Armenian'),
    ('az', 'Azerbaijani'),
    ('eu', 'Basque'),
    ('be', 'Belarusian'),
    ('bn', 'Bengali'),
    ('bs', 'Bosnian'),
    ('bg', 'Bulgarian'),
    ('ca', 'Catalan'),
    ('ceb', 'Cebuano'),
    ('ny', 'Chichewa'),
    ('zh-cn', 'Chinese (Simplified)'),
    ('zh-tw', 'Chinese (Traditional)'),
    ('co', 'Corsican'),
    ('hr', 'Croatian'),
    ('cs', 'Czech'),
    ('da', 'Danish'),
    ('nl', 'Dutch'),
    ('en', 'English'),
    ('eo', 'Esperanto'),
    ('et', 'Estonian'),
    ('tl', 'Filipino'),
    ('fi', 'Finnish'),
    ('fr', 'French'),
    ('fy', 'Frisian'),
    ('gl', 'Galician'),
    ('ka', 'Georgian'),
    ('de', 'German'),
    ('el', 'Greek'),
    ('gu', 'Gujarati'),
    ('ht', 'Haitian Creole'),
    ('ha', 'Hausa'),
    ('haw', 'Hawaiian'),
    ('iw', 'Hebrew'),
    ('hi', 'Hindi'),
    ('hmn', 'Hmong'),
    ('hu', 'Hungarian'),
    ('is', 'Icelandic'),
    ('ig', 'Igbo'),
    ('id', 'Indonesian'),
    ('ga', 'Irish'),
    ('it', 'Italian'),
    ('ja', 'Japanese'),
    ('jw', 'Javanese'),
    ('kn', 'Kannada'),
    ('kk', 'Kazakh'),
    ('km', 'Khmer'),
    ('rw', 'Kinyarwanda'),
    ('ko', 'Korean'),
    ('ku', 'Kurdish (Kurmanji)'),
    ('ky', 'Kyrgyz'),
    ('lo', 'Lao'),
    ('la', 'Latin'),
    ('lv', 'Latvian'),
    ('lt', 'Lithuanian'),
    ('lb', 'Luxembourgish'),
    ('mk', 'Macedonian'),
    ('mg', 'Malagasy'),
    ('ms', 'Malay'),
    ('ml', 'Malayalam'),
    ('mt', 'Maltese'),
    ('mi', 'Maori'),
    ('mr', 'Marathi'),
    ('mn', 'Mongolian'),
    ('my', 'Myanmar (Burmese)'),
    ('ne', 'Nepali'),
    ('no', 'Norwegian'),
    ('or', 'Odia (Oriya)'),
    ('ps', 'Pashto'),
    ('fa', 'Persian'),
    ('pl', 'Polish'),
    ('pt', 'Portuguese'),
    ('pa', 'Punjabi'),
    ('ro', 'Romanian'),
    ('ru', 'Russian'),
    ('sm', 'Samoan'),
    ('gd', 'Scots Gaelic'),
    ('sr', 'Serbian'),
    ('st', 'Sesotho'),
    ('sn', 'Shona'),
    ('sd', 'Sindhi'),
    ('si', 'Sinhala'),
    ('sk', 'Slovak'),
    ('sl', 'Slovenian'),
    ('so', 'Somali'),
    ('es', 'Spanish'),
    ('su', 'Sundanese'),
    ('sw', 'Swahili'),
    ('sv', 'Swedish'),
    ('tg', 'Tajik'),
    ('ta', 'Tamil'),
    ('te', 'Telugu'),
    ('th', 'Thai'),
    ('tr', 'Turkish'),
    ('uk', 'Ukrainian'),
    ('ur', 'Urdu'),
    ('ug', 'Uyghur'),
    ('uz', 'Uzbek'),
    ('vi', 'Vietnamese'),
    ('cy', 'Welsh'),
    ('xh', 'Xhosa'),
    ('yi', 'Yiddish'),
    ('yo', 'Yoruba'),
    ('zu', 'Zulu'),
]

if not hasattr(config.plugins.foreca, 'target_language'):
    config.plugins.foreca.target_language = ConfigSelection(
        choices=LANGUAGE_CHOICES, default='auto')

__version__ = "1.4.0"
VERSION = __version__
_AUTHOR_ = "by Lululla - 2026"
IDEAS = "@Bauernbub"
THANKS = "@Orlandox | @atvcaptain"
BASEURL = "https://www.foreca.com/"
TEMP_DIR = '/tmp/foreca'
SYSTEM_DIR = '/etc/enigma2/foreca'
PLUGIN_PATH = dirname(__file__)
SKINS_PATH = join(PLUGIN_PATH, "skins")
CUSTOM_SKINS_PATH = join(PLUGIN_PATH, "skins_user")
MOON_ICON_PATH = join(PLUGIN_PATH, "moon")
THUMB_PATH = join(PLUGIN_PATH, "thumb/")
DBG_DIR = join(PLUGIN_PATH, 'debug')
CONFIG_FILE = join(SYSTEM_DIR, "api_config.txt")
DATA_FILE = join(SYSTEM_DIR, "color_database.txt")
CACHE_BASE = join(TEMP_DIR, "foreca_map_cache")
METEOGRAM_CACHE = join(TEMP_DIR, "meteogram")
WEATHER_DETAIL_CACHE = join(TEMP_DIR, "weather_detail")
TOKEN_FILE = join(CACHE_BASE, "token.json")
WETTERKONTOR_CACHE = join(CACHE_BASE, "wetterkontor/")

INSTALLER_URL = "https://raw.githubusercontent.com/Belfagor2005/ForecaOne/main/installer.sh"

DEBUG = False
CACHE_EXPIRE = 3600


# Create necessary directories
if not exists(SYSTEM_DIR):
    makedirs(SYSTEM_DIR)

if not exists(TEMP_DIR):
    makedirs(TEMP_DIR)

if not exists(DBG_DIR):
    makedirs(DBG_DIR)

if not exists(CACHE_BASE):
    makedirs(CACHE_BASE)

if not exists(WETTERKONTOR_CACHE):
    makedirs(WETTERKONTOR_CACHE)

if not exists(METEOGRAM_CACHE):
    makedirs(METEOGRAM_CACHE)

if not exists(WEATHER_DETAIL_CACHE):
    makedirs(WEATHER_DETAIL_CACHE)

PluginLanguageDomain = "Foreca1"
PluginLanguagePath = "Extensions/Foreca1/locale"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/134.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
    "Connection": "keep-alive",
}

OSM_HEADERS = {
    "User-Agent": "ForecaPlugin/1.1.4 (Enigma2; OpenStreetMap; non-commercial; +https://github.com/Belfagor2005/ForecaOne/)",
    "Referer": "https://www.foreca.com",
    "Accept": "image/webp,image/png,image/*;q=0.8",
    "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
    "Connection": "keep-alive",
}


# ============================================================
# TRANSLATION FUNCTION WITH ENGINE SELECTION
# ============================================================

def localeInit():
    """Initialize locale for gettext translations."""
    lang = language.getLanguage()[:2]
    environ["LANGUAGE"] = lang
    if PluginLanguageDomain and PluginLanguagePath:
        gettext.bindtextdomain(
            PluginLanguageDomain,
            resolveFilename(
                SCOPE_PLUGINS,
                PluginLanguagePath),
        )


# Import Google Translate function (lazy import to avoid circular deps)
def _get_google_translate():
    """Lazy import of google_translate module."""
    try:
        from .google_translate import trans
        return trans
    except ImportError:
        if DEBUG:
            print(
                "[Foreca1] Google Translate module not available, falling back to gettext")
        return None


def _restore_placeholders_from_original(original, translated):
    """
    Restore placeholders in translated string using original string as reference.
    Works with {name}, {0}, %(name)s, %s, etc.
    """
    if not original or not translated:
        return translated

    # Extract all placeholders from original
    placeholders = []

    # 1. C# style: {name}, {0}
    for match in re.finditer(r'\{[^{}]+\}', original):
        placeholders.append(match.group(0))

    # 2. Python style: %(name)s, %(name)d, etc.
    for match in re.finditer(
        r'%\([a-zA-Z_][a-zA-Z0-9_]*\)[diouxXeEfFgGcrs]',
            original):
        placeholders.append(match.group(0))

    # 3. Python style: %s, %d, etc.
    for match in re.finditer(r'%[diouxXeEfFgGcrs]', original):
        placeholders.append(match.group(0))

    if not placeholders:
        return translated

    # Try to restore placeholders in translated string
    result = translated
    for placeholder in placeholders:
        # If the placeholder appears in original but not in translated, skip
        if placeholder not in original:
            continue

        # Try to find where the placeholder should be in translated
        # Simple approach: if translated contains the placeholder, keep it
        if placeholder in translated:
            continue

        # Otherwise, try to find if the placeholder was translated
        # We need to know the context to restore it properly
        # Without mapping, we can't know which translated word corresponds to
        # which placeholder

        # Fallback: keep the translated string as-is
        # The user will need to fix the .po files
        pass

    return result


def _get_system_language():
    """Get system language in short format"""
    try:
        from Components.config import config
        lang = config.misc.language.value
        return lang.split('_')[0].lower()
    except Exception:
        lang = config.osd.language.value
        return lang.split('_')[0].lower()


def _has_placeholders(text):
    """
    Check if text contains placeholders that would break .format().
    Returns True ONLY if the placeholders are the ENTIRE string.
    """
    if not text:
        return False

    # If the string is exactly a placeholder pattern, skip translation
    # Example: "{hours} h {mins} min" - has placeholders but also text
    # We need to check if the string contains ONLY placeholders

    # If the string contains { but also has text around it, we CAN translate
    # But we need to protect the placeholders before translating

    return False


# --------------------------------------------------------------------
# Translation config cache
# --------------------------------------------------------------------
# Reading config.plugins.foreca.* on every _() call is both wasteful
# (dozens of calls per render) and not thread-safe if _() is invoked
# from a non-UI context. We read them once and cache the values here.
# TranslationSetup.save() calls refresh_translation_config() to
# invalidate the cache after the user changes the settings.
# --------------------------------------------------------------------
_CACHED_TRANSLATION_ENGINE = None
_CACHED_TARGET_LANG = None


def _get_translation_config():
    """Return (use_google, target_lang) from cache, reading config once."""
    global _CACHED_TRANSLATION_ENGINE, _CACHED_TARGET_LANG
    if _CACHED_TRANSLATION_ENGINE is None or _CACHED_TARGET_LANG is None:
        try:
            _CACHED_TRANSLATION_ENGINE = bool(
                config.plugins.foreca.translation_engine.value)
            _CACHED_TARGET_LANG = str(
                config.plugins.foreca.target_language.value or 'auto')
        except Exception:
            # Fallback if config is not ready yet
            _CACHED_TRANSLATION_ENGINE = False
            _CACHED_TARGET_LANG = 'auto'
    return _CACHED_TRANSLATION_ENGINE, _CACHED_TARGET_LANG


def refresh_translation_config():
    """Invalidate cached translation settings.
    Call this after config.plugins.foreca.* has been saved."""
    global _CACHED_TRANSLATION_ENGINE, _CACHED_TARGET_LANG
    _CACHED_TRANSLATION_ENGINE = None
    _CACHED_TARGET_LANG = None


_PH_RE = re.compile(
    r'\{[^{}]*\}|%\([a-zA-Z_][a-zA-Z0-9_]*\)[diouxXeEfFgGcrs]|%[diouxXeEfFgGcrs]')


def _same_placeholders(original, translated):
    """True if a translation keeps exactly the placeholders of the msgid.
    Guards .format()/% against broken catalog entries."""
    return sorted(_PH_RE.findall(original)) == sorted(
        _PH_RE.findall(translated))


def _(txt):
    """
    Translation function with placeholder protection.
    Protects placeholders before translation to prevent KeyError.
    """
    if not txt:
        return ""

    # Read settings (cached, thread-safe)
    use_google, target_lang = _get_translation_config()

    if target_lang == 'auto':
        target_lang = _get_system_language()

    # ---- PROTECT PLACEHOLDERS BEFORE TRANSLATION ----
    placeholders = {}
    protected_text = txt

    # Protect C# placeholders: {name}, {0}, {hours}
    csharp_matches = re.findall(r'\{[^{}]+\}', protected_text)
    for i, match in enumerate(csharp_matches):
        placeholder = f"__PH_{i}__"
        protected_text = protected_text.replace(match, placeholder)
        placeholders[placeholder] = match

    # Protect Python placeholders: %(name)s, %s
    python_matches = re.findall(
        r'%\([a-zA-Z_][a-zA-Z0-9_]*\)[diouxXeEfFgGcrs]|%[diouxXeEfFgGcrs]',
        protected_text)
    for i, match in enumerate(python_matches):
        placeholder = f"__PY_{i}__"
        protected_text = protected_text.replace(match, placeholder)
        placeholders[placeholder] = match

    # ---- TRANSLATE THE PROTECTED TEXT ----
    translated_text = None

    # Try Google Translate first
    if use_google:
        trans_func = _get_google_translate()
        if trans_func:
            try:
                result = trans_func(protected_text, target_lang=target_lang)
                if result and result != protected_text:
                    translated_text = result
            except Exception as e:
                print("[Foreca1] Google Translate error: %s" % str(e))

    # Fallback to gettext
    if translated_text is None:
        try:
            old_lang = environ.get('LANGUAGE')
            environ['LANGUAGE'] = target_lang
            gettext.bindtextdomain(
                PluginLanguageDomain, resolveFilename(
                    SCOPE_PLUGINS, PluginLanguagePath))
            gettext.textdomain(PluginLanguageDomain)

            # Look up the ORIGINAL msgid: catalogs contain "{:.1f}", "{hours}"
            # etc. Placeholder protection is only needed for Google.
            looked_up = gettext.dgettext(PluginLanguageDomain, txt)
            if (looked_up and looked_up != txt and
                    _same_placeholders(txt, looked_up)):
                translated_text = None
                gettext_result = looked_up
            else:
                gettext_result = None
                translated_text = gettext.dgettext(
                    PluginLanguageDomain, protected_text)

            if old_lang:
                environ['LANGUAGE'] = old_lang
            else:
                if 'LANGUAGE' in environ:
                    del environ['LANGUAGE']
        except Exception as e:
            gettext_result = None
            print("[Foreca1] gettext error: %s" % str(e))
        if gettext_result:
            return gettext_result

    # ---- RESTORE PLACEHOLDERS ----
    if translated_text and translated_text != protected_text:
        for placeholder, original in placeholders.items():
            translated_text = translated_text.replace(placeholder, original)
        return translated_text

    # Ultimate fallback (restore placeholders in original text too)
    result = txt
    for placeholder, original in placeholders.items():
        result = result.replace(placeholder, original)
    return result


localeInit()
language.addCallback(localeInit)

# ============================================================
# SKIN LOADING FUNCTIONS
# ============================================================


def get_screen_resolution():
    """Get current screen resolution."""
    desktop = getDesktop(0)
    return desktop.size()


def get_resolution_type():
    """Get resolution type: hd, fhd, wqhd."""
    width = get_screen_resolution().width()
    if width >= 2560:
        return 'wqhd'
    elif width >= 1920:
        return 'fhd'
    else:
        return 'hd'


# ------------------------------------------------------------
# HYBRID SKINS
# skins/fhd/<Class>.xml is the single master for every resolution:
# on HD/WQHD/UHD it is scaled at load time (positions, sizes, fonts,
# radii and the TemplatedMultiContent list templates).
# A personal skin in skins_user/<hd|fhd|wqhd>/<Class>.xml wins and is
# used as it is. The <!-- foreca:hybrid --> comment in the masters is
# informative only.
# ------------------------------------------------------------
HYBRID_MARKER = "foreca:hybrid"
HYBRID_BASE_WIDTH = 1920.0

_RE_XY_ATTR = re.compile(
    r'\b(position|size|textOffset|scrollbarOffset)="([^"]*)"')
_RE_FONT_ATTR = re.compile(r'\bfont="([^";]+);\s*(\d+)"')
_RE_INT_ATTR = re.compile(
    r'\b(cornerRadius|borderWidth|itemHeight|scrollbarWidth|'
    r'scrollbarSliderBorderWidth|scrollbarBorderWidth)="(\d+)"')
_RE_TPL_XY = re.compile(r'\b(pos|size)(\s*=\s*)\(\s*(\d+)\s*,\s*(\d+)\s*\)')
_RE_TPL_FONT = re.compile(r'gFont\(\s*"([^"]+)"\s*,\s*(\d+)\s*\)')
_RE_TPL_ITEMH = re.compile(r'("itemHeight"\s*:\s*)(\d+)')
_RE_TPL_PIXMAP = re.compile(
    r'(MultiContentEntryPixmapAlphaBlend\((?:(?!flags)[^()]|\([^()]*\))*?)\)')


def get_skin_scale():
    """Scale factor of the current desktop relative to the FHD master."""
    try:
        return get_screen_resolution().width() / HYBRID_BASE_WIDTH
    except Exception:
        return 1.0


def skin_scale(value, factor=None):
    """Scale one FHD pixel value to the current resolution (for code)."""
    f = get_skin_scale() if factor is None else factor
    return int(round(value * f))


def scale_skin_xml(content, factor):
    """Scale an FHD skin string by `factor`. Non-numeric tokens such as
    'center' or 'e-10' are left untouched."""
    if abs(factor - 1.0) < 0.001:
        return content

    def sc(v):
        return str(int(round(int(v) * factor)))

    def sc_token(s):
        # plain number or a product such as "44*15" (used for list heights)
        if s.isdigit():
            return sc(s)
        if re.fullmatch(r'\d+(\*\d+)+', s):
            prod = 1
            for part in s.split('*'):
                prod *= int(part)
            return sc(str(prod))
        return s

    def xy_attr(m):
        parts = []
        for p in m.group(2).split(','):
            parts.append(sc_token(p.strip()))
        return '%s="%s"' % (m.group(1), ','.join(parts))

    def int_attr(m):
        v = int(m.group(2))
        new = int(round(v * factor))
        if v > 0 and new < 1:
            new = 1
        return '%s="%d"' % (m.group(1), new)

    content = _RE_XY_ATTR.sub(xy_attr, content)
    content = _RE_FONT_ATTR.sub(
        lambda m: 'font="%s;%s"' % (m.group(1), sc(m.group(2))), content)
    content = _RE_INT_ATTR.sub(int_attr, content)
    # List templates
    content = _RE_TPL_XY.sub(
        lambda m: '%s%s(%s, %s)' % (m.group(1), m.group(2),
                                    sc(m.group(3)), sc(m.group(4))), content)
    content = _RE_TPL_FONT.sub(
        lambda m: 'gFont("%s", %s)' % (m.group(1), sc(m.group(2))), content)
    content = _RE_TPL_ITEMH.sub(
        lambda m: m.group(1) + sc(m.group(2)), content)
    # Icons in lists have a fixed pixel size: let them scale to the slot
    content = _RE_TPL_PIXMAP.sub(
        lambda m: m.group(1).rstrip().rstrip(',') +
        ', flags = BT_SCALE | BT_KEEP_ASPECT_RATIO)', content)
    return content


def _read_skin_file(path):
    try:
        with codecs.open(path, 'r', 'utf-8') as f:
            return f.read()
    except Exception as e:
        print("[SKIN DEBUG] Error reading %s: %s" % (path, e))
        return None


def load_skin_by_class(class_name):
    """Skin for a screen class.

    1) skins_user/<res>/<Class>.xml   personal override (hd/fhd/wqhd),
                                       used as it is, never scaled
    2) skins/fhd/<Class>.xml          the single master, scaled to the
                                       current resolution (HD, FHD, WQHD, UHD)
    """
    resolution = get_resolution_type()
    custom_file = join(CUSTOM_SKINS_PATH, resolution, "%s.xml" % class_name)
    if exists(custom_file):
        if DEBUG:
            print(
                "[SKIN DEBUG] %s: custom skin %s" %
                (class_name, custom_file))
        content = _read_skin_file(custom_file)
        if content:
            return content

    master_file = join(SKINS_PATH, "fhd", "%s.xml" % class_name)
    master = _read_skin_file(master_file) if exists(master_file) else None
    if master:
        factor = get_skin_scale()
        if DEBUG:
            print("[SKIN DEBUG] %s: master skin, scale %.3f" %
                  (class_name, factor))
        return scale_skin_xml(master, factor)

    print("[SKIN DEBUG] skin missing for %s: %s" % (class_name, master_file))
    return None


def load_skin_for_class(cls):
    """Load skin for a specific class."""
    return load_skin_by_class(cls.__name__)


def apply_global_theme(screen):
    """
    Applies the background color (from set_color.conf) and transparency (from set_alpha.conf)
    to the standard 'background_plate' and 'selection_overlay' widgets on the screen.
    """
    color_file = join(SYSTEM_DIR, "set_color.conf")
    alpha_file = join(SYSTEM_DIR, "set_alpha.conf")

    # Background color
    if exists(color_file):
        try:
            with open(color_file, "r") as f:
                parts = f.read().strip().split()
                if len(parts) >= 3:
                    r, g, b = parts[0], parts[1], parts[2]
                    bg_color = gRGB(int(r), int(g), int(b))
                    if "background_plate" in screen:
                        screen["background_plate"].instance.setBackgroundColor(
                            bg_color)
        except Exception as e:
            print("[Theme] Error loading color:", e)

    # Transparency
    if exists(alpha_file):
        try:
            with open(alpha_file, "r") as f:
                alpha = f.read().strip()
                if "selection_overlay" in screen:
                    screen["selection_overlay"].instance.setBackgroundColor(
                        parseColor(alpha))
        except Exception as e:
            print("[Theme] Error loading alpha:", e)


def get_icon_path(icon_name, fallback='na.png'):
    """
    Returns the full path of an icon from the thumb/ folder.
    If the file does not exist, returns the path of the fallback icon (na.png).
    """
    path = join(THUMB_PATH, icon_name)
    if exists(path):
        return path

    # Fallback to the na.png icon
    fallback_path = join(THUMB_PATH, fallback)
    return fallback_path if exists(fallback_path) else None


def enforce_cache_limit(cache_dir, max_files=500):
    """Keep only the most recently used files in cache_dir.
    Deletes oldest files (by mtime) when the count exceeds max_files.
    Safe: never touches subdirectories, never raises."""
    if not exists(cache_dir):
        return
    try:
        files = []
        for name in listdir(cache_dir):
            full = join(cache_dir, name)
            if not isfile(full):
                continue
            try:
                files.append((getmtime(full), full))
            except OSError:
                continue
        if len(files) <= max_files:
            return
        files.sort()
        for xs, path in files[:len(files) - max_files]:
            try:
                remove(path)
            except OSError:
                pass
        if DEBUG:
            print(
                f"[Foreca1] cache limit: removed "
                f"{len(files) - max_files} files from {cache_dir}")
    except Exception as e:
        print(f"[Foreca1] cache limit error on {cache_dir}: {e}")


# Default configuration files shipped inside the plugin (data/). They are
# copied to SYSTEM_DIR only when missing or empty: user settings are never
# overwritten. Protects against installs that did not create /etc files.
DEFAULT_DATA_DIR = join(PLUGIN_PATH, "data")
DEFAULT_SYSTEM_FILES = ("color_database.txt", "new_city.cfg",
                        "unit_config.cfg", "set_alpha.conf", "set_color.conf")


# ============================================================
# ANTI-FLICKER (OpenPLi and other images without double buffering)
# ============================================================
# Every redraw of a widget that sits on a semi-transparent panel repaints
# the panel first and the widget after: with animated icons (5 frames/s,
# each decoded again from disk) and a clock with seconds this is visible
# as flicker on OpenPLi. Helpers used by all screens:
#   * get_cached_pixmap(): each PNG is decoded once, then reused
#   * set_pixmap(): no redraw when the widget already shows that image
#   * anti_flicker_enabled(): static icons instead of animations and a
#     clock without seconds. Default ON on OpenPLi, OFF elsewhere;
#     Menu > Anti-flicker mode stores the choice.
ANTI_FLICKER_FILE = join(SYSTEM_DIR, "anti_flicker.cfg")
_PIXMAP_CACHE = {}
_PIXMAP_CACHE_MAX = 400
_ANTI_FLICKER = None
_IS_OPENPLI = None


def is_openpli():
    global _IS_OPENPLI
    if _IS_OPENPLI is None:
        found = False
        try:
            from Components.SystemInfo import BoxInfo
            found = "openpli" in str(BoxInfo.getItem("distro", "")).lower()
        except Exception:
            pass
        if not found:
            for path in ("/etc/issue", "/etc/image-version"):
                try:
                    with open(path, "r") as f:
                        if "openpli" in f.read().lower():
                            found = True
                            break
                except Exception:
                    pass
        _IS_OPENPLI = found
    return _IS_OPENPLI


def anti_flicker_enabled():
    """User choice if saved, otherwise ON only on OpenPLi."""
    global _ANTI_FLICKER
    if _ANTI_FLICKER is None:
        value = None
        try:
            with open(ANTI_FLICKER_FILE, "r") as f:
                content = f.read().strip()
            if content in ("0", "1"):
                value = content == "1"
        except Exception:
            pass
        _ANTI_FLICKER = is_openpli() if value is None else value
    return _ANTI_FLICKER


def set_anti_flicker(value):
    global _ANTI_FLICKER
    _ANTI_FLICKER = bool(value)
    try:
        with open(ANTI_FLICKER_FILE, "w") as f:
            f.write("1" if value else "0")
    except Exception as e:
        print("[Foreca1] cannot save anti-flicker setting: %s" % e)


def get_cached_pixmap(path):
    """Decoded pixmap for `path`, decoded only once per session."""
    pix = _PIXMAP_CACHE.get(path)
    if pix is None and path and exists(path):
        try:
            from Tools.LoadPixmap import LoadPixmap
            pix = LoadPixmap(path)
        except Exception:
            pix = None
        if pix is not None:
            if len(_PIXMAP_CACHE) >= _PIXMAP_CACHE_MAX:
                _PIXMAP_CACHE.clear()
            _PIXMAP_CACHE[path] = pix
    return pix


def set_pixmap(widget, path):
    """Show `path` in a Pixmap widget without redrawing when unchanged.
    Returns True if the widget shows the image."""
    try:
        instance = widget.instance
    except Exception:
        instance = None
    if instance is None or not path:
        return False
    if getattr(widget, "_foreca_pixmap_path", None) == path:
        return True
    pix = get_cached_pixmap(path)
    try:
        if pix is not None:
            instance.setPixmap(pix)
        else:
            instance.setPixmapFromFile(path)
        widget._foreca_pixmap_path = path
        return True
    except Exception as e:
        if DEBUG:
            print("[Foreca1] set_pixmap error %s: %s" % (path, e))
        return False


def set_background_color(widget, color):
    """setBackgroundColor + invalidate only when the color changes."""
    try:
        instance = widget.instance
    except Exception:
        instance = None
    if instance is None:
        return
    try:
        key = color.argb()
    except Exception:
        key = None
    if key is not None and getattr(widget, "_foreca_bg", None) == key:
        return
    instance.setBackgroundColor(color)
    instance.invalidate()
    widget._foreca_bg = key


def ensure_default_files():
    try:
        if not exists(SYSTEM_DIR):
            makedirs(SYSTEM_DIR)
    except OSError as e:
        print("[Foreca1] cannot create %s: %s" % (SYSTEM_DIR, e))
        return
    from shutil import copyfile
    from os.path import getsize
    for name in DEFAULT_SYSTEM_FILES:
        src, dst = join(DEFAULT_DATA_DIR, name), join(SYSTEM_DIR, name)
        try:
            if exists(src) and (not exists(dst) or getsize(dst) == 0):
                copyfile(src, dst)
                if DEBUG:
                    print("[Foreca1] restored default %s" % dst)
        except Exception as e:
            print("[Foreca1] cannot restore %s: %s" % (dst, e))


def cleanup_temp_files(keep_token=True):
    """Remove temporary folders, optionally keep the token."""
    dirs_to_clean = [TEMP_DIR, DBG_DIR]
    for d in dirs_to_clean:
        if not exists(d):
            continue
        try:
            if keep_token and d == TEMP_DIR:
                # Delete everything inside TEMP_DIR except the token file
                token_path = join(TEMP_DIR, "foreca_map_cache", "token.json")
                for root, dirs, files in walk(d, topdown=False):
                    for name in files:
                        file_path = join(root, name)
                        if file_path != token_path:
                            remove(file_path)
                    for name in dirs:
                        dir_path = join(root, name)
                        # Skip the cache directory that contains token
                        if dir_path == join(TEMP_DIR, "foreca_map_cache"):
                            continue
                        rmdir(dir_path)
                # Recreate essential subdirectories
                subdirs = [
                    "meteogram",
                    "weather_detail",
                    "foreca_map_cache/wetterkontor"]
                for sub in subdirs:
                    subdir = join(TEMP_DIR, sub)
                    if not exists(subdir):
                        makedirs(subdir)
                if DEBUG:
                    print("[Cleanup] Cleaned %s (kept token)" % d)
            else:
                shutil.rmtree(d)
                if DEBUG:
                    print("[Cleanup] Removed %s" % d)
                if d == TEMP_DIR:
                    makedirs(d)
                    # Also recreate subdirs if TEMP_DIR was completely removed
                    for sub in [
                        "meteogram",
                        "weather_detail",
                            "foreca_map_cache/wetterkontor"]:
                        subdir = join(d, sub)
                        if not exists(subdir):
                            makedirs(subdir)
                elif d == DBG_DIR:
                    makedirs(d)
        except Exception as e:
            print("[Cleanup] Error cleaning %s: %s" % (d, e))
