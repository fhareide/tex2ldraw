"""Fits made by hand (handfit): kept per mesh and LDraw part, and used by every fit of the two."""
import json
import os

import numpy as np
import pytest

from tex2ldraw import autoparts, geomdump, handfit
from tex2ldraw.ldraw_lib import find_file

EYE = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TEX2LDRAW_CONFIG", str(tmp_path / "settings.json"))


def test_a_place_is_kept_per_mesh_and_part_and_taken_back():
    handfit.keep("11", "aa", {"R": EYE, "t": [1, 2, 3]})
    handfit.keep("11", "bb.dat", {"R": EYE, "t": [4, 5, 6]})
    handfit.keep("112", "aa", {"R": EYE, "t": [7, 8, 9]})
    assert handfit.place("11", "aa.dat")[1] == (1, 2, 3) and set(handfit.for_mesh("11")) == {"aa", "bb"}
    handfit.keep("11", "aa", None)
    assert handfit.place("11", "aa") is None and handfit.place("11", "bb")
    handfit.keep("11", None, None)  # every part, and no other mesh whose name starts alike
    assert not handfit.for_mesh("11") and handfit.place("112", "aa")


def test_a_custom_parts_mesh_is_not_legos_of_the_same_name():
    handfit.keep("3001", "3001", {"R": EYE, "t": [1, 0, 0]}, autoparts.custom_root())
    assert handfit.place("3001", "3001") is None and handfit.place("3001", "3001", autoparts.custom_root())


@pytest.mark.parametrize("bad", [
    {"R": EYE, "t": [1, 2]}, {"R": EYE, "t": [1, 2, float("nan")]}, {"R": [[2, 0, 0], [0, 1, 0], [0, 0, 1]], "t": [0, 0, 0]},
    {"R": [[-1, 0, 0], [0, 1, 0], [0, 0, 1]], "t": [0, 0, 0]}])  # the last is a mirror image
def test_a_place_that_is_none_is_refused_and_a_damaged_file_is_as_if_empty(bad):
    with pytest.raises(ValueError):
        handfit.keep("11", "aa", bad)
    os.makedirs(os.path.dirname(handfit._path()))
    with open(handfit._path(), "w", encoding="utf-8") as f:
        json.dump({"11|aa": bad, "12|aa": {"R": EYE, "t": [0, 0, 0]}}, f)
    assert list(handfit.places()) == ["12|aa"]


def test_the_places_are_not_read_as_a_fit():
    assert os.path.dirname(handfit._path()) != autoparts.cache_dir()


@pytest.fixture
def brick(tmp_path, monkeypatch):
    """LDraw's 3003 as LEGO's mesh, turned and elsewhere."""
    if not find_file("3003.dat"):
        pytest.skip("no LDraw library")
    from tex2ldraw.ldraw_lib import STUD_RE, flatten_part
    Q = geomdump.quarter_turns((0, 0, 1))
    tris = flatten_part("3003.dat", skip=STUD_RE.match).tris @ Q.T + [50.0, 7.0, -3.0]
    objs = {"Shell": geomdump.FaceMesh(tris, np.zeros((len(tris), 3, 2)))}
    path = tmp_path / "3003.obj"
    path.write_text("")
    monkeypatch.setattr(geomdump, "load_obj", lambda p: objs)
    monkeypatch.setattr(geomdump, "obj_path", lambda d, root=None: str(path))
    return {"R": Q.T.round().tolist(), "t": (-np.array([50.0, 7.0, -3.0]) @ Q).tolist()}


def test_snap_lines_it_up_from_roughly_right(brick):
    for by in ((3.3, -4.1, 2.2), (-6.0, 5.0, 0.0), (0.0, 0.0, 0.0)):
        got = handfit.snap("3003", "3003", {"R": brick["R"], "t": np.add(brick["t"], by).tolist()})
        assert np.allclose(got["t"], brick["t"], atol=0.01) and got["R"] == brick["R"]
    assert handfit.measure("3003", "3003", got)["on"] > handfit.measure("3003", "3003", {**got, "t": np.add(got["t"], 5).tolist()})["on"] + 0.2


def test_every_fit_of_the_two_goes_by_the_place(brick):
    where = {"R": brick["R"], "t": np.add(brick["t"], [2.0, 0, 0]).tolist()}
    handfit.keep("3003", "3003", where)
    R, t, _ = geomdump.part_fit("3003", "3003.dat")
    assert np.allclose(R, where["R"]) and np.allclose(t, where["t"], atol=1e-3)
    at = [geomdump.part_mesh("3003", "3003.dat", **k)[0]["Shell"].tris for k in ({}, {"search": True}, {"turn": (1, 0, 3)})]
    want = geomdump.load_obj("")["Shell"].tris @ np.array(where["R"]).T + where["t"]
    assert np.allclose(at[0], want, atol=1e-3) and np.allclose(at[1], want, atol=1e-3)
    handfit.keep("3003", "3003", None)
    assert abs(geomdump.part_fit("3003", "3003.dat")[1] - np.array(where["t"])).max() > 1


def test_a_sticker_goes_on_the_part_as_placed(brick, monkeypatch):
    from tex2ldraw import stickers
    handfit.keep("3003", "3003", {"R": brick["R"], "t": brick["t"]})
    monkeypatch.setattr(stickers, "HOST_TOL", -1)  # no automatic fit is good enough
    fit = stickers.host_fit("3003")
    assert fit.part == "3003" and "by hand" in fit.reason and np.allclose(fit.t, brick["t"], atol=1e-3)
    handfit.keep("3003", "3003", None)
    fit = stickers.host_fit("3003")
    assert fit.part is None and fit.tried == "3003"  # what the page offers to place it on


def test_a_place_needs_an_ldraw_part():
    with pytest.raises(ValueError):
        autoparts.set_override("11099999", None, None, hand={"R": EYE, "t": [0, 0, 0]})
