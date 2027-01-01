import os

from tex2ldraw import config

old_download_dirs = config.old_download_dirs  # conftest turns it off for every other test


def _fresh(tmp_path, monkeypatch, **saved):
    monkeypatch.setenv("TEX2LDRAW_CONFIG", str(tmp_path / "cfg" / "settings.json"))
    monkeypatch.setattr(config, "_cache", None)
    if config.work_dir.__name__ == "work_dir":  # not this computer's own work folder
        monkeypatch.setattr(config, "work_dir", lambda: str(tmp_path / "default"))
    if saved:
        config.save(saved)


def test_downloads_live_beside_the_settings(tmp_path, monkeypatch):
    _fresh(tmp_path, monkeypatch, out_dir=str(tmp_path / "parts"))
    assert config.builder_dir() == os.path.join(str(tmp_path / "cfg"), "builder-app")
    config.save({"out_dir": str(tmp_path / "elsewhere")})  # the output folder moves, the downloads don't
    assert config.builder_dir() == os.path.join(str(tmp_path / "cfg"), "builder-app")


def test_downloads_already_in_the_output_folder_stay_there(tmp_path, monkeypatch):
    # Before 0.20.4 they were in <output folder>/builder-app: changing that folder lost them (issue #8).
    old = tmp_path / "parts"
    (old / "builder-app" / "textures").mkdir(parents=True)
    _fresh(tmp_path, monkeypatch, out_dir=str(old))
    assert config.builder_dir() == str(old / "builder-app")
    assert config.ldd_out_dir() == str(old / "ldd")
    config.save({"out_dir": str(tmp_path / "elsewhere")})
    monkeypatch.setattr(config, "_cache", None)  # and after a restart
    assert config.builder_dir() == str(old / "builder-app")


def test_downloads_found_in_the_default_output_folder(tmp_path, monkeypatch):
    # The output folder was changed before updating: the downloads are still in the default one.
    default = tmp_path / "Documents" / "tex2ldraw"
    (default / "builder-app").mkdir(parents=True)
    monkeypatch.setattr(config, "work_dir", lambda: str(default))
    _fresh(tmp_path, monkeypatch, out_dir=str(tmp_path / "Dropbox"))
    assert config.builder_dir() == str(default / "builder-app")


def test_downloads_from_before_are_still_read(tmp_path, monkeypatch):
    # Issue #8: the output folder was changed and more parts fetched since, so there are downloads
    # in both the new output folder (pinned) and the default one: both are listed, nothing moves.
    monkeypatch.setattr(config, "old_download_dirs", old_download_dirs)
    default = tmp_path / "Documents" / "tex2ldraw"
    (default / "builder-app" / "GeomDump" / "OBJ").mkdir(parents=True)
    (default / "builder-app" / "GeomDump" / "OBJ" / "3814.obj").write_text("o Shell\n")
    monkeypatch.setattr(config, "work_dir", lambda: str(default))
    new = tmp_path / "Dropbox"
    (new / "builder-app" / "textures").mkdir(parents=True)
    _fresh(tmp_path, monkeypatch, out_dir=str(new))
    assert config.builder_dir() == str(new / "builder-app")
    assert config.old_download_dirs("builder-app") == [str(default / "builder-app")]
    from tex2ldraw import builder_app, geomdump
    assert builder_app.textures_dirs() == [str(new / "builder-app" / "textures"), str(default / "builder-app" / "textures")]
    assert geomdump.obj_path("3814", str(tmp_path / "none")) == str(default / "builder-app" / "GeomDump" / "OBJ" / "3814.obj")


# -- Documents/tex2ldraw became Documents/Tex2LDraw (issue #100) ------------------
def _home(tmp_path, monkeypatch):
    """A home of its own, with the settings and work folder where they are by default."""
    for var in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(var, str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    for var in ("TEX2LDRAW_WORK", "TEX2LDRAW_CONFIG"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(config, "_cache", None)
    (tmp_path / "Documents").mkdir()
    return str(tmp_path / "Documents" / "tex2ldraw"), str(tmp_path / "Documents" / "Tex2LDraw")


def test_a_new_users_work_folder_has_the_apps_name(tmp_path, monkeypatch):
    _, new = _home(tmp_path, monkeypatch)
    assert not config.rename_work_dir()
    assert config.work_dir() == new and not os.path.exists(new)
    assert config.get("out_dir") == os.path.join(new, "Single parts")


def test_an_existing_work_folder_is_kept_whatever_the_disk(tmp_path, monkeypatch):
    import json
    from tex2ldraw import project
    old, new = _home(tmp_path, monkeypatch)
    mine = os.path.join(old, "projects", "Mine")
    project.Project.open(mine, create=True, name="Mine")
    os.makedirs(tmp_path / "cfg" / "tex2ldraw")
    (tmp_path / "cfg" / "tex2ldraw" / "settings.json").write_text(json.dumps(
        {"out_dir": os.path.join(old, "loose"), "projects_dir": str(tmp_path / "other"), "downloads_dir": old}))
    (tmp_path / "cfg" / "tex2ldraw" / "projects.json").write_text(json.dumps(
        {"list": [mine], "recent": [mine], "last": mine, "earlier": True}))
    one = os.path.isdir(new)  # upper and lower case are the same here
    assert config.rename_work_dir() == one and not config.rename_work_dir()
    assert os.listdir(tmp_path / "Documents") == ["Tex2LDraw" if one else "tex2ldraw"]
    now = new if one else old
    assert config.work_dir() == now
    assert config.get("out_dir") == os.path.join(now, "loose")
    assert config.projects_dir() == str(tmp_path / "other")  # a folder of one's own is left alone
    assert config.get("downloads_dir") == old and os.path.isdir(old)
    os.makedirs(os.path.join(old, "builder-app"))
    assert old_download_dirs("builder-app") == []  # the one folder isn't read twice
    assert project.listed() == project.recent() == [os.path.join(now, "projects", "Mine")]
    assert project.last() == os.path.join(now, "projects", "Mine") and project.looked_for_earlier()


def test_a_work_folder_that_cant_be_renamed_is_used_as_it_is(tmp_path, monkeypatch):
    old, _ = _home(tmp_path, monkeypatch)
    os.makedirs(os.path.join(old, "projects"))

    def refuse(a, b):
        raise PermissionError("open in another program")
    monkeypatch.setattr(config.os, "rename", refuse)
    assert not config.rename_work_dir()
    assert os.path.isdir(os.path.join(config.work_dir(), "projects"))


def test_two_folders_apart_keep_the_old_one(tmp_path, monkeypatch):
    # Linux: Tex2LDraw and tex2ldraw can both be there, and the work is in the old one
    old, new = _home(tmp_path, monkeypatch)
    os.makedirs(old)
    monkeypatch.setattr(config, "_one_folder", lambda a, b: False)
    assert not config.rename_work_dir()
    assert config.work_dir() == old
    assert config.respell(os.path.join(old, "x")) == os.path.join(old, "x")
