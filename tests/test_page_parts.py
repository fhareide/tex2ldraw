"""The Part list's search and where a picture starts on a face: the page's own code, run in Node."""
import json
import os
import re
import shutil
import subprocess

import pytest

PAGE = os.path.join(os.path.dirname(__file__), "..", "tex2ldraw", "ui", "static", "index.html")
NODE = shutil.which("node")


@pytest.fixture(scope="module")
def run():
    if not NODE:
        pytest.skip("no Node")
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    code = [re.search(rf"^const {n} = .*$", page, re.M).group(0) for n in ("partWords", "partOrder", "samePlace")]
    code += [re.search(rf"^function {n}\(.*?^}}$", page, re.M | re.S).group(0) for n in ("partHas", "placeOn")]
    setup = "let S = { parts: [] }; const PLACE_FOR = () => ({ x: 0, y: 0, s: 100, sy: null });\n" + "\n".join(code)

    def go(js):
        out = subprocess.run([NODE, "-e", f"{setup}\nconsole.log(JSON.stringify((() => {{ {js} }})()))"],
                             capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(out.stdout)
    return go


def test_a_part_is_found_by_number_or_name(run):
    find = """const parts = [["3066", "Brick 1 x 4 without Centre Studs"], ["30104", "Chain"], ["3010", "Brick 1 x 4"], ["3009", "Brick 1 x 6"],
      ["2454", "Brick 1 x 2 x 5"], ["98138", "Tile 1 x 1 Round"]].map(([part, title]) => ({ part, title }));
    const find = (q) => { const w = partWords(q); return parts.filter((p) => partHas(p.part, p.title, w)).sort(partOrder(w)).map((p) => p.part); };
    """
    assert run(find + 'return [find("3010"), find("brick 1x4"), find("BRICK 1 x 6"), find("round tile"), find("x 40")]') == [
        ["3010", "30104"], ["3066", "3010"], ["3009"], ["98138"], []]


def test_a_picture_keeps_its_proportions_on_the_face(run):
    at = 'S.parts = [{ design: "f", size: [3, 1.2] }]; const on = (w, h, d = "f") => { S.data = { width: w, height: h }; const p = placeOn(d); return [p.s, p.sy]; };'
    assert run(at + "return [on(250, 100), on(500, 100), on(100, 100), on(500, 100, 'other')]") == [
        [100, None], [100, 50], [40, 100], [100, None]]
    assert run("return [samePlace({ x: 0, y: 0, s: 100, sy: null }, { x: 0, y: 0, s: 100, sy: 100 }), samePlace({ x: 1, y: 0, s: 100 }, { x: 0, y: 0, s: 100 })]") == [True, False]


def test_the_parts_with_a_flat_face_are_offered_and_labelled():
    from tex2ldraw import flatparts
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    assert "3010" in flatparts.parts() and 'id="partFind"' in page and "flatLabel(p)" in page
