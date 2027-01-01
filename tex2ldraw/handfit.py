"""Fits made by hand: where the user put LEGO's mesh of a part on an LDraw part.

geomdump lines the two up by itself; where it can't, or gets it wrong, the page's Change fit dialog
shows both in 3D and the user moves and turns the mesh. A place is kept per mesh and LDraw part, not
per print: every print on the mould, the original model in 3D and the stickers on the part
(stickers.host_fit) go by it, as geomdump._fit looks here first.

A place is (R, t) of the mesh as load_obj reads it: a point p lands at p @ R.T + t. R is one of the
24 ways of standing a part on its axes.
"""
from __future__ import annotations

import json
import os
import threading
from functools import lru_cache

import numpy as np

from . import config, geomdump

_lock = threading.Lock()
ON = 1.0       # LDU: a point this near the other part is on it
REACH = 12.0   # LDU: how far snap may move the mesh along an axis
GOOD = 0.4     # of the surface on the other part: less is told as a poor fit (15068, hollowed out otherwise, has 0.45)


def _path() -> str:
    from . import autoparts
    # a folder of its own: every .json beside the fits is read as one (plain_part.parts)
    return os.path.join(autoparts.cache_dir(), "byhand", "places.json")


def _key(stem: str, part: str, root: str | None = None) -> str:
    """Names a mesh and an LDraw part. Custom parts' meshes are named by the user, so theirs are kept apart."""
    from . import autoparts
    own = root and os.path.abspath(root) == os.path.abspath(autoparts.custom_root())
    return f"{'custom/' if own else ''}{stem}|{part.lower().removesuffix('.dat')}"


def places() -> dict:
    """{key: {"R": 3 x 3, "t": 3}} of every fit made by hand."""
    path = _path()
    try:
        return _read(path, os.stat(path).st_mtime_ns)
    except OSError:
        return {}


@lru_cache(maxsize=2)
def _read(path: str, _stamp: int) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for k, v in (raw.items() if isinstance(raw, dict) else ()):
        try:
            out[str(k)] = checked(v)
        except (ValueError, TypeError, KeyError):  # edited by hand, or damaged: as if there were none
            continue
    return out


def checked(v: dict) -> dict:
    """A place from the page or the file, with R exactly one of the quarter turns. ValueError when it is none."""
    R, t = np.array(v["R"], float), np.array(v["t"], float)
    if R.shape != (3, 3) or t.shape != (3,) or not np.isfinite(R).all() or not np.isfinite(t).all() or np.abs(t).max() > 1e5:
        raise ValueError("not a place: R must be 3 x 3 and t three numbers")
    near = min(geomdump.axis_turns(), key=lambda Q: np.abs(Q - R).max())
    if np.abs(near - R).max() > 0.01:
        raise ValueError("the part must stand on its axes (quarter turns only)")
    return {"R": (near + 0.0).tolist(), "t": [round(float(x), 4) + 0.0 for x in t]}


def place(stem: str, part: str, root: str | None = None) -> tuple | None:
    """The place as nested tuples (R, t), for cache keys; None when the fit is automatic."""
    p = places().get(_key(stem, part, root))
    return (tuple(map(tuple, p["R"])), tuple(p["t"])) if p else None


def for_mesh(stem: str) -> dict[str, dict]:
    """{LDraw part: place} of a mesh's fits made by hand."""
    return {k.split("|", 1)[1]: v for k, v in places().items() if k.split("|", 1)[0] == stem}


def keep(stem: str, part: str | None, where: dict | None, root: str | None = None) -> None:
    """Keep the mesh's place on an LDraw part. where None: back to automatic, on every part when none is named."""
    with _lock:
        now = dict(places())
        if where is not None:
            now[_key(stem, part, root)] = checked(where)
        else:
            k = _key(stem, part or "", root)
            now = {x: v for x, v in now.items() if not (x == k if part else x.startswith(k))}
        if now == places():
            return
        os.makedirs(os.path.dirname(_path()), exist_ok=True)
        tmp = _path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(now, f, indent=1)
        os.replace(tmp, _path())


@lru_cache(maxsize=8)
def _pair(stem: str, part: str, root: str, _stamp: float):
    """(the mesh's objects, its plain part's triangles, the LDraw part with its studs, its points without them)."""
    objs, shell, _, bare = geomdump._prepared(stem, part + ".dat", root, 0.0, False, (0, 0, 0))
    tris = geomdump.flatten_part(part + ".dat").tris
    return objs, shell.reshape(-1, 3, 3), geomdump.FaceMesh(tris, np.zeros((len(tris), 3, 2))), bare


def pair(stem: str, part: str, root: str | None = None):
    from .ldraw_lib import find_file
    root = root or config.geomdump_dir()
    path = geomdump.obj_path(stem, root)
    if path is None:
        raise FileNotFoundError(f"LEGO's model of {stem} is not on this computer")
    if not find_file(part + ".dat"):
        raise FileNotFoundError(f"{part}.dat is not in the LDraw library")
    return _pair(stem, part, root, os.path.getmtime(path))


def start(stem: str, part: str, root: str | None = None, turn: tuple = (0, 0, 0)) -> dict:
    """The automatic fit, as a place: where fitting by hand starts. The boxes' middles when there is none."""
    root = root or config.geomdump_dir()
    _, shell, _, bare = pair(stem, part, root)
    Q = geomdump.quarter_turns(tuple(turn))
    try:
        _, R, t, _ = geomdump._fit(stem, part + ".dat", root, False, 0.0, False, tuple(turn), None)
        return checked({"R": R @ Q, "t": t})
    except (ValueError, IndexError):
        pts = shell.reshape(-1, 3) @ Q.T
        return checked({"R": Q, "t": (bare.min(0) + bare.max(0)) / 2 - (pts.min(0) + pts.max(0)) / 2})


def _far(pts: np.ndarray, mesh) -> np.ndarray:
    return np.linalg.norm(geomdump._closest_points(pts, mesh) - pts, axis=1)


def measure(stem: str, part: str, where: dict, root: str | None = None) -> dict:
    """How well the place fits: {"on": the share of the mesh's surface on the LDraw part, or the other way
    round when that is less, "good"}. Both ways, as a small part lies wholly on a large one."""
    _, shell, target, _ = pair(stem, part, root)
    w = checked(where)
    R, t = np.array(w["R"]), np.array(w["t"])
    tris = shell @ R.T + t
    mesh = geomdump.FaceMesh(tris, np.zeros((len(tris), 3, 2)))
    on = min(float((_far(geomdump.spread(tris, 1200), target) <= ON).mean()),
             float((_far(geomdump.spread(target.tris, 1200), mesh) <= ON).mean()))
    return {"on": round(on, 3), "good": on >= GOOD}


def snap(stem: str, part: str, where: dict, root: str | None = None) -> dict:
    """The place lined up exactly, from one put there roughly: turned as it is, and moved by REACH at most
    along each axis. Tried are the ends and the middles of the two boxes, with and without the LDraw
    part's studs, and where the surfaces draw it; taken, what puts the most of it on the LDraw part."""
    _, shell, target, bare = pair(stem, part, root)
    w = checked(where)
    R, t0 = np.array(w["R"]), np.array(w["t"])
    pts = geomdump.spread(shell, 500) @ R.T
    box, boxes = shell.reshape(-1, 3) @ R.T, (bare, target.tris.reshape(-1, 3))
    lo, hi = box.min(0), box.max(0)

    def off(t, cap):  # far points count alike, so what only one of the two has does not pull
        return float(np.minimum(_far(pts + t, target), cap).mean())

    best = (0.0, t0)
    for cap in (3.0, ON):  # roughly in place first, then what lies right on it
        if off(t0, cap) < off(best[1], cap):
            best = (0.0, t0)
        best = (off(best[1], cap), best[1])
        for axis in (1, 0, 2):
            tries = {round(float(v), 4) for b in boxes for v in (
                b[:, axis].min() - lo[axis], b[:, axis].max() - hi[axis],
                (b[:, axis].min() + b[:, axis].max() - lo[axis] - hi[axis]) / 2)}
            for v in tries:
                if abs(v - t0[axis]) <= REACH:
                    t = best[1].copy()
                    t[axis] = v
                    best = min(best, (off(t, cap), t), key=lambda x: x[0])
    drawn = geomdump._icp(pts, target, best[1], 12)
    back = geomdump.spread(target.tris, 500)
    mesh = geomdump.FaceMesh(shell @ R.T, np.zeros((len(shell), 3, 2)))

    def both(t):  # and the LDraw part on the mesh
        return off(t, ON) + float(np.minimum(_far(back - t, mesh), ON).mean())

    # what it was, and the surfaces' draw, only where clearly better: the boxes' ends are exact
    ends = [(both(best[1]), best[1])] + [(both(t) + 0.02, t) for t in (t0, drawn) if np.abs(t - t0).max() <= REACH]
    return checked({"R": R, "t": min(ends, key=lambda x: x[0])[1]})


def view(stem: str, part: str, root: str | None = None) -> dict:
    """What the page draws: {"objects": [(name, FaceMesh)], "ldraw": triangles, "lines": its edges, "middle": of the mesh}."""
    objs, shell, target, _ = pair(stem, part, root)
    pts = shell.reshape(-1, 3)
    return {"objects": list(objs.items()), "ldraw": target.tris, "lines": geomdump.flatten_part(part + ".dat").lines,
            "middle": (pts.min(0) + pts.max(0)) / 2}
