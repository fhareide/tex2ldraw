"""User settings: where the LDraw library, textures and GeomDump live.

The LDraw library and the unofficial parts may each be a folder or a zip
(complete.zip, ldrawunf.zip); library.py reads both.

Stored as JSON in the user's config folder (%APPDATA%\\tex2ldraw on Windows,
~/.config/tex2ldraw elsewhere; TEX2LDRAW_CONFIG overrides the file path).
Environment variables (LDRAWDIR, TEX2LDRAW_UNOFFICIAL, TEX2LDRAW_TEXTURES, TEX2LDRAW_GEOMDUMP) give
the defaults for anything not saved yet; without them GeomDump defaults to the
samples/ folder the released apps have, and there is no textures folder (the Library starts empty,
listing only prints fetched from sets, stickers and LDD). Everything reads the values at call
time, so the UI can change them while it runs.
"""
from __future__ import annotations

import json
import os

KEYS = ("ldraw_dir", "unofficial_dir", "textures_dir", "geomdump_dir", "ldd_dir", "out_dir", "projects_dir")
# Folders of one's own with LEGO's textures and meshes, once set in Settings. No longer read from the
# settings or saved to them: prints and meshes are the ones the app fetched or imported itself
# (downloads_dir), so a part is never fitted from an older file of the same number beside them. The
# keys stay for the samples bundled with the app and the TEX2LDRAW_TEXTURES / _GEOMDUMP variables.
RETIRED = ("textures_dir", "geomdump_dir")
# Not folders: who the parts are by, written into every part's header (ldraw_out.PartHeader).
TEXT_KEYS = ("author", "ldraw_user", "license")
# How parts are written: decimal places of the coordinates in every line (see digits()).
OPTION_KEYS = ("digits", "auto_update")
# Kept by the app itself, not shown in Settings: where fetched and imported parts live (downloads_dir()).
STATE_KEYS = ("downloads_dir",)
DIGITS = 3
LICENSE = "Licensed under CC BY 4.0 : see CAreadme.txt"
SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples")


def config_path() -> str:
    if os.environ.get("TEX2LDRAW_CONFIG"):
        return os.environ["TEX2LDRAW_CONFIG"]
    base = os.environ.get("APPDATA") if os.name == "nt" else None
    base = base or os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "tex2ldraw", "settings.json")


def _default_ldraw() -> str:
    if os.environ.get("LDRAWDIR"):
        return os.environ["LDRAWDIR"]
    home = os.path.expanduser("~")
    for p in (os.path.join(home, "Documents", "LDraw"), os.path.join(home, "ldraw"), os.path.join(home, "LDraw"),
              r"C:\LDraw", r"C:\Program Files\LDraw", r"C:\Program Files (x86)\LDraw\LDraw",
              "/Applications/LDraw", "/Applications/ldraw", "/Library/LDraw"):
        if os.path.isfile(os.path.join(p, "LDConfig.ldr")):
            return p
    for p in (os.path.join(home, "Documents"), os.path.join(home, "Downloads"), home):  # complete.zip as downloaded
        if os.path.isfile(os.path.join(p, "complete.zip")):
            return os.path.join(p, "complete.zip")
    return os.path.join(home, "Documents", "LDraw")


def _sample(sub: str) -> str:
    p = os.path.join(SAMPLES, sub)
    return p if os.path.isdir(p) else ""


def _default_ldd() -> str:
    """Lego Digital Designer's unpacked parts database, when it is installed."""
    if os.environ.get("TEX2LDRAW_LDD"):
        return os.environ["TEX2LDRAW_LDD"]
    bases = [os.environ["APPDATA"]] if os.environ.get("APPDATA") else []
    bases.append(os.path.join(os.path.expanduser("~"), "Library", "Application Support"))
    for base in bases:
        p = os.path.join(base, "LEGO Company", "LEGO Digital Designer", "db")
        if os.path.isfile(os.path.join(p, "DecorationMapping.xml")):
            return p
    return ""


def work_dir() -> str:
    """The folder the user's work is in, unless Settings says otherwise: one folder in it for the single
    parts, one for the projects (TEX2LDRAW_WORK overrides it). Up to 0.34.0 parts were saved right in it.
    Up to 0.39.0 it was called tex2ldraw: one that is a folder apart from Tex2LDraw (as upper and lower case
    are on Linux) stays the one used."""
    if os.environ.get("TEX2LDRAW_WORK"):
        return os.environ["TEX2LDRAW_WORK"]
    old, new = _work_names()
    return old if os.path.isdir(old) and not _one_folder(old, new) else new


def _work_names() -> tuple[str, str]:
    """The default work folder as it was called up to 0.39.0, and as it is now."""
    documents = os.path.join(os.path.expanduser("~"), "Documents")
    return os.path.join(documents, "tex2ldraw"), os.path.join(documents, "Tex2LDraw")


def _one_folder(a: str, b: str) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def respell(path: str) -> str:
    """A saved path in the default work folder with the name that has now; any other path as it is."""
    old, new = _work_names()
    if not path or os.environ.get("TEX2LDRAW_WORK") or work_dir() != new:
        return path
    p = os.path.normpath(path)
    if p == old or p.startswith(old + os.sep):
        return new + p[len(old):]
    return path


def rename_work_dir() -> bool:
    """Give the default work folder from before its new name, where that is only another spelling of the
    same folder (Windows, most Macs): paths to it from before go on working, in other programs too.
    One that can't be renamed now (open in another program, say) is used as it is."""
    if os.environ.get("TEX2LDRAW_WORK") or os.environ.get("TEX2LDRAW_CONFIG"):
        return False  # a trial: not the user's own folder
    old, new = _work_names()
    try:
        if os.path.basename(old) not in os.listdir(os.path.dirname(old)) or not _one_folder(old, new):
            return False
        os.rename(old, new)
        return True
    except OSError:
        return False


def defaults() -> dict:
    return {"ldraw_dir": _default_ldraw(), "unofficial_dir": os.environ.get("TEX2LDRAW_UNOFFICIAL", ""),
            "textures_dir": os.environ.get("TEX2LDRAW_TEXTURES", ""),
            "geomdump_dir": os.environ.get("TEX2LDRAW_GEOMDUMP") or _sample("GeomDump"),
            "ldd_dir": _default_ldd(),
            "out_dir": os.path.join(work_dir(), "Single parts"), "projects_dir": os.path.join(work_dir(), "projects"),
            "author": "", "ldraw_user": "", "license": LICENSE, "digits": str(DIGITS), "auto_update": "off", "downloads_dir": ""}


_cache: dict | None = None


def load() -> dict:
    global _cache
    if _cache is None:
        s = defaults()
        try:
            with open(config_path(), encoding="utf-8") as f:
                s.update({k: v for k, v in json.load(f).items() if k in KEYS + TEXT_KEYS + OPTION_KEYS + STATE_KEYS
                          and k not in RETIRED and isinstance(v, str) and v})
            # not downloads_dir: what was worked out for the parts in it is kept under its path
            s.update({k: respell(s[k]) for k in ("out_dir", "projects_dir")})
        except (OSError, ValueError):
            pass
        _cache = s
    return dict(_cache)


def save(values: dict) -> dict:
    global _cache
    s = load()
    s.update({k: str(v).strip() for k, v in values.items() if k in KEYS + TEXT_KEYS + OPTION_KEYS + STATE_KEYS
              and k not in RETIRED and v is not None})
    # defaults stay unsaved: the bundled samples move with the app (and a one-file
    # build unpacks to a new temp folder every start)
    d = defaults()
    os.makedirs(os.path.dirname(config_path()), exist_ok=True)
    with open(config_path(), "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in s.items() if v and (v != d[k] if k in TEXT_KEYS + OPTION_KEYS else
                   os.path.normpath(v) != os.path.normpath(d[k] or "."))}, f, indent=2)
    _cache = s
    from . import library
    library.reset()
    return dict(s)


def get(key: str) -> str:
    return load()[key]


def override(key: str, value) -> None:
    """Use value for key until the program ends, without saving it (the CLI's --digits)."""
    load()
    _cache[key] = str(value)


def digits() -> int:
    """Decimal places for the coordinates written into parts, clamped to 1..6.

    3 is what LDraw's library uses; 4 or 5 keep the faces of a fine curved
    print from cracking or shading unevenly where they meet.
    """
    try:
        return min(6, max(1, int(get("digits"))))
    except ValueError:
        return DIGITS


def ldraw_dir() -> str:
    """The LDraw library: a folder, or complete.zip."""
    return get("ldraw_dir")


def unofficial_dir() -> str:
    """The unofficial parts set in the settings (a folder, or ldrawunf.zip), "" for none;
    library.sources() also finds them inside the library and next to it."""
    return get("unofficial_dir")


def geomdump_dir() -> str:
    return get("geomdump_dir")


def downloads_dir() -> str:
    """Where fetched and imported parts live (builder-app/, ldd/): beside the settings, not in the
    folder parts are saved to, so pointing that somewhere else doesn't lose them (they used to be
    in it). Settings from before keep the folder their downloads are already in: the first call
    pins it, from the output folder or the default one, whichever has them."""
    d = get("downloads_dir")
    if d:
        return d
    d = next((o for o in _old_download_roots() if any(os.path.isdir(os.path.join(o, sub)) for sub in ("builder-app", "ldd"))),
             os.path.dirname(os.path.abspath(config_path())))
    save({"downloads_dir": d})
    return d


def _old_download_roots() -> list[str]:
    """Where downloads went before downloads_dir: the output folder in the settings and the
    default one."""
    return list(dict.fromkeys(os.path.abspath(o) for o in (get("out_dir") or "out", work_dir())))


def _same_folder(a: str, b: str) -> bool:
    return os.path.normcase(a) == os.path.normcase(b) or _one_folder(a, b)


def old_download_dirs(sub: str) -> list[str]:
    """<old root>/sub ("builder-app", "ldd") of every such folder that still holds one and is not
    downloads_dir: read as well (never written), so nothing fetched before 0.20.4 goes missing,
    wherever the output folder points now. Nothing is moved."""
    new = os.path.abspath(downloads_dir())
    return [os.path.join(o, sub) for o in _old_download_roots()
            if not _same_folder(o, new) and os.path.isdir(os.path.join(o, sub))]


def projects_dir() -> str:
    """Where the app makes a folder for each set and project added."""
    return get("projects_dir")


def builder_dir() -> str:
    """Where parts fetched from the LEGO Builder app go (textures/, GeomDump/OBJ/, cache/)."""
    return os.path.join(downloads_dir(), "builder-app")


def ldd_dir() -> str:
    """Lego Digital Designer's unpacked db folder, "" when there is none."""
    return get("ldd_dir")


def ldd_out_dir() -> str:
    """Where parts imported from LDD go (textures/, GeomDump/OBJ/), like builder_dir."""
    return os.path.join(downloads_dir(), "ldd")


def check() -> dict:
    """What each folder holds, for the settings dialog and first-run prompt."""
    from . import library
    s = load()
    tex = s["textures_dir"]
    dump = s["geomdump_dir"]
    n_png = sum(1 for f in os.listdir(tex) if f.lower().endswith(".png")) if tex and os.path.isdir(tex) else 0
    n_obj = (sum(1 for f in os.listdir(os.path.join(dump, "OBJ")) if f.lower().endswith(".obj"))
             if dump and os.path.isdir(os.path.join(dump, "OBJ")) else 0)
    ldraw_ok = library.ok()
    ldraw_msg, unofficial_msg, n_unofficial = library.describe()
    unofficial_bad = bool(s["unofficial_dir"]) and not library.is_unofficial(s["unofficial_dir"])
    if unofficial_bad:
        unofficial_msg = "No parts or p folder here (a folder or ldrawunf.zip)"
    ldd = s["ldd_dir"]
    ldd_ok = bool(ldd) and os.path.isfile(os.path.join(ldd, "DecorationMapping.xml"))
    return {"ldraw_ok": ldraw_ok, "textures": n_png, "objs": n_obj, "ldd_ok": ldd_ok,
            "ldd_msg": "Parts database found" if ldd_ok else
                       "Optional: Lego Digital Designer's db folder, for its prints" if not ldd else
                       "No DecorationMapping.xml here",
            "ldraw_msg": ldraw_msg, "unofficial_msg": unofficial_msg,
            "unofficial_ok": n_unofficial > 0,
            "unofficial_bad": unofficial_bad,
            "unofficial_download": library.downloaded(),
            "textures_msg": f"{n_png:,} PNG textures" if n_png else "No PNG textures here (you can still drop images in)"
                            if tex else "None (optional): the Library lists the prints you fetch from sets",
            "textures_none": not tex,
            "geomdump_msg": f"{n_obj:,} OBJ files" if n_obj else ""}
