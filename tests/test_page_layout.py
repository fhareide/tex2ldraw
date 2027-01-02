"""The new layout has a place for everything the old one has."""
import os
import re

PAGE = os.path.join(os.path.dirname(__file__), "..", "tex2ldraw", "ui", "static", "index.html")


def test_every_tool_has_one_place_in_the_new_layout():
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    tools = page[page.index('<span id="vecTools"'):page.index('<label class="row" id="fadeRow"')]
    ids = re.findall(r'<(?:button|input|span)[^>]*? id="(\w+)"', tools)
    ids = [i for i in ids if i not in ("vecTools", "vecFill", "vecFolds")] + ["fillRow", "foldRow"]  # their labels go, with the tick in them
    new = page[page.index("const NL_GROUPS = ["):page.index("$(\"nlStrip\").innerHTML")]
    assert len(ids) > 30
    assert {i: new.count(f'"{i}"') for i in ids} == {i: 1 for i in ids}


def test_every_setting_has_one_place_in_the_new_layout():
    from html.parser import HTMLParser
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    new = page[page.index("const NL_SETS = ["):page.index("const NL_COUNT")]
    placed = [i.strip('"') for part in re.findall(r"\[([^\[\]]*)\]", new) for i in re.findall(r'"[^"]*"', part)]
    placed = [i for i in placed if i not in ("side",)] + ["saved", "saveRow"]
    assert len(placed) == len(set(placed)) > 40
    # each control of the old panel: its row, or something round it, has a place
    aside = page[page.index('<aside class="right" id="setAside">'):page.index('<div id="nlGroups">')]
    stack, lost = [], []

    class P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            stack.append((tag, a))
            if tag in ("input", "select", "button", "textarea"):
                me = a.get("id")
                if f"^{me}" not in placed and me not in placed and not any(x.get("id") in placed for _, x in stack) \
                        and not any(f"^{x}" in placed for x in rows.get(len(stack), [])):
                    lost.append(me or a.get("data-d"))
            if tag == "input":
                stack.pop()

        def handle_endtag(self, tag):
            while stack and stack.pop()[0] != tag:
                pass
    rows = {}
    P().feed(aside)
    # the groups' own Reset stands in for the sections' resets; a slider's number box and Auto sit in its row
    assert set(lost) == {"placeReset", "vecReset", "resetColors", "scaleN", "colorsAuto", "outOpen"}


def test_the_new_layouts_help_and_tooltips():
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    ids = set(re.findall(r' id="(\w+)"', page))
    helped = re.findall(r'^  "?\^?(\w+)"?: \["', page[page.index("const NL_HELP = {"):page.index("const NL_PIC")], re.M)
    assert len(helped) == len(set(helped)) > 40 and set(helped) <= ids
    # every setting that can be changed and put back is explained (its row's id, or its own)
    count = page[page.index("const NL_COUNT = {"):page.index("const nlVal")]
    row = {"mirrorSide": "mirrorSideRow", "cleanReach": "cleanReachRow"}
    assert {row.get(i, i) for i in re.findall(r'"(\w+)"', count)} <= set(helped)
    tips = page[page.index("const NL_TOOL = {"):page.index("const nlScale")]
    tools, other = tips.split("const NL_TIPS = {")
    short = re.findall(r'(vec\w+): "([^"]+)"', tools)
    rest = re.findall(r'"#(\w+)[^"]*": "([^"]+)"', other)
    assert len(short) > 20 and len(rest) > 20
    assert {i for i, _ in short + rest} <= ids
    assert [t for _, t in short if len(t) > 70] == [] and [t for _, t in rest if len(t) > 80] == []


def test_every_view_option_is_in_one_of_the_two_menus():
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    bar = page[page.index('<div class="seg" id="camSeg"'):page.index('<span id="nlBtns">')]
    rows = set(re.findall(r'<(?:label|span)[^>]*? id="(\w+Row)"', bar))
    new = page[page.index("const NL_PLACES = {"):page.index("const NL_SHADES")]
    assert {r: new.count(f'"{r}"') for r in rows} == {
        # the shading's radio buttons stand in for three of them, Edit in 3D for the fourth
        r: 0 if r in ("shadeRow", "edgesRow", "condRow", "outlRow") else 1 for r in rows}
    assert len(rows) > 10


def test_every_problem_leads_to_settings_that_are_in_the_groups():
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    sets = page[page.index("const NL_SETS = ["):page.index("const NL_COUNT")]
    fixes = page[page.index("const NL_FIXES = ["):page.index("function nlFix(")]
    rows = [re.findall(r'"([^"]+)"', r) for r in re.findall(r'", \[(.*)\]\],', fixes)]
    assert len(rows) == 10
    for r in rows:
        assert r and [i for i in r if f'"{i}"' not in sets] == []


def test_every_edit_by_hand_passes_the_notice():
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    assert "function commitVectors() {\n  if (handAsk()) return;" in page
    # besides that one, only undo, Discard edits and Restore edits set the outlines
    calls = re.findall(r"(?<!function )\bsetVectors\((.*)\);", page)
    assert sorted(calls) == ["JSON.parse(from.pop())", "S.lastVectors", "VE.vec", "null"]


def test_nothing_in_a_group_is_hidden_away():
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    sets = page[page.index("const NL_SETS = ["):page.index("const NL_COUNT")]
    outline = sets[sets.index('["outline"'):sets.index('["touch"')]
    # what an edit by hand locks is where the lock is told of
    locked = re.findall(r'"(\w+)"', re.search(r"const TRACING = \[(.*?)\];", page).group(1))
    rows = {"primSeg": "primSegRow"}
    assert [i for i in locked if i != "vecReset" and f'"^{i}"' not in outline and f'"{rows.get(i)}"' not in outline] == []
    assert "More settings" not in page


def test_the_new_layout_is_on_unless_the_old_one_was_chosen():
    """Saving any setting used to store "off", also for those who had never tried the new layout."""
    import json
    import shutil
    import subprocess

    import pytest
    if not shutil.which("node"):
        pytest.skip("needs node")
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    fn = page[page.index("function nlWanted("):]
    fn = fn[:fn.index("\n}\n") + 2]
    off, on, used = {"newLayout": "off"}, {"newLayout": "on"}, {"nl.views": "{}"}
    cases = [{}, off, {**on, **used}, {**off, **used}, {**off, **used, "layout": "new"}, {"layout": "old"}, {**on, "layout": "old"}]
    run = f"{fn}; console.log(JSON.stringify({json.dumps(cases)}.map((c) => nlWanted((k) => c[k.replace('tex2ldraw.', '')] || null))))"
    out = subprocess.run(["node", "-e", run], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [True, True, True, False, True, False, False]


def test_the_right_click_menu_has_every_tool_for_a_selection():
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    tools = page[page.index("const VTOOLS = ["):page.index("const VENDS")]
    names = [a if a != "null" else b for a, b in re.findall(r'^  \[(?:")?(\w+)(?:")?, (?:")?(\w+)', tools, re.M)]
    menu = re.findall(r'"(\w+)"', page[page.index("const VMENU = ["):page.index("const VMENU_NAME")])
    assert len(names) > 25 and len(menu) == len(set(menu))
    # Draw and Colour have rows of their own there; Grow and Shrink are keys
    assert set(names) - set(menu) == {"vecDraw", "vecColour", "grow", "shrink"} and set(menu) <= set(names)


def test_no_two_actions_share_a_default_key():
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    keys = page[page.index("const KEY_ACTIONS = ["):page.index("const KEY_RUN")]
    used = [k for ks in re.findall(r'", \[([^\]]*)\]\]', keys) for k in re.findall(r'"([^"]+)"', ks)]
    assert len(used) > 30 and len(used) == len(set(used))


def test_a_new_print_starts_with_every_setting_at_its_default():  # issue 99
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()

    def body(name):
        start = page.index(f"function {name}(")
        return page[start:page.index("\n}\n", start)]
    saved = set(re.findall(r'\$\("(\w+)"\)', body("formSettings")))
    shown = set(re.findall(r'"(\w+)"', body("formShow")))
    # those a print gets of its own in selectImage
    assert saved - shown <= {"part", "name", "title", "headType", "px", "pz"}
    assert "formShow(NEWPRINT)" in body("selectImage")
