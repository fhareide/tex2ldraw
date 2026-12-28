"""Parts with one flat face that takes a print, for prints made from photos (photo.py).

LEGO's own textures say where they go on a part; a photo has only the face it shows. data/flat_parts.json
lists each part's print face, found from the LDraw library by bench/make_flat_parts.py: `origin`, `u` and `v`
(LDU) span the face's rectangle, from the print's top left corner to its right and down. `ensure` cuts that
face out of the user's own library (partcut) and registers the part as autoparts does its fits.

Any other part of the library takes one too, on a flat face the user picks of those `faces` finds. It is named
after the face: "3941~1f2e3d4c", with "r1" to "r3" behind it for a picture turned by that many quarters.

A photo's part is a design of its own ("photo-3754"), under a part name of its own too, so 3754 keeps LEGO's
own mapping for LEGO's textures. The tiles of batch.TILES are not in the list: the app has them already.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from functools import lru_cache

import numpy as np

from . import autoparts, lego_parts
from .lego_parts import PartSpec

DATA = os.path.join(os.path.dirname(__file__), "data", "flat_parts.json")
PREFIX = "photo-"
NEAR = 0.6      # LDU from the face's plane a triangle may be and still be the face
AGREE = 0.9995  # cosine between their normals, at least
SMALLEST = 4    # LDU, the shorter side of a face to pick
PLANES = 150    # looked at per part: a curved one has thousands, and none of them is a print face
PICKED = re.compile(r"(\w[\w-]*)~([0-9a-f]{8})(?:r([123]))?")


@lru_cache(maxsize=1)
def parts() -> dict[str, dict]:
    with open(DATA, encoding="utf-8") as f:
        return {p["part"]: p for p in json.load(f)}


def real(part: str | None) -> str | None:
    """The LDraw part behind a photo's part name; any other name as it is."""
    return part[len(PREFIX):].split("~")[0] if part and part.startswith(PREFIX) else part


def match(*numbers: str) -> str | None:
    """The design ("photo-3754", or a tile's of batch.TILES) of the first of these part numbers that has a
    flat print face, else of a variant of one (3068 or 3068a: 3068b), the most printed first."""
    from .batch import TILES
    known = {t[0]: d for d, t in TILES.items()} | {p: PREFIX + p for p in parts()}
    for n in numbers:
        if n in known:
            return known[n]
    for n in numbers:
        stem = re.fullmatch(r"(\w*\d)[a-z]?", n or "")
        hit = next((p for p in known if stem and re.fullmatch(re.escape(stem[1]) + "[a-z]?", p)), None)
        if hit:
            return known[hit]
    return None


def axes(n: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(right, down) of a print on a face with the outward normal n, as someone facing it reads it: the
    top of a tile from its front (-Z), a wall upright, a slope with its low edge down."""
    down = np.array([0, 0, -1.0]) if n[1] < -0.95 else np.array([0, 0, 1.0]) if n[1] > 0.95 else np.array([0, 1.0, 0])
    down = down - n * (down @ n)
    down /= np.linalg.norm(down)
    return np.cross(n, down), down


def on_face(tris: np.ndarray, n: np.ndarray, off: float) -> np.ndarray:
    """Which triangles (k, 3, 3; counter-clockwise) lie on the plane p @ n = off, facing n."""
    m = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    size = np.linalg.norm(m, axis=1)
    return (size > 1e-6) & (m @ n > AGREE * size) & (np.abs(tris @ n - off).max(1) < NEAR)


def triangles(name: str, files: list | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(colours, triangles) of a part, each triangle counter-clockwise from outside. files: filled with the
    subfiles each triangle is in, the outermost first."""
    from .ldraw_lib import find_file
    from .partcut import _read
    cols, out = [], []

    def walk(path, M, inv, col, depth, inside=()):
        winding, items = _read(path)
        R, t = M[:3, :3], M[:3, 3]
        ccw = (winding == "CCW") ^ inv ^ (np.linalg.det(R) < 0)
        for kind, c, data, sub, invnext in items:
            c = col if c == 16 else c
            if kind == 1:
                p = find_file(sub)
                if p and depth < 32:
                    x, y, z, *r = data
                    walk(p, M @ np.array([[*r[:3], x], [*r[3:6], y], [*r[6:], z], [0, 0, 0, 1.0]]), inv ^ invnext, c, depth + 1, (*inside, p))
            elif kind in (3, 4):
                q = data @ R.T + t
                q = q if ccw else q[::-1]
                for tri in ([q] if kind == 3 else [q[:3], q[[0, 2, 3]]]):
                    cols.append(c)
                    out.append(tri)
                    if files is not None:
                        files.append(inside)
    walk(find_file(name), np.eye(4), False, 16, 0)
    return np.array(cols), np.array(out, float).reshape(-1, 3, 3)


def planes(tris: np.ndarray) -> list[tuple[float, np.ndarray, float]]:
    """[(area, normal, offset)] of the planes the triangles lie on, the largest first."""
    m = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    size = np.linalg.norm(m, axis=1)
    ok = size > 1e-6
    tris, m, size = tris[ok], m[ok] / size[ok][:, None], size[ok]
    off, out, left = (m * tris[:, 0]).sum(1), [], np.ones(len(tris), bool)
    while left.any() and len(out) < PLANES:
        i = int(np.argmax(np.where(left, size, 0)))
        on = left & (m @ m[i] > AGREE) & (np.abs(off - off[i]) < NEAR)
        out.append((float(size[on].sum() / 2), m[i], float(off[i])))
        left &= ~on
    return sorted(out, key=lambda x: -x[0])


def pieces(p: np.ndarray) -> list[np.ndarray]:
    """The triangles (k, 3, 2) of a plane, in groups that lie apart: which of them are in each. By the
    rectangles round them, as the library's triangles meet without sharing corners."""
    lo, hi = p.min(1), p.max(1)
    group = np.arange(len(p))
    boxes = {i: [lo[i], hi[i], [i]] for i in range(len(p))}
    grown = True
    while grown and len(boxes) > 1:
        grown = False
        for i in list(boxes):
            if i not in boxes:
                continue
            a = boxes[i]
            for j in [j for j in boxes if j != i and (boxes[j][0] < a[1] + 0.05).all() and (boxes[j][1] > a[0] - 0.05).all()]:
                q = boxes.pop(j)
                a[0], a[1], a[2] = np.minimum(a[0], q[0]), np.maximum(a[1], q[1]), a[2] + q[2]
                grown = True
    for k, (_, _, on) in enumerate(boxes.values()):
        group[on] = k
    return [np.flatnonzero(group == k) for k in range(len(boxes))]


def side(n: np.ndarray) -> str:
    """Which side of the part a face with the outward normal n is on, by the axis nearest to it."""
    k = int(np.argmax(np.abs(n) - [2e-3, 0, 1e-3]))   # a slope of 45 degrees is a top
    return (("Left", "Right"), ("Top", "Bottom"), ("Front", "Back"))[k][int(n[k] > 0)]


def faces(part: str) -> tuple[np.ndarray, list[dict]]:
    """(the part's triangles, its flat faces a picture can go on, the largest first): each as an entry of
    flat_parts.json, with its key ("id") and the triangles that make it up ("tris")."""
    from .library import stamp
    return _faces(part, stamp())


@lru_cache(maxsize=8)
def _faces(part: str, _stamp: float) -> tuple[np.ndarray, list[dict]]:
    from .autoparts import ldraw_title
    from .ldraw_lib import find_file
    from .partcut import unpatternable
    if not re.fullmatch(r"\w[\w-]*", part) or find_file(part + ".dat") is None:
        raise ValueError(f"{part}.dat is not in your LDraw library")
    files = []
    _, tris = triangles(part + ".dat", files)
    out, title = [], " ".join(ldraw_title(part).split()) or part
    taken = np.zeros(len(tris), bool)
    for _, n, off in planes(tris) if len(tris) else []:
        n = np.round(n, 6) + 0.0
        n /= np.linalg.norm(n)
        u, v = axes(n)
        on = np.flatnonzero(on_face(tris, n, off) & ~taken)
        name = (side(n).lower(),)   # not where the library keeps prints off (partcut)
        on = on[[not any(unpatternable(f, name) for f in files[i]) for i in on]] if len(on) else on
        flat = np.stack([tris[on] @ u, tris[on] @ v], -1)
        for g in pieces(flat) if len(on) else []:
            p = flat[g].reshape(-1, 2)
            lo, (w, h) = p.min(0), np.ptp(p, axis=0)
            if min(w, h) < SMALLEST:
                continue
            taken[on[g]] = True
            o = u * lo[0] + v * lo[1] + n * off
            # by where it is, to a tenth of a unit: the same in every copy of the library
            where = [round(float(x) * 10) for x in (*(n * 100), *(o + u * w / 2 + v * h / 2), w, h)]
            r = lambda a: [round(float(x), 4) + 0.0 for x in a]  # noqa: E731
            out.append({"part": part, "title": title, "face": side(n), "x": round(float(w) / 20, 3), "z": round(float(h) / 20, 3),
                        "id": hashlib.sha256(json.dumps(where).encode()).hexdigest()[:8],
                        "origin": r(o), "u": r(u * w), "v": r(v * h), "tris": on[g].tolist()})
    return tris, sorted(out, key=lambda f: -f["x"] * f["z"])


def turned(p: dict, quarters: int) -> dict:
    """The face with its picture turned clockwise by that many quarters."""
    o, u, v = (np.array(p[k], float) for k in ("origin", "u", "v"))
    x, z = p["x"], p["z"]
    for _ in range(quarters % 4):
        o, u, v, x, z = o + u, v, -u, z, x
    return {**p, "origin": o.tolist(), "u": (u + 0.0).tolist(), "v": (v + 0.0).tolist(), "x": x, "z": z}


def picked(name: str) -> dict:
    """The entry of a face the user picked ("3941~1f2e3d4c", "3941~1f2e3d4cr1"), found in the part again."""
    m = PICKED.fullmatch(name)
    if not m:
        raise ValueError(f"{name} is not in the list of parts with a flat print face")
    f = next((f for f in faces(m[1])[1] if f["id"] == m[2]), None)
    if f is None:
        raise ValueError(f"{m[1]}.dat in your LDraw library doesn't have the face this print is on")
    f = turned(f, int(m[3] or 0))
    return {k: f[k] for k in ("title", "face", "x", "z", "origin", "u", "v")} | {"part": name, "picked": True, "turn": int(m[3] or 0)}


def cut_face(part: str, face: str, n: np.ndarray, off: float, within=None):
    """partcut.Cut of the part, its triangles on that plane as `face`. within (origin, u, v): only those
    in that rectangle, for a face the user picked."""
    from .partcut import cut_part

    def at(t):
        t = np.asarray(t, float)
        if not on_face(t[None], n, off)[0]:
            return None
        if within is not None:
            o, u, v = within
            for a in (u, v):
                k = (t - o) @ a / np.linalg.norm(a)
                if k.min() < -0.1 or k.max() > np.linalg.norm(a) + 0.1:
                    return None
        return face
    return cut_part(part + ".dat", at, faces=(face,))


def cut(p: dict) -> tuple[PartSpec, dict]:
    o, u, v = (np.array(p[k], float) for k in ("origin", "u", "v"))
    n = np.cross(v, u)
    n /= np.linalg.norm(n)
    face = p["face"]
    name = p["part"].split("~")[0]
    got = cut_face(name, face, n, float(o @ n), (o, u, v) if p.get("picked") else None)
    tris = got.tris.get(face, [])
    if not tris:
        raise ValueError(f"{name}.dat in your LDraw library has no flat face where the print goes")
    # the rectangle as two triangles, with texture positions counted from the bottom, as LEGO's are
    rect = np.array([[o, o + v, o + u + v], [o, o + u + v, o + u]])
    uv = np.array([[[0, 1], [0, 0], [1, 0]], [[0, 1], [1, 0], [1, 1]]], float)
    good, px, fill = lego_parts._vertex_cells(tris, rect, uv)
    kind = "photo" + "".join(c for c in p["part"].lower() if c.isalnum())
    spec = PartSpec(PREFIX + p["part"], kind, PREFIX + p["part"], p["title"], ((face, "photo"),))
    entry = {"design": spec.design, "kind": kind, "title": p["title"], "residual": 0.0, "common": got.common, "photo": True,
             "size": [p["x"], p["z"]], "turn": p.get("turn", 0),
             "faces": {face: {"obj": "photo", "cells": lego_parts._merge_cells(good, px), "plain": got.plain.get(face, []),
                              "fill": fill, "triangles": len(tris), "coverage": 1.0,
                              **({"with_print": got.with_print[face]} if got.with_print.get(face) else {})}}}
    return spec, entry


def _used_path() -> str:
    # a folder of its own: every .json beside the fits is read as one (plain_part.parts)
    return os.path.join(autoparts.cache_dir(), "photo", "parts.json")


def _used() -> list[dict]:
    """The entries of the parts used before: of the list by number, of a face picked whole."""
    try:
        with open(_used_path(), encoding="utf-8") as f:
            kept = json.load(f)
        return [p if isinstance(p, dict) else parts()[p] for p in kept
                if (isinstance(p, dict) and PICKED.fullmatch(str(p.get("part")))) or (isinstance(p, str) and p in parts())]
    except (OSError, ValueError):
        return []


def ensure(part: str) -> PartSpec:
    """The part ready to print on, remembered so it is there the next time the app starts. Of the list, or
    a face the user picked (PICKED)."""
    design, used = PREFIX + part, _used()
    p = parts().get(part) or next((q for q in used if q["part"] == part), None) or picked(part)
    if design not in lego_parts.BY_DESIGN:
        autoparts.register(*cut(p))
    if not any(q["part"] == part for q in used):
        os.makedirs(os.path.dirname(_used_path()), exist_ok=True)
        with open(_used_path(), "w", encoding="utf-8") as f:
            json.dump([q if q.get("picked") else q["part"] for q in used + [p]], f)
    return lego_parts.BY_DESIGN[design]


def load_used() -> None:
    """The parts used before, for the projects and prints saved with them."""
    for p in _used():
        try:
            autoparts.register(*cut(p))
        except Exception as e:  # noqa: BLE001 - one part gone from the library should not stop the app
            print(f"photo part {p['part']}: {type(e).__name__}: {e}", flush=True)
