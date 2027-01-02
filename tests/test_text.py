"""Recognised text redrawn from font outlines (text.py), with the OCR step stubbed."""
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from tex2ldraw import text as text_mod
from tex2ldraw.colors import load_ldconfig
from tex2ldraw.pipeline import Options, build_mesh, quantize_image
from tex2ldraw.score import mesh_check

COLORS = load_ldconfig()
FONT = next((n for n in ("Arial Bold", "Arial Black", "Verdana Bold", "Helvetica Bold") if n in text_mod.installed()), None)
needs_font = pytest.mark.skipif(FONT is None, reason="none of the test fonts is installed")


@needs_font
def test_glyph_strokes_are_straight():
    g = text_mod.glyph(text_mod.installed()[FONT], "H", (10, 20, 60, 100), tol=0.5)
    assert g.is_valid and g.area > 0
    x0, y0, x1, y1 = g.bounds
    assert (x0, y0, x1, y1) == pytest.approx((10, 20, 60, 100))
    # an H is all horizontal and vertical edges
    xs, ys = np.asarray(g.exterior.coords).T
    assert np.all((np.abs(np.diff(xs)) < 1e-9) | (np.abs(np.diff(ys)) < 1e-9))


def _hi(path, lean=0.0):
    """Black HI on white, the letters' edges a little wavy (like a scan)."""
    im = Image.new("RGBA", (240, 120), (255, 255, 255, 255))
    f = ImageFont.truetype(text_mod.installed()[FONT], 90)
    ImageDraw.Draw(im).text((30, 10), "HI", font=f, fill=(0, 0, 0, 255))
    a = np.asarray(im).copy()
    rows = np.arange(a.shape[0])
    for y in rows:  # shift each row by up to a pixel
        a[y] = np.roll(a[y], int(round(np.sin(y / 5.0))), axis=0)
    Image.fromarray(a).save(path)


@pytest.fixture
def fake_ocr(monkeypatch):
    def read(rgb):
        H, W = rgb.shape[:2]
        return [(np.float32([[0.05 * W, 0.02 * H], [0.95 * W, 0.02 * H], [0.95 * W, 0.98 * H], [0.05 * W, 0.98 * H]]),
                 "HI", 0.99)]
    monkeypatch.setattr(text_mod, "_ocr", read)


@needs_font
def test_text_becomes_font_outlines(tmp_path, fake_ocr):
    p = str(tmp_path / "hi.png")
    _hi(p)
    opt = Options(text=True, text_font=FONT, colors=2)
    q = quantize_image(p, opt, COLORS)
    res = build_mesh(q, opt, COLORS)
    (w,) = res.text
    assert w["text"] == "HI" and w["font"] == FONT and not w["skipped"] and w["fit"] > 0.8
    check = mesh_check(res.faces, res.work_w, res.work_h)
    assert check["open_edges"] == 0 and check["overused_edges"] == 0
    assert check["area_ratio"] == pytest.approx(1.0)
    # the letters' outlines are the font's: only horizontal and vertical edges (no scan wobble)
    codes = res.vectors["codes"]
    bg = max(set(codes), key=codes.count)  # white: the background and the letters' counters
    ink = {i for i, c in enumerate(codes) if c != bg}
    assert ink
    for c in res.vectors["chains"]:
        if c["left"] in ink or c["right"] in ink:
            d = np.abs(np.diff(np.asarray(c["pts"]), axis=0))
            assert np.all((d[:, 0] < 1e-6) | (d[:, 1] < 1e-6))


@needs_font
def test_text_vectors_rebuild_the_same_regions(tmp_path, fake_ocr):
    """The vectors a lettered trace hands the editor build the faces again without errors."""
    p = str(tmp_path / "hi.png")
    _hi(p)
    opt = Options(text=True, text_font=FONT, colors=2)
    q = quantize_image(p, opt, COLORS)
    res = build_mesh(q, opt, COLORS)
    again = build_mesh(q, opt, COLORS, vectors=res.vectors)
    assert again.vector_errors == []
    check = mesh_check(again.faces, again.work_w, again.work_h)
    assert check["open_edges"] == 0 and check["area_ratio"] == pytest.approx(1.0)


@needs_font
def test_unmatched_word_stays_traced(tmp_path, monkeypatch):
    p = str(tmp_path / "hi.png")
    _hi(p)
    monkeypatch.setattr(text_mod, "_ocr", lambda rgb: [(np.float32([[5, 2], [470, 2], [470, 235], [5, 235]]), "HIJK", 0.9)])
    opt = Options(text=True, text_font=FONT, colors=2)
    q = quantize_image(p, opt, COLORS)
    res = build_mesh(q, opt, COLORS)
    (w,) = res.text
    assert w["skipped"] and w["text"] == "HIJK"
    assert mesh_check(res.faces, res.work_w, res.work_h)["open_edges"] == 0


def test_recognition_failure_is_reported(tmp_path, monkeypatch):
    def broken(rgb):
        raise RuntimeError("no models")
    monkeypatch.setattr(text_mod, "_ocr", broken)
    words = text_mod.find_words(np.zeros((10, 10, 3), np.uint8), np.zeros((10, 10), np.int32), 1.0)
    assert len(words) == 1 and "no models" in words[0].skipped


@pytest.mark.parametrize("chars, joined", [("HU", False), ("Hi", True), ("HÜ", True)])
def test_only_a_letters_own_marks_join_it(chars, joined):
    # releases #25: a small x over a U is no part of it (its dot would be, over an i)
    from scipy import ndimage
    m = np.zeros((100, 100), bool)
    m[30:90, 10:30] = True   # first letter
    m[30:90, 50:70] = True   # second letter
    m[10:20, 55:65] = True   # a small mark over the second
    lab, _ = ndimage.label(m)
    boxes = text_mod._letter_boxes(lab, ndimage.find_objects(lab), (0, 0, 100, 100), chars, reach=30)
    assert len(boxes) == 2
    mark = int(lab[15, 60])
    assert (mark in boxes[1][1]) is joined
    assert boxes[1][0][0] == (10 if joined else 30)


def test_a_frame_round_a_one_line_word_is_no_letter():
    # releases #28: the frame's box is centred on the word, but its ink is all outside it
    from scipy import ndimage
    m = np.zeros((200, 300), bool)
    m[10:190, 10:290] = True
    m[20:180, 20:280] = False  # the frame
    m[80:120, 100:120] = True  # two letters
    m[80:120, 150:170] = True
    lab, _ = ndimage.label(m)
    boxes = text_mod._letter_boxes(lab, ndimage.find_objects(lab), (90, 75, 180, 125), "HI", reach=15)
    assert boxes is not None and len(boxes) == 2
    m[95:105, 170:280] = True  # a letter that runs into the frame
    lab, _ = ndimage.label(m)
    assert text_mod._letter_boxes(lab, ndimage.find_objects(lab), (90, 75, 180, 125), "HI", reach=15) is None


@needs_font
def test_any_installed_font_can_be_picked(tmp_path, fake_ocr):
    # releases #27: not only the fonts Auto tries
    every = text_mod.all_fonts(wait=True)
    others = text_mod.other_fonts()
    assert others and not set(others) & set(text_mod.installed())
    curated = {p.lower() for p in text_mod.installed().values()}
    assert all(every[n].lower() not in curated for n in others)
    name = next((n for n in others if "Arial" in n), others[0])
    p = str(tmp_path / "hi.png")
    _hi(p)
    opt = Options(text=True, text_font=name, colors=2)
    res = build_mesh(quantize_image(p, opt, COLORS), opt, COLORS)
    (w,) = res.text
    assert w["font"] == name and w["skipped"] != "font not installed"


@needs_font
@pytest.mark.parametrize("ink", [(39, 78, 51), (255, 255, 255), (0, 0, 0)])
def test_the_reader_sees_letters_on_a_transparent_print(tmp_path, monkeypatch, ink):
    """The hidden colour under the transparent pixels is the ink's: the letters must still show."""
    a = np.zeros((120, 240, 4), np.uint8)
    a[..., :3] = ink
    m = Image.new("L", (240, 120), 0)
    ImageDraw.Draw(m).text((30, 10), "HI", font=ImageFont.truetype(text_mod.installed()[FONT], 90), fill=255)
    a[..., 3] = np.asarray(m)
    p = str(tmp_path / "clear.png")
    Image.fromarray(a).save(p)
    seen = []
    monkeypatch.setattr(text_mod, "_ocr", lambda rgb: seen.append(rgb) or [])
    opt = Options(text=True, text_font=FONT, colors=1)
    build_mesh(quantize_image(p, opt, COLORS), opt, COLORS)
    (rgb,) = seen
    grey = rgb.astype(float).mean(2)
    assert abs(grey[2, 2] - np.mean(ink)) > 100 and np.ptp(grey) > 100


@needs_font
def test_a_word_marked_by_hand_needs_no_reader(tmp_path, monkeypatch):
    """Options.words: the letters in the box get the font's outlines; nothing is read."""
    p = str(tmp_path / "hi.png")
    _hi(p)
    monkeypatch.setattr(text_mod, "_ocr", lambda rgb: pytest.fail("read"))
    opt = Options(colors=2)
    q = quantize_image(p, opt, COLORS)
    dark = q.work_rgb.sum(2) < 200
    ys, xs = np.nonzero(dark)
    at = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
    opt.words = [("HI", at, FONT)]
    res = build_mesh(q, opt, COLORS)
    (w,) = res.text
    assert w["marked"] and w["font"] == FONT and not w["skipped"] and w["fit"] > 0.8
    assert mesh_check(res.faces, res.work_w, res.work_h)["open_edges"] == 0
    # too many letters: it says so and stays traced
    opt.words = [("H", at, FONT)]
    (w,) = build_mesh(q, opt, COLORS).text
    assert w["skipped"] == "2 shapes for 1 letters"


@needs_font
def test_a_marked_word_stands_in_for_the_one_read_there(tmp_path, fake_ocr):
    p = str(tmp_path / "hi.png")
    _hi(p)
    opt = Options(text=True, colors=2)
    q = quantize_image(p, opt, COLORS)
    ys, xs = np.nonzero(q.work_rgb.sum(2) < 200)
    # letters that fit badly are still used when they are marked
    opt.words = [("WO", (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1), FONT)]
    (w,) = build_mesh(q, opt, COLORS).text
    assert w["text"] == "WO" and w["marked"] and not w["skipped"]


def test_a_reader_that_fails_leaves_the_marked_words(monkeypatch):
    def fail(rgb):
        raise RuntimeError("offline")
    monkeypatch.setattr(text_mod, "_ocr", fail)
    words = text_mod.find_words(np.zeros((40, 40, 3), np.uint8), np.zeros((40, 40), np.int32), 1.0,
                                marked=[("A", (10, 10, 20, 20), "")])
    assert [(w.text, w.marked) for w in words] == [("", False), ("A", True)]
    assert "offline" in words[0].skipped


def _live(quarters: int):
    """LIVE in the test font, violet on yellow, turned that many quarters to the left: (rgb, codes, the letters' box)."""
    im = Image.new("RGB", (420, 200), (245, 220, 50))
    ImageDraw.Draw(im).text((40, 30), "LIVE", font=ImageFont.truetype(text_mod.installed()[FONT], 120), fill=(90, 60, 150))
    rgb = np.rot90(np.asarray(im), quarters).copy()
    codes = (rgb[..., 0] < 170).astype(np.int32) + 1
    ys, xs = np.nonzero(codes == 2)
    return rgb, codes, (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


@needs_font
@pytest.mark.parametrize("typed", [True, False])
@pytest.mark.parametrize("quarters", [0, 1, 3])
def test_a_turned_word_gets_its_letters_turned(monkeypatch, quarters, typed):
    rgb, codes, box = _live(quarters)
    x0, y0, x1, y1 = box
    corners = np.float32([[x0 - 4, y0 - 4], [x1 + 4, y0 - 4], [x1 + 4, y1 + 4], [x0 - 4, y1 + 4]])
    # the reader gives the text's own corners: turned to the left it reads upwards, from the bottom left
    monkeypatch.setattr(text_mod, "_ocr", lambda rgb: [(np.roll(corners, -{0: 0, 1: 3, 3: 1}[quarters], axis=0), "LIVE", 0.9)])
    (w,) = text_mod.find_words(rgb, codes, 0.5, FONT, marked=[("LIVE", box, FONT)] if typed else [], read=not typed)
    assert not w.skipped and w.fit > 0.9 and w.ink.shape == codes.shape
    assert w.ink.sum() == (codes == 2).sum()
    layer = np.zeros(codes.shape, np.uint8)
    for _, g in w.letters:
        text_mod._fill(layer, g)
    assert (layer.astype(bool) == (codes == 2)).mean() > 0.97
    at = [(g.centroid.x, g.centroid.y) for _, g in w.letters]   # L, I, V, E in the order they read
    along = [x for x, _ in at] if quarters == 0 else [-y if quarters == 1 else y for _, y in at]
    assert along == sorted(along)


@needs_font
def test_a_turned_word_builds_a_closed_mesh(tmp_path, monkeypatch):
    rgb, _, (x0, y0, x1, y1) = _live(3)
    p = str(tmp_path / "live.png")
    Image.fromarray(rgb).convert("RGBA").save(p)
    opt = Options(text=False, colors=2)
    q = quantize_image(p, opt, COLORS)
    k = q.work_rgb.shape[1] / rgb.shape[1]
    opt.words = [("LIVE", tuple(v * k for v in (x0, y0, x1, y1)), FONT)]
    res = build_mesh(q, opt, COLORS)
    assert not res.text[0]["skipped"] and res.text[0]["fit"] > 0.9
    check = mesh_check(res.faces, res.work_w, res.work_h)
    assert check["open_edges"] == 0 and check["area_ratio"] == pytest.approx(1.0)


def test_a_tall_line_is_read_both_ways_up(monkeypatch):
    from tex2ldraw import ocr
    tall = np.float32([[10, 5], [30, 5], [30, 95], [10, 95]])
    monkeypatch.setattr(ocr, "_load", lambda: {"det": None, "rec": None, "chars": []})
    monkeypatch.setattr(ocr, "_boxes", lambda det, bgr: [tall])
    img = np.zeros((100, 40, 3), np.uint8)
    img[:50] = 255   # light at the top: where a line that reads downwards begins

    def says(down, up):
        monkeypatch.setattr(ocr, "_read", lambda rec, chars, crop: down if crop[:, :10].mean() > 128 else up)
        return ocr.read(img)[0]
    corners, text, _ = says(("LIVE", 0.9), ("3AIT", 0.6))
    assert text == "LIVE" and corners[0].tolist() == [30, 5] and corners[1].tolist() == [30, 95]
    corners, text, _ = says(("3AIT", 0.6), ("LIVE", 0.9))
    assert text == "LIVE" and corners[0].tolist() == [10, 95] and corners[1].tolist() == [10, 5]
    corners, _, _ = says(("-", 0.9), ("-", 0.9))   # an upright bar, not a dash on its side
    assert corners.tolist() == tall.tolist()


# ---------- letters on outlines edited by hand ----------

WHITE, NAVY, RED = (244, 244, 244), (27, 42, 52), (180, 0, 0)


def _road(tmp_path, line=None, text="ROAD"):
    """ROAD over a red disc: (quantised, options, its outlines, the box round the word), in px."""
    im = Image.new("RGB", (512, 512), WHITE)
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(text_mod.installed()[FONT], 80)
    d.text((90, 60), text, font=f, fill=NAVY)
    if line:
        d.rectangle(line, fill=RED)
    d.ellipse((150, 260, 350, 460), fill=RED)
    p = str(tmp_path / "road.png")
    im.save(p)
    opt = Options()
    q = quantize_image(p, opt, COLORS)
    vec = build_mesh(q, opt, COLORS).vectors
    s = 1 / q.scale
    for c in vec["chains"]:
        c["pts"] = (np.asarray(c["pts"]) * s).round(3).tolist()
    x0, y0, x1, y1 = d.textbbox((90, 60), text, font=f)
    return q, opt, vec, (x0 - 4, y0 - 4, x1 + 4, y1 + 4)


def _letters(q, opt, vec, box, text="ROAD"):
    from tex2ldraw.pipeline import letter_vectors
    return letter_vectors(q, opt, vec, (text, box, FONT), (q.scale, q.scale), (0, 0))


def _built(q, opt, vec):
    work = {**vec, "chains": [{**c, "pts": (np.asarray(c["pts"]) * q.scale).tolist()} for c in vec["chains"]]}
    if vec.get("like"):
        work["like"] = {r: [(np.asarray(x) * q.scale).tolist() for x in rings] for r, rings in vec["like"].items()}
    res = build_mesh(q, opt, COLORS, vectors=work)
    assert res.vector_errors == []
    check = mesh_check(res.faces, res.work_w, res.work_h)
    assert check["open_edges"] == 0 and check["overused_edges"] == 0
    assert check["area_ratio"] == pytest.approx(1.0, abs=1e-6)
    areas = {}
    for f in res.faces:
        x, y = np.asarray(f[1]).T / q.scale
        areas[f[0]] = areas.get(f[0], 0) + 0.5 * abs(x @ np.roll(y, 1) - y @ np.roll(x, 1))
    return res, areas


def _disc(vec):
    return next(c for c in vec["chains"] if c["closed"] and min(p[1] for p in c["pts"]) > 240)


def _regions(vec):
    """(each region's shape, the largest one: the white round everything)."""
    from tex2ldraw.boundary import Chain
    from tex2ldraw.mesh import polygons_from_vectors
    polys, bad = polygons_from_vectors([Chain(np.asarray(c["pts"]), c["left"], c["right"], c["closed"])
                                        for c in vec["chains"]], vec["regions"], pinch=True)
    assert not bad
    return polys, max((r for r, p in enumerate(polys) if p is not None), key=lambda r: polys[r].area)


@needs_font
def test_letters_on_edited_outlines_leave_the_other_edits(tmp_path):
    q, opt, vec, box = _road(tmp_path)
    disc = _disc(vec)
    x, y = disc["pts"][5]
    disc["pts"][5] = [250 + 1.1 * (x - 250), 360 + 1.1 * (y - 360)]  # a dent outwards
    disc["mesh"] = True
    ground = _regions(vec)[1]
    inside = disc["left"] if disc["right"] == ground else disc["right"]
    vec["colours"] = {str(inside): 14}
    vec["pins"] = [disc["pts"][5], next(c for c in vec["chains"] if c is not disc and c["closed"])["pts"][0]]
    before = [list(p) for p in disc["pts"]]
    _, was = _built(q, opt, vec)
    new, info = _letters(q, opt, vec, box)
    assert info["font"] == FONT and not info["skipped"]
    now = _disc(new)
    assert now["pts"] == before and now["mesh"]
    assert new["pins"] == [before[5]]  # the one on an old letter went with it
    _, got = _built(q, opt, new)
    assert set(got) == set(was) and got[14] == pytest.approx(was[14])
    for c in got:  # each letter and the insides of R, O, A and D have their colours
        assert got[c] == pytest.approx(was[c], rel=0.05)
    # the same letters as on a print without edits
    plain = build_mesh(q, Options(words=[("ROAD", tuple(v * q.scale for v in box), FONT)]), COLORS)
    ys = lambda v, k: sorted((round(x * k), round(y * k)) for c in v["chains"] for x, y in c["pts"] if 0 < y * k < 200)
    assert len(ys(new, 1)) == len(ys(plain.vectors, 1 / q.scale))


@needs_font
def test_letters_moved_by_hand_stay_where_they_are(tmp_path):
    q, opt, vec, box = _road(tmp_path)
    like, ground = {}, _regions(vec)[1]
    for c in vec["chains"]:  # the word 40 px down, as Move does, each area keeps its colour by its old outline
        if c["closed"] and max(p[1] for p in c["pts"]) < 200:
            for r in (c["left"], c["right"]):
                if r != ground:
                    like.setdefault(str(r), []).append([list(p) for p in c["pts"][:-1]])
            c["pts"] = [[x, y + 40] for x, y in c["pts"]]
    vec["like"] = like
    new, _ = _letters(q, opt, vec, (box[0], box[1] + 40, box[2], box[3] + 40))
    ys = [p[1] for c in new["chains"] if c["closed"] and max(p[1] for p in c["pts"]) < 240 for p in c["pts"]]
    assert min(ys) > box[1] + 40 and max(ys) < box[3] + 40
    _, was = _built(q, opt, vec)
    _, got = _built(q, opt, new)
    assert set(got) == set(was) and all(got[c] == pytest.approx(was[c], rel=0.05) for c in got)


@needs_font
def test_letters_redrawn_twice_come_out_the_same(tmp_path):
    """Redrawn twice: the second time finds the font's letters and gives them again."""
    q, opt, vec, box = _road(tmp_path)
    one, _ = _letters(q, opt, vec, box)
    two, _ = _letters(q, opt, one, box)
    _, a = _built(q, opt, one)
    _, b = _built(q, opt, two)
    assert len(one["chains"]) == len(two["chains"])
    assert all(a[c] == pytest.approx(b[c], rel=0.02) for c in a)


@needs_font
def test_a_letter_that_reaches_over_another_outline_cuts_it(tmp_path):
    """Glyphs pushed over a red bar and off the picture: a closed mesh all the same."""
    from shapely.geometry import box as rect
    from shapely.ops import unary_union
    q, opt, vec, box = _road(tmp_path, line=(60, 150, 420, 170))
    polys, ground = _regions(vec)
    codes = vec["codes"]
    old = {r for r, p in enumerate(polys) if p is not None and p.bounds[3] < 149 and codes[r] != codes[ground]}
    ink = codes[min(old)]
    path = text_mod.installed()[FONT]
    glyphs = [text_mod.glyph(path, ch, r, 0.5) for ch, r in
              (("R", (-20, 100, 60, 200)), ("O", (100, 120, 180, 200)), ("H", (200, 110, 260, 165)), ("I", (262, 60, 280, 149.999)))]
    new, parts, letters = text_mod.swap_letters(vec, codes, polys, old, codes[ground], glyphs, rect(0, 0, 512, 512))
    new["colours"] = {str(r): ink if src < 0 else codes[src] for r, (_, src) in parts.items()}
    _, got = _built(q, opt, new)
    assert got[ink] == pytest.approx(unary_union(glyphs).intersection(rect(0, 0, 512, 512)).area, rel=1e-3)
    assert len(letters) == 4


@needs_font
def test_letters_say_why_they_cannot_be_redrawn(tmp_path):
    q, opt, vec, box = _road(tmp_path)
    with pytest.raises(text_mod.LetterError, match="letters"):
        _letters(q, opt, vec, box, "ROADWAYS AHEAD")
    with pytest.raises(text_mod.LetterError, match="no ink"):
        _letters(q, opt, vec, (400, 60, 470, 120))
