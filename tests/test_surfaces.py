import numpy as np
import pytest
from PIL import Image, ImageDraw
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from tex2ldraw.colors import load_ldconfig
from tex2ldraw.pipeline import Options, convert
from tex2ldraw.score import mesh_check
import os

from tex2ldraw.geomdump import DEFAULT_GEOMDUMP
from tex2ldraw.ldraw_lib import find_file, flatten_text
from tex2ldraw.surfaces import HEAD_R, PROJECTIONS, SURFACES, head_base, head_lines, surface_for

HAVE_DUMP = os.path.isfile(os.path.join(DEFAULT_GEOMDUMP, "OBJ", "3626.obj"))
UV_NAMES = {"head-front": "1_0_VME_11003626_2DP_Front_1.png", "head-back": "1_0_VME_11003626_2DP_Back_1.png",
            "torso-front": "1_0_VME_11003814_2DP_Front_1.png", "torso-back": "1_0_VME_11003814_2DP_Back_2.png"}
CASES = [(n, proj) for proj in PROJECTIONS for n in sorted(SURFACES) if n.split("-")[0] in ("head", "torso")]

COLORS = load_ldconfig()


def _texture(path, size=512):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, code in enumerate((4, 1, 0, 14)):
        x = 60 + i * 100
        d.ellipse([x, 120 + 40 * i, x + 120, 260 + 40 * i], fill=COLORS[code].rgb + (255,))
    d.rectangle([0, 425, size, 465], fill=COLORS[2].rgb + (255,))  # crosses the whole width
    im.save(path)


@pytest.fixture(scope="module", params=CASES, ids=[f"{n}-{proj}" for n, proj in CASES])
def converted(request, tmp_path_factory):
    name, proj = request.param
    if proj == "geomdump" and not HAVE_DUMP:
        pytest.skip("GeomDump not available")
    # Named like a real texture so a GeomDump refit finds its mesh object.
    p = str(tmp_path_factory.mktemp("s") / UV_NAMES[name])
    _texture(p)
    surface = surface_for(name, p, projection=proj)
    if proj == "geomdump":
        assert surface.mapping.startswith("Original geom")
    return name, convert(p, Options(), surface)


def test_stored_lego_projection_matches_geomdump():
    if not HAVE_DUMP:
        pytest.skip("GeomDump not available")
    from tex2ldraw.surfaces import LEGO_HEAD, LEGO_TORSO, _fitted
    for side, obj in (("front", "VME_11003626_2DP_Front_1"), ("back", "VME_11003626_2DP_Back_1")):
        m, _ = _fitted(f"head-{side}", "3626", obj, DEFAULT_GEOMDUMP)
        assert abs(m.su - LEGO_HEAD.su) < 0.05 and abs(m.sv - LEGO_HEAD.sv) < 0.05
        assert abs(m.cu - LEGO_HEAD.cu) < 0.5 and abs(m.cv - LEGO_HEAD.cv) < 0.5
    for side, obj in (("front", "VME_11003814_2DP_Front_1"), ("back", "VME_11003814_2DP_Back_2")):
        M, _ = _fitted(f"torso-{side}", "3814", obj, DEFAULT_GEOMDUMP)
        assert np.abs(M - LEGO_TORSO[side]).max() < 0.01


def _xyz(res):
    for code, pts, cell in res.faces:
        yield code, res.surface.cells[cell].map(pts)


def test_watertight_in_texture_space(converted):
    _, res = converted
    domain = unary_union([Polygon(c.poly).buffer(0) for c in res.surface.cells])
    m = mesh_check(res.faces, res.work_w, res.work_h, domain=domain)
    assert m["open_edges"] == 0 and m["overused_edges"] == 0
    assert m["area_ratio"] == pytest.approx(1.0, abs=1e-6)


def test_faces_on_part_surface_and_facing_out(converted):
    name, res = converted
    kind, side = name.split("-")
    for _, p in _xyz(res):
        n = -np.cross(p[1] - p[0], p[2] - p[0])  # CW winding: outward normal is -(e1 x e2)
        c = p.mean(0)
        if kind == "torso":
            assert np.allclose(p[:, 2], -10 if side == "front" else 10, atol=1e-6)
            outward = np.array([0, 0, -1 if side == "front" else 1])
        else:
            r = np.hypot(p[:, 0], p[:, 2])
            assert np.all(r <= HEAD_R + 1e-6) and np.all(r >= 8 - 1e-6)
            assert np.all((p[:, 2] <= 1e-6) if side == "front" else (p[:, 2] >= -1e-6))
            outward = np.array([c[0], 0, c[2]])
            if c[1] < 4 or c[1] > 17:  # rims also face up / down
                outward = outward + np.array([0, -1 if c[1] < 4 else 1, 0]) * 5
        assert n @ outward > 0, f"face at {c} faces inward"


def test_quads_are_planar(converted):
    _, res = converted
    for _, p in _xyz(res):
        if len(p) == 4:
            n = np.cross(p[1] - p[0], p[2] - p[0])
            assert abs(n @ (p[3] - p[0])) / (np.linalg.norm(n) + 1e-12) < 1e-6


@pytest.mark.parametrize("proj", PROJECTIONS)
def test_head_cells_are_quads(proj, tmp_path):
    """One cell per 22.5 degree facet and ring row, mapped piecewise where it must be, so a cell
    no print touches is one quad, not two triangles."""
    if proj == "geomdump" and not HAVE_DUMP:
        pytest.skip("GeomDump not available")
    p = str(tmp_path / UV_NAMES["head-front"])
    _texture(p)
    surface = surface_for("head-front", p, projection=proj)
    assert len(surface.cells) == 8 * 9 and all(len(c.poly) == 4 for c in surface.cells)
    res = convert(p, Options(), surface)
    printed = {f[2] for f in res.faces if f[0] != 16}
    plain = [f for f in res.faces if f[2] not in printed]
    assert plain and all(len(f[1]) == 4 for f in plain)
    assert len(plain) == len({f[2] for f in plain})


def test_written_part_is_ccw_and_faces_out(converted):
    """The .dat says BFC CERTIFY CCW, and read back its faces still face out of the part."""
    from tex2ldraw.ldraw_lib import flatten_text
    from tex2ldraw.ldraw_out import face_lines, part_text
    name, res = converted
    kind, side = name.split("-")
    cells = res.surface.cells
    text, _ = part_text([("Print", face_lines(res.faces, lambda p, c: cells[c].map(p)))], title="t", name="t.dat",
                        cond_lines=False)
    assert "0 BFC CERTIFY CCW" in text.splitlines()
    flat = flatten_text(text)
    assert len(flat.tris) and np.all(flat.tri_winding == 1)
    for p in flat.tris:
        n = np.cross(p[1] - p[0], p[2] - p[0])  # CCW winding: outward normal is e1 x e2
        c = p.mean(0)
        outward = np.array([0, 0, -1 if side == "front" else 1]) if kind == "torso" else np.array([c[0], 0, c[2]])
        if kind == "head" and (c[1] < 4 or c[1] > 17):
            outward = outward + np.array([0, -1 if c[1] < 4 else 1, 0]) * 5
        assert n @ outward > 0, f"face at {c} faces inward"


def test_merge_flat_ring_round_a_hole():
    # Four flat cells round a hole (a stud's rim): merged whole they would have a hole and were all
    # kept apart, cuts and all; now they merge as far as they can without closing the ring.
    from tex2ldraw.surfaces import Cell, merge_flat
    A = np.array([[0.1, 0, 0], [0, 0.1, 0], [0, 0, 5.0]])
    sq = lambda x0, y0, x1, y1: np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)
    ring = [sq(0, 0, 30, 10), sq(20, 10, 30, 30), sq(0, 20, 20, 30), sq(0, 10, 10, 20)]
    out = merge_flat([Cell(p, A) for p in ring])
    assert len(out) == 2


def test_a_fit_never_replaces_the_hand_made_torso_and_head():
    # Issue #8: fitting design 3814 (a family lookup did) replaced torso-front/back, so saving the
    # torso the page still knew raised a bare StopIteration.
    from tex2ldraw import autoparts
    from tex2ldraw.surfaces import CURVED_PARTS, HAND_MADE, part_for_surface
    before = {d: CURVED_PARTS[d] for d in HAND_MADE}
    for d in HAND_MADE:
        assert autoparts.ensure(d, {}) is None
    assert {d: CURVED_PARTS[d] for d in HAND_MADE} == before
    assert part_for_surface("torso-front") == "973" and part_for_surface("head-back") == "3626c"
    with pytest.raises(ValueError, match="no part has the surface"):
        part_for_surface("nothing-front")


def test_head_types_use_their_own_subparts():
    # releases #34: the head types differ only in their stud; each print goes on its type's subpart
    from tex2ldraw.surfaces import base_lines
    sub = lambda lines: [l.split()[-1] for l in lines]
    assert sub(base_lines("3626c", {"front"})) == [r"s\3626cs01.dat"]                  # with the back
    assert sub(base_lines("3626c", {"front", "back"}, head_type="3626c")) == [r"s\3626cs02.dat"]
    assert sub(base_lines("3626c", {"front"}, head_type="28621")) == [r"s\28621s01.dat", r"s\3626bs04.dat"]
    assert sub(base_lines("3626c", {"front", "back"}, head_type="28621")) == [r"s\28621s01.dat"]
    assert sub(base_lines("3626c", {"front"}, head_type="3626b")) == [r"s\3626bs02.dat", r"s\3626bs04.dat"]
    assert sub(base_lines("3626c", {"front"}, head_type="3626a")) == [r"s\3626as01.dat"]
    assert sub(base_lines("3626c", {"back"}, head_type="28621"))[0] == r"s\28621s01.dat"  # and the plain front
    with pytest.raises(ValueError):
        base_lines("3626c", {"back"}, head_type="3626a")  # its only subpart has the back of the head


@pytest.mark.skipif(not find_file("3626c.dat"), reason="needs the LDraw library")
@pytest.mark.parametrize("sides,pieces", [
    ({"front"}, []), ({"front", "back"}, []),
    ({"front", "back"}, ["1 16 0 4 0 13 0 0 0 13 0 0 0 -13 1-8cyli.dat"])])
@pytest.mark.parametrize("kind", ["3626b", "3626c", "28621"])
def test_a_printed_head_has_the_plain_heads_conditional_lines_once(sides, pieces, kind):
    def ends(cond):
        return [tuple(sorted(tuple(np.round(p, 1) + 0.0) for p in line[:2])) for line in cond]
    rest = head_base(sides, kind) + pieces  # pieces: a plain area written as a primitive
    lines = head_lines(sides, rest)
    assert lines[0].startswith("0 // ") and all(line.startswith("5 24 ") for line in lines[1:])
    plain = set(ends(flatten_text(f"1 16 0 0 0 1 0 0 0 1 0 0 0 1 {kind}.dat").cond))
    text = "\n".join(rest + lines)
    assert plain <= set(ends(flatten_text(text).cond))
    assert head_lines(sides, rest + lines) == []  # nothing left to add, so nothing twice
    if pieces:
        assert len(lines) < len(head_lines(sides, head_base(sides, kind)))


def test_a_fold_is_drawn_whatever_points_its_lines_name():
    from tex2ldraw.surfaces import _fold_drawn
    line = np.array([[0, 0, 0], [0, 10, 0], [5, 0, 1], [-5, 0, 1]], float)
    other = np.array([[[0, 10, 0], [0, 0, 0], [-10, 7, 2], [10, 3, 2]]], float)  # turned, other points of both faces
    halves = np.array([[[0, 0, 0], [0, 10, 0], [5, 0, 1], [-5, 0, 0]],  # one face and the tangent, from each side
                       [[0, 0, 0], [0, 10, 0], [5, 0, 0], [-5, 0, 1]]], float)
    assert _fold_drawn(line, other) and _fold_drawn(line, halves)
    assert not _fold_drawn(line, halves[:1])  # the other half is the print's to add
    assert not _fold_drawn(line, other + (0, 1, 0)) and not _fold_drawn(line, other[:0])


@pytest.mark.skipif(not find_file("3626c.dat") or not find_file("t16o6250.dat"), reason="needs the LDraw library")
def test_plain_areas_on_both_sides_of_a_head_leave_the_same_lines():  # issue 103
    def lines(x):
        return head_lines({"front"}, head_base({"front"}) + [f"1 16 0 4 0 {x} 0 0 0 -6.4 0 0 0 -8 t16o6250.dat"])
    left, right = lines(-8), lines(8)
    assert len(left) == len(right) < len(head_lines({"front"}, head_base({"front"})))


def test_a_plain_side_gets_no_lines_of_its_own():
    assert head_lines(set(), []) == []


@pytest.mark.parametrize("proj", ["lego", "geomdump"])
def test_a_wide_head_texture_lies_as_the_square_one_of_the_same_print(tmp_path, proj):
    """Releases #109: LEGO drew 1009280 again in a newer layout. Its hearing aid and lips, on rows 157-391
    of the square texture, are on rows 150-400 of the wide one, and belong at the same heights."""
    def heights(size, rows):
        p = str(tmp_path / f"{size[0]}_0_VME_11003626_2DP_Front_1.png")
        Image.new("RGBA", size).save(p)
        s = surface_for("head-front", p, projection=proj).scaled(*size)
        out = []
        for row in rows:
            q = np.array([[size[0] / 2 + 1.0, row]])
            c = next(c for c in s.cells if Polygon(c.poly).buffer(1e-6).contains(Point(q[0])))
            out.append(float(c.map(q)[0, 1]))
        return np.array(out)
    assert np.abs(heights((512, 512), (157, 391)) - heights((1024, 512), (150, 400))).max() < 0.3


def test_a_head_meshs_uvs_follow_the_layout_of_its_texture():
    from tex2ldraw.surfaces import head_uvs
    old = np.array([[[6, 84.5], [256, 141.9], [506, 438.2]]]) / 512
    new = np.array([[[1, 57.1], [256, 130.6], [511, 456.0]]]) / 512
    old[..., 1], new[..., 1] = 1 - old[..., 1], 1 - new[..., 1]
    for mesh in (old, new):
        assert np.allclose(head_uvs(mesh, "wide"), new) and np.allclose(head_uvs(mesh, "old"), old)
    full = head_uvs(old, "full")  # the oldest meshes, where the face fills the picture (releases #110)
    assert np.allclose((1 - full[0, :, 1]) * 512, [-7.3, 77.5, 515.4], atol=0.2)
    assert np.allclose(head_uvs(full, "old"), old) and np.allclose(head_uvs(full, "wide"), new)


@pytest.mark.parametrize("size, box, want", [
    ((512, 512), (60, 92, 450, 420), "old"), ((512, 512), (5, 3, 505, 509), "full"), ((512, 256), (5, 2, 505, 254), "full"),
    ((1024, 512), (100, 60, 900, 450), "wide"), ((512, 512), (0, 0, 512, 512), "old")])
def test_a_print_for_the_oldest_head_fills_its_picture(tmp_path, size, box, want):
    """Releases #110: 3626cpr3062's first print (rows 3-509) came out half as large again; LEGO's second is on
    rows 92-420 of the same mould. A picture without transparency tells nothing."""
    from tex2ldraw.surfaces import head_layout
    p = tmp_path / "1006063_0_VME_11003626_2DP_Front_1.png"
    im = Image.new("RGBA", size)
    im.paste((0, 0, 0, 255), box)
    im.save(p)
    assert head_layout(str(p)) == want


def test_a_heads_layout_can_be_picked_and_other_parts_ignore_it(tmp_path):
    p = str(tmp_path / "1_0_VME_11003626_2DP_Front_1.png")
    Image.new("RGBA", (512, 512)).save(p)
    top = lambda proj: surface_for("head-front", p, projection=proj).cells[0].poly[:, 1].min()  # noqa: E731
    assert top("lego-old") == top("lego") and top("lego-new") != top("lego")
    a, b = (surface_for("torso-front", p, projection=x) for x in ("lego", "lego-new"))
    assert np.allclose(a.cells[0].affine, b.cells[0].affine)


@pytest.mark.parametrize("placement", [{"scale": 95.0}, {"offset_x": 2.0}, {"scale": 90.0, "offset_y": 3.0}])
def test_the_pictures_frame_leaves_no_points_on_the_torsos_sides(tmp_path, placement):
    """Issue #107: a see-through print moved or made smaller on the torso. Its frame crosses the
    torso's sides, and each crossing was a corner with part colour all round it."""
    import cv2
    from tex2ldraw.pipeline import Options, build_mesh, prepare_surface, quantize_image
    from tex2ldraw.colors import load_ldconfig
    from tex2ldraw.surfaces import surface_for
    im = np.zeros((256, 256, 4), np.uint8)
    cv2.line(im, (20, 180), (235, 195), (40, 30, 20, 255), 7)
    cv2.line(im, (128, 0), (128, 120), (40, 30, 20, 255), 7)  # runs to the frame's top: cuts the ground there
    path = str(tmp_path / "p.png")
    cv2.imwrite(path, im)
    opt, colors = Options(**placement), load_ldconfig(None)
    surface, pad = prepare_surface(surface_for("torso-front"), 256, 256)
    q = quantize_image(path, opt, colors, (0, 0, 0, 0))
    res = build_mesh(q, opt, colors, surface, pad=pad, placed=False)
    edited = build_mesh(q, opt, colors, surface, vectors=res.vectors, pad=pad, placed=False)
    for r in (res, edited):
        assert len({f[0] for f in r.faces}) == 2
        for c in r.surface.cells:
            ring = np.asarray(c.poly)
            pts = np.vstack([f[1] for f in r.faces])
            for a, b in zip(ring, np.roll(ring, -1, axis=0)):
                d, L = b - a, np.linalg.norm(b - a)
                off = np.abs(d[0] * (pts - a)[:, 1] - d[1] * (pts - a)[:, 0]) / L
                t = (pts - a) @ d / L
                assert not ((off < 1e-3) & (t > 0.01) & (t < L - 0.01)).any()
        ring = np.asarray(r.surface.cells[0].poly)
        whole = 0.5 * abs(np.dot(ring[:, 0], np.roll(ring[:, 1], 1)) - np.dot(ring[:, 1], np.roll(ring[:, 0], 1)))
        got = sum(0.5 * abs(np.dot(f[1][:, 0], np.roll(f[1][:, 1], 1)) - np.dot(f[1][:, 1], np.roll(f[1][:, 0], 1)))
                  for f in r.faces)
        assert got == pytest.approx(whole, rel=1e-6)


def test_fold_lines_are_where_the_part_bends():
    from tex2ldraw.surfaces import fold_lines
    flat = fold_lines(surface_for("torso-front").merged())
    assert len(flat) and set(flat[:, 4]) == {180.0}  # a flat print: only its own border
    head = fold_lines(surface_for("head-front").merged())
    inner = head[head[:, 4] < 180]
    upright = inner[np.abs(inner[:, 0] - inner[:, 2]) < 0.01]
    assert len(set(upright[:, 0].round(2))) >= 7  # the head's sides, one fold each 22.5 degrees
    assert 15 < np.median(upright[:, 4]) < 25
