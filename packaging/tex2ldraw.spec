# PyInstaller spec for the standalone app:  pyinstaller packaging/tex2ldraw.spec
# Windows: dist/tex2ldraw.exe (one file). macOS: dist/tex2ldraw.app. Linux: dist/tex2ldraw (one file).
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
    import tomllib
    VERSION = tomllib.load(f)["project"]["version"]
datas = [(os.path.join(ROOT, "tex2ldraw", "data"), os.path.join("tex2ldraw", "data")),
         (os.path.join(ROOT, "tex2ldraw", "ui", "static"), os.path.join("tex2ldraw", "ui", "static")),
         (os.path.join(ROOT, "LICENSE"), "."), (os.path.join(ROOT, "CREDITS.md"), ".")]

# What asks LEGO's Builder app is a built program of its own, lego-bridge (packaging/get_lego_bridge.py),
# put in as it is: lego_program.installed() finds it. Its own needs stay out, should they be installed here.
NOT_SHIPPED = ["UnityPy", "texture2ddecoder", "etcpak", "astc_encoder", "fmod_toolkit",
               "pyfmodex", "tpk_ar", "archspec"]
BRIDGE = os.path.join(SPECPATH, "build", "lego-bridge")
PRIVATE = [os.path.join(ROOT, *p) for p in (("samples",), ("tex2ldraw", "data", "builder_parts.json.gz"),
                                            ("tex2ldraw", "data", "builder_sets.json"))]
if os.path.isdir(BRIDGE) and not os.environ.get("TEX2LDRAW_WITHOUT_LEGO"):
    if gone := [p for p in PRIVATE if not os.path.exists(p)]:
        raise SystemExit(f"Not here: {', '.join(gone)}. Run packaging/get_lego_bridge.py again")
    bridge = Tree(BRIDGE, prefix="lego-bridge")
    datas.append((PRIVATE[0], "samples"))  # config.SAMPLES: next to the tex2ldraw package
elif os.environ.get("TEX2LDRAW_WITHOUT_LEGO"):
    bridge = []
else:
    raise SystemExit("No lego-bridge to put in the app: run packaging/get_lego_bridge.py first, "
                     "or set TEX2LDRAW_WITHOUT_LEGO=1 for an app that can't ask LEGO's Builder app")

from PyInstaller.utils.hooks import collect_all, copy_metadata
datas += copy_metadata("tex2ldraw")  # so tex2ldraw.__version__ resolves in the frozen app
binaries, hidden = [], ["tex2ldraw.ui.window", "tex2ldraw.cli_tool", "tex2ldraw.handover"]

# keyring finds its backends (Windows Credential Manager, macOS Keychain) through entry points
from PyInstaller.utils.hooks import collect_submodules
datas += copy_metadata("keyring")
hidden += collect_submodules("keyring.backends")

# text recognition (Options.text): onnxruntime's native libraries; fontTools is imported lazily and
# loads its font tables by name
d, b, h = collect_all("onnxruntime")
datas += d
binaries += b
hidden += h + collect_submodules("fontTools.ttLib.tables") + ["fontTools.pens.basePen", "fontTools.pens.boundsPen"]

a = Analysis([os.path.join(SPECPATH, "launcher.py")], pathex=[ROOT], datas=datas, binaries=binaries,
             hiddenimports=hidden,
             excludes=["pytest", "matplotlib", *NOT_SHIPPED])
# of tex2ldraw's own metadata only the version is needed, not the lists of its source files
a.datas = [t for t in a.datas if not (t[0].startswith("tex2ldraw") and "-info" in t[0]
                                      and os.path.basename(t[0]) not in ("METADATA", "PKG-INFO"))]
pyz = PYZ(a.pure)

if sys.platform == "darwin":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="tex2ldraw", console=False)
    coll = COLLECT(exe, a.binaries, a.datas, bridge, name="tex2ldraw")
    app = BUNDLE(coll, name="tex2ldraw.app", bundle_identifier="no.hareide.tex2ldraw",
                 icon=os.path.join(SPECPATH, "icon.icns"),
                 info_plist={"CFBundleName": "Tex2LDraw", "CFBundleDisplayName": "Tex2LDraw",
                             "CFBundleShortVersionString": VERSION,
                             "NSHighResolutionCapable": True})
else:
    splash = []
    if sys.platform == "win32":  # the one file takes seconds to unpack, before any of the app runs
        from PyInstaller.building.splash import Splash

        class AppSplash(Splash):
            """With the animation, and hidden when another program runs the app for its answers (splash.tcl)."""
            def generate_script(self):
                with open(os.path.join(SPECPATH, "splash.tcl"), encoding="utf-8") as f:
                    first, then = f.read().split("# -- PyInstaller's own splash script goes here (tex2ldraw.spec) --")
                script = first + super().generate_script() + "\n" + then
                with open(self.script_name, "w", encoding="utf-8") as f:
                    f.write(script)
                return script

        splash = AppSplash(os.path.join(SPECPATH, "splash.png"), binaries=a.binaries, datas=a.datas,
                           always_on_top=False, max_img_size=(10000, 10000))  # as it is: it holds every frame
        splash = [splash, splash.binaries]
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, bridge, *splash, [], name="tex2ldraw",
              console=False, upx=False, runtime_tmpdir=None,
              icon=os.path.join(ROOT, "tex2ldraw", "ui", "static", "icon.ico"))
