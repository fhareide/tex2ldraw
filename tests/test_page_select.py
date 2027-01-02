"""Ctrl/Cmd-click in Vectors: the page's own code, run in Node (skipped where there is none)."""
import json
import os
import re
import shutil
import subprocess

import pytest

PAGE = os.path.join(os.path.dirname(__file__), "..", "tex2ldraw", "ui", "static", "index.html")
NODE = shutil.which("node")
FUNCTIONS = ("isEnd", "linked", "vecPicks", "togglePick", "setPicks", "linesToPicks", "segmentAt", "clickLine",
             "takeLine", "selectLine", "loopPaths")
CONSTS = ("pickKey", "onWhole")

# Chain 0: a loop with a cut (points 5, 6 and 7 are inside it). 1 and 2: two open lines meeting at (50, 50).
SETUP = """
const mirrorHidden = () => false;
const loop = [[10, 0], [20, 5], [20, 15], [10, 20], [0, 15], [8, 11], [9, 10], [8, 9], [0, 5]];
const VE = { el: { lines: [] }, sel: null, sel2: null, more: [], lines: new Set(), vec: { chains: [
  { closed: true, pts: [...loop, [10, 0]] },
  { closed: false, pts: [[30, 50], [40, 50], [50, 50]] },
  { closed: false, pts: [[50, 50], [60, 50], [70, 50]] },
] } };
const ctrlPoint = (ci, k) => { const s = { ci, k }; linesToPicks(onWhole(s)); togglePick(s); };  // as vecDown does
const state = () => ({ lines: [...VE.lines], picks: vecPicks().map((s) => VE.vec.chains[s.ci].pts[s.k]),
                       paths: loopPaths().map((l) => [l.closed, l.pts]) });
"""


@pytest.fixture(scope="module")
def run():
    if not NODE:
        pytest.skip("needs Node")
    with open(PAGE, encoding="utf-8") as f:
        source = f.read()
    out = [SETUP]
    for name in CONSTS:
        out.append(re.search(rf"^const {name} = .*$", source, re.M).group(0))
    for name in FUNCTIONS:
        out.append(re.search(rf"^function {name}\((?:[^\n]*}}$|.*?^}}$)", source, re.M | re.S).group(0))
    code = "\n".join(out)

    def run(steps):
        done = subprocess.run([NODE, "-"], input=f"{code}\n{steps}\nconsole.log(JSON.stringify(state()));",
                              capture_output=True, text=True, timeout=60)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)
    return run


def test_points_of_a_cut_come_out_of_a_whole_line(run):
    got = run("takeLine(0, false); for (const k of [5, 6, 7]) ctrlPoint(0, k);")
    assert got["lines"] == [] and len(got["picks"]) == 6
    (closed, pts), = got["paths"]  # one path round the shape, from one side of the cut to the other
    assert not closed and len(pts) == 6
    assert sorted([pts[0], pts[-1]]) == [[0, 5], [0, 15]]


def test_a_loops_first_point_comes_out_and_goes_in_again(run):
    assert [10, 0] not in run("takeLine(0, false); ctrlPoint(0, 0);")["picks"]
    got = run("takeLine(0, false); ctrlPoint(0, 0); ctrlPoint(0, 0);")
    assert [10, 0] in got["picks"] and got["paths"][0][0]


def test_a_click_on_a_piece_takes_both_its_points_out(run):
    got = run("takeLine(0, false); clickLine(0, [8.5, 10.5], true);")  # between points 5 and 6
    assert len(got["picks"]) == 7 and not {(8, 11), (9, 10)} & {tuple(p) for p in got["picks"]}


def test_a_point_two_whole_lines_share_comes_out_of_both(run):
    got = run("takeLine(1, false); takeLine(2, true); ctrlPoint(1, 2);")
    assert got["lines"] == [] and sorted(got["picks"]) == [[30, 50], [40, 50], [60, 50], [70, 50]]


def test_other_whole_lines_stay_whole(run):
    got = run("takeLine(0, false); takeLine(1, true); ctrlPoint(0, 6);")
    assert got["lines"] == [1] and len(got["picks"]) == 8


def test_the_first_point_selected_can_be_taken_out(run):
    assert run("setPicks([{ ci: 1, k: 0 }, { ci: 1, k: 1 }]); ctrlPoint(1, 0);")["picks"] == [[40, 50]]
