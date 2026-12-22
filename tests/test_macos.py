"""The Mac app (macos/): its icon, its helper script, and building it."""
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "macos"))

import build_app  # noqa: E402
import icon  # noqa: E402

HELPER = str(ROOT / "macos" / "planner.sh")
ON_A_MAC = sys.platform == "darwin" and all(shutil.which(t) for t in ("osacompile", "iconutil", "codesign"))


def read_png(path):
    """(width, height, RGBA rows) of a PNG written by icon.write_png."""
    data = Path(path).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height, depth, colour = struct.unpack(">IIBB", data[16:26])
    assert (depth, colour) == (8, 6)  # 8-bit RGBA
    idat = data.index(b"IDAT")
    size = struct.unpack(">I", data[idat - 4:idat])[0]
    return width, height, zlib.decompress(data[idat + 4:idat + 4 + size])


class IconTests(unittest.TestCase):
    def test_render(self):
        image = icon.render(64)
        self.assertEqual((image.shape, str(image.dtype)), ((64, 64, 4), "uint8"))
        self.assertEqual(image[0, 0, 3], 0)  # transparent outside the tile
        self.assertEqual(image[32, 32, 3], 255)  # opaque inside
        self.assertEqual(tuple(image[32, 32, :3]), icon.ASPHALT)  # the road runs through the middle
        self.assertEqual(tuple(image[28, 15, :3]), icon.CREAM)  # the map, left of it

    def test_shrink_and_png(self):
        small = icon.shrink(icon.render(64), 16)
        self.assertEqual(small.shape, (16, 16, 4))
        with tempfile.TemporaryDirectory() as tmp:
            icon.write_png(Path(tmp) / "icon.png", small)
            width, height, rows = read_png(Path(tmp) / "icon.png")
        self.assertEqual((width, height), (16, 16))
        self.assertEqual(rows, b"".join(b"\0" + small[y].tobytes() for y in range(16)))


@unittest.skipUnless(os.name == "posix", "the helper is a bash script")
class HelperTests(unittest.TestCase):
    """planner.sh only touches the planner's own server, even if a process id has been reused."""

    def helper(self, *args):
        return subprocess.run(["bash", HELPER, *map(str, args)], capture_output=True, text=True)

    def test_stops_the_server(self):
        # a stand-in server: anything with webapp.py on its command line
        server = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "webapp.py"])
        reaped = threading.Thread(target=server.wait)  # as launchd reaps the real one
        reaped.start()
        self.assertEqual(self.helper("running", server.pid).returncode, 0)
        self.assertEqual(self.helper("stop", server.pid).returncode, 0)
        reaped.join(timeout=5)
        self.assertIsNotNone(server.returncode)
        self.assertNotEqual(self.helper("running", server.pid).returncode, 0)

    def test_leaves_other_processes_alone(self):
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            self.assertNotEqual(self.helper("running", other.pid).returncode, 0)
            self.assertEqual(self.helper("stop", other.pid).returncode, 0)
            self.assertIsNone(other.poll())  # still running
        finally:
            other.kill()
            other.wait()

    def test_start_explains_a_missing_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            done = self.helper("start", Path(tmp) / "moved", 8799, os.getpid())
        self.assertEqual(done.returncode, 1)
        self.assertIn("build the app again", done.stderr)
        self.assertEqual(self.helper("nonsense").returncode, 2)


@unittest.skipUnless(ON_A_MAC, "builds a macOS app")
class BuildTests(unittest.TestCase):
    def test_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = build_app.build(Path(tmp), port=8799, register=False)
            contents = app / "Contents"
            info = plistlib.loads((contents / "Info.plist").read_bytes())
            self.assertEqual(info["CFBundleIdentifier"], build_app.BUNDLE_ID)
            self.assertEqual(info["CFBundleShortVersionString"], build_app.version())
            self.assertTrue(info["OSAAppletStayOpen"])
            self.assertNotIn("CFBundleIconName", info)  # so applet.icns, ours, is the icon
            self.assertFalse((contents / "Resources" / "Assets.car").exists())
            self.assertEqual((contents / "Resources" / "applet.icns").read_bytes()[:4], b"icns")
            self.assertTrue((contents / "Resources" / "planner.sh").is_file())
            script = subprocess.run(["osadecompile", str(contents / "Resources" / "Scripts" / "main.scpt")],
                                    capture_output=True, text=True).stdout
            self.assertIn(f'return "{ROOT}"', script)
            self.assertIn('return "8799"', script)
            verify = subprocess.run(["codesign", "--verify", "--strict", str(app)], capture_output=True, text=True)
            self.assertEqual(verify.returncode, 0, verify.stderr)

    def test_folder_is_quoted_for_applescript(self):
        script = build_app.applescript(Path('/Users/me/my "maps"\\x'), 8765)
        self.assertIn('return "/Users/me/my \\"maps\\"\\\\x"', script)


if __name__ == "__main__":
    unittest.main()
