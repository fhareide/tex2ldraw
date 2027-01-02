"""The part's edges in Vectors (issue #74): the page's own code, run in Node (skipped where there is none)."""
import json
import os
import re
import shutil
import subprocess

import pytest

PAGE = os.path.join(os.path.dirname(__file__), "..", "tex2ldraw", "ui", "static", "index.html")
NODE = shutil.which("node")
FUNCTIONS = ("isEnd", "linked", "vecPicks", "setPicks", "foldsNow", "segCross", "foldSnap", "foldCrossings", "foldSpot",
             "foldNear", "foldPoints")
CONSTS = ("pickKey", "foldsAll", "FOLD_PX", "FOLD_LDU", "pinKey")

# An upright edge at x 50 and one across at y 80 meeting it, and a short gentle one; a square over the upright one.
SETUP = """
const mirrorLocked = () => false, mirrorHidden = () => false, show3d = () => false, buildLines = () => {}, commitVectors = () => {};
const selectLine = () => VE.lines.clear(), frameEdge = () => null, constrain = (a, q) => q, $ = () => E, E = { textContent: "" };
const unit = () => U.u, svgUnit = () => U.u, U = { u: 1 }, V3 = {}, O3 = {}, PINS = new Set(), pinSet = () => PINS, texStretch = () => [0.1, 0.1];
const S = { data: { ldu: { folds: [[50, 0, 50, 80, 22.5], [0, 80, 100, 80, 22.5], [90, 10, 94, 10, 5]] } } };
const VE = { el: {}, sel: null, sel2: null, more: [], lines: new Set([0]), vec: { chains: [
  { closed: true, left: 1, right: 0, pts: [[20, 20], [70, 20], [70, 60], [51, 60], [20, 60], [20, 20]] },
] } };
"""


@pytest.fixture(scope="module")
def run():
    if not NODE:
        pytest.skip("needs Node")
    with open(PAGE, encoding="utf-8") as f:
        source = f.read()
    out = [SETUP]
    for name in CONSTS:
        out.append(re.search(rf"^const [^\n]*\b{name} = .*$", source, re.M).group(0))
    for name in FUNCTIONS:
        out.append(re.search(rf"^function {name}\((?:[^\n]*}}$|.*?^}}$)", source, re.M | re.S).group(0))
    code = "\n".join(dict.fromkeys(out))

    def run(steps):
        done = subprocess.run([NODE, "-"], input=f"{code}\n{steps}", capture_output=True, text=True, timeout=60)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)
    return run


def test_a_point_snaps_to_the_edge_and_to_a_corner(run):
    got = run("""console.log(JSON.stringify([foldSnap([53, 40]), foldSnap([53, 77]), foldSnap([60, 40]),
      foldSnap([53, 40], { ctrlKey: true }), foldSnap([53, 76], null, 0), foldSnap([53, 76], null, 1)]));""")
    assert got == [[50, 40], [50, 80], None, None, [50, 76], [53, 80]]


def test_no_snapping_while_the_edges_are_off_or_not_drawn(run):
    got = run("""V3.noFolds = true; const a = foldSnap([53, 40]); V3.noFolds = false; VE.el.o3 = true;
      console.log(JSON.stringify([a, foldSnap([53, 40])]));""")
    assert got == [None, None]


def test_short_gentle_edges_count_only_zoomed_in(run):
    assert run("const a = foldsNow().length; U.u = 0.2; console.log(JSON.stringify([a, foldsNow().length]));") == [2, 3]


def test_a_new_point_goes_onto_the_crossing(run):
    got = run("console.log(JSON.stringify([foldSpot({ ci: 0, k: 0, q: [46, 20] }).q, foldSpot({ ci: 0, k: 0, q: [30, 20] }).q]));")
    assert got == [[50, 20], [30, 20]]


def test_points_at_edges_adds_or_moves_a_point_at_each_crossing(run):
    steps = "foldPoints(); console.log(JSON.stringify([VE.vec.chains[0].pts, vecPicks().length]));"
    pts, n = run(steps)
    assert pts == [[20, 20], [50, 20], [70, 20], [70, 60], [50, 60], [20, 60], [20, 20]] and n == 2
    pts, n = run('PINS.add(pinKey([51, 60]));' + steps)  # a pinned point stays
    assert [51, 60] in pts and n == 1
