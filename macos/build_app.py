#!/usr/bin/env python3
"""Build New Roads Planner.app, the web app as a Mac app you can double-click.

    .venv/bin/python macos/build_app.py

makes "New Roads Planner.app" in the project folder. Double-click it to start the planner
and open it in your browser, and quit it (⌘Q, or Quit from its Dock icon's menu) to stop the
planner. Click its Dock icon to open the page again.

Keep it in the Dock, or move it to Applications, if you like. It remembers where the project
folder is, so build it again if you move that. It's an AppleScript app (`osacompile`), signed
to run on this Mac only, with planner.sh doing the work and an icon drawn by icon.py.
"""
from __future__ import annotations

import argparse
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # the project folder, which the app runs the planner from
sys.path.insert(0, str(HERE))

import icon  # noqa: E402

NAME = "New Roads Planner"
BUNDLE_ID = "local.new-roads-planner"
LSREGISTER = ("/System/Library/Frameworks/CoreServices.framework/Frameworks/"
              "LaunchServices.framework/Support/lsregister")


def version() -> str:
    """The web app's version, from webapp.py (without importing it)."""
    found = re.search(r'^VERSION = "([^"]+)"', (ROOT / "webapp.py").read_text(encoding="utf-8"), re.M)
    return found.group(1) if found else "0"


def applescript(folder: Path, port: int) -> str:
    """launcher.applescript, filled in."""
    quoted = str(folder).replace("\\", "\\\\").replace('"', '\\"')
    source = (HERE / "launcher.applescript").read_text(encoding="utf-8")
    return source.replace("{{FOLDER}}", quoted).replace("{{PORT}}", str(port))


def _run(*command: str) -> None:
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"{command[0]} failed: {(done.stderr or done.stdout).strip()}")


def build(out_dir: Path, port: int = 8765, register: bool = True) -> Path:
    """Make the app in `out_dir`, replacing any earlier build, and return its path."""
    app = Path(out_dir) / f"{NAME}.app"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        source = tmp / "launcher.applescript"
        source.write_text(applescript(ROOT, port), encoding="utf-8")
        built = tmp / app.name
        _run("osacompile", "-s", "-o", str(built), str(source))  # -s: stays open until you quit it

        resources = built / "Contents" / "Resources"
        shutil.copy2(HERE / "planner.sh", resources / "planner.sh")
        icon.write_iconset(tmp / "icon.iconset")
        _run("iconutil", "-c", "icns", "-o", str(resources / "applet.icns"), str(tmp / "icon.iconset"))
        (resources / "Assets.car").unlink(missing_ok=True)  # holds the default icon, which would win

        plist = built / "Contents" / "Info.plist"
        info = plistlib.loads(plist.read_bytes())
        info.pop("CFBundleIconName", None)
        for key in [k for k in info if k.startswith("NS") and k.endswith("UsageDescription")]:
            del info[key]  # it doesn't use the camera, contacts, other apps and so on
        info.update(CFBundleIdentifier=BUNDLE_ID, CFBundleName=NAME, CFBundleDisplayName=NAME,
                    CFBundleShortVersionString=version(), CFBundleVersion=version())
        plist.write_bytes(plistlib.dumps(info))
        _run("codesign", "--force", "--sign", "-", str(built))  # "-": to run on this Mac only

        if app.exists():
            shutil.rmtree(app)
        shutil.move(str(built), str(app))
    if register and os.path.exists(LSREGISTER):  # so Finder and the Dock pick up a new icon
        subprocess.run([LSREGISTER, "-f", str(app)], capture_output=True)
    return app


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765, help="port the planner uses (default 8765)")
    ap.add_argument("--output", type=Path, default=ROOT,
                    help="folder to put the app in (default: the project folder)")
    args = ap.parse_args(argv)
    if sys.platform != "darwin":
        ap.error("this builds a macOS app, so it needs a Mac")
    for tool in ("osacompile", "iconutil", "codesign"):
        if not shutil.which(tool):
            ap.error(f"{tool} is missing; it comes with macOS")
    if not (ROOT / ".venv").is_dir():
        print("Note: there's no .venv in the project folder yet, so the app can't start the planner "
              "until you follow the README's install steps.")

    running = subprocess.run(["pgrep", "-f", f"{NAME}.app/Contents/MacOS/applet"], capture_output=True)
    app = build(args.output, args.port)
    print(f"Built {app}\nDouble-click it to start the planner. Quit it to stop the planner.")
    if running.returncode == 0:
        print(f"{NAME} is open: quit it and open it again to use this build.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
