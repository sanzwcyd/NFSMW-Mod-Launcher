import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("NFSMW_LAUNCHER_HOME", tempfile.mkdtemp())

from core import engine, gamecheck, tpf  # noqa: E402
from core.config import Config  # noqa: E402
from core.runner import classify  # noqa: E402

DDS = b"DDS " + b"\0" * 124


def make_zip(path, files, password=None):
    d = tempfile.mkdtemp()
    for name, data in files.items():
        with open(os.path.join(d, name), "wb") as f:
            f.write(data)
    cmd = [b"zip", b"-q", b"-j"]
    if password is not None:
        cmd += [b"-P", password]
    cmd += [os.fsencode(path)] + [os.fsencode(os.path.join(d, n)) for n in files]
    subprocess.run(cmd, check=True)


class TpfTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def _tpf(self, files, name="m.tpf"):
        z = os.path.join(self.tmp, "x.zip")
        if os.path.exists(z):
            os.remove(z)
        make_zip(z, files, password=tpf._PW)
        with open(z, "rb") as f:
            raw = f.read()
        out = os.path.join(self.tmp, name)
        with open(out, "wb") as f:
            f.write(tpf.xor_bytes(raw))
        return out

    def test_xor_is_symmetric_and_handles_tail(self):
        for n in (0, 1, 3, 4, 5, 7, 100):
            data = bytes(range(n))
            self.assertEqual(tpf.xor_bytes(tpf.xor_bytes(data)), data)

    def test_valid_tpf(self):
        p = self._tpf({"texmod.def": b"0xABCDEF01|a.dds\r\n12345678|b.dds\r\n", "a.dds": DDS, "b.dds": DDS})
        r = tpf.inspect(p)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["textures"], 2)
        self.assertEqual(r["unpacked_bytes"], 2 * len(DDS))

    def test_missing_texture_flagged(self):
        p = self._tpf({"texmod.def": b"AAAA0001|a.dds\nAAAA0002|gone.dds\n", "a.dds": DDS})
        r = tpf.inspect(p)
        self.assertFalse(r["ok"])
        self.assertTrue(any("tidak ada di dalam file" in s for s in r["problems"]))

    def test_invalid_image_flagged(self):
        p = self._tpf({"texmod.def": b"AAAA0001|a.dds\n", "a.dds": b"NOTADDS" + b"\0" * 50})
        r = tpf.inspect(p)
        self.assertFalse(r["ok"])
        self.assertTrue(any("bukan DDS" in s for s in r["problems"]))

    def test_garbage_and_wrong_extension(self):
        g = os.path.join(self.tmp, "g.tpf")
        with open(g, "wb") as f:
            f.write(os.urandom(500))
        self.assertFalse(tpf.inspect(g)["ok"])
        t = os.path.join(self.tmp, "a.rar")
        with open(t, "wb") as f:
            f.write(b"x")
        self.assertIn("Format tidak didukung", tpf.inspect(t)["problems"][0])
        self.assertFalse(tpf.inspect(os.path.join(self.tmp, "nope.tpf"))["ok"])

    def test_plain_zip_without_def(self):
        z = os.path.join(self.tmp, "p.zip")
        make_zip(z, {"x.dds": DDS})
        r = tpf.inspect(z)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["textures"], 1)


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.game = os.path.join(self.tmp, "game")
        os.makedirs(self.game)
        self.fake = os.path.join(self.tmp, "gMod.dll")
        open(self.fake, "wb").write(b"FAKE-GMOD")
        self._orig = (engine.engine_dll, engine.EXPECTED_SHA256, engine.d3dx9_dll, engine._system_has_d3dx9)
        engine.engine_dll = lambda: self.fake
        engine.EXPECTED_SHA256 = engine.sha256_file(self.fake)
        engine.d3dx9_dll = lambda: os.path.join(self.tmp, "none.dll")
        engine._system_has_d3dx9 = lambda: True

    def tearDown(self):
        engine.engine_dll, engine.EXPECTED_SHA256, engine.d3dx9_dll, engine._system_has_d3dx9 = self._orig

    def test_apply_writes_modlist_and_dll(self):
        engine.apply(self.game, [r"C:\m\a.tpf", r"C:\m\b.tpf"])
        self.assertEqual(engine.status(self.game), "installed")
        with open(os.path.join(self.game, "modlist.txt")) as f:
            self.assertEqual(f.read().splitlines(), [os.path.normpath(r"C:\m\a.tpf"), os.path.normpath(r"C:\m\b.tpf")])

    def test_foreign_dll_backed_up_and_restored(self):
        orig = os.path.join(self.game, "d3d9.dll")
        open(orig, "wb").write(b"OTHER-WRAPPER")
        self.assertEqual(engine.status(self.game), "foreign")
        engine.apply(self.game, [])
        self.assertTrue(os.path.exists(os.path.join(self.game, engine.BACKUP_NAME)))
        steps = engine.restore(self.game)
        self.assertEqual(open(orig, "rb").read(), b"OTHER-WRAPPER")
        self.assertFalse(os.path.exists(os.path.join(self.game, "modlist.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.game, engine.MANIFEST_NAME)))
        self.assertTrue(any("asli dikembalikan" in s for s in steps))

    def test_second_foreign_dll_with_existing_backup_is_refused(self):
        open(os.path.join(self.game, "d3d9.dll"), "wb").write(b"OTHER")
        open(os.path.join(self.game, engine.BACKUP_NAME), "wb").write(b"OLDER")
        with self.assertRaises(engine.EngineError):
            engine.apply(self.game, [])
        self.assertEqual(open(os.path.join(self.game, "d3d9.dll"), "rb").read(), b"OTHER")

    def test_restore_on_clean_folder_is_noop(self):
        self.assertEqual(engine.restore(self.game), [])

    def test_tampered_engine_is_refused(self):
        open(self.fake, "wb").write(b"TAMPERED")
        with self.assertRaises(engine.EngineError):
            engine.apply(self.game, [])
        self.assertFalse(os.path.exists(os.path.join(self.game, "d3d9.dll")))

    def test_repeat_apply_updates_modlist(self):
        engine.apply(self.game, ["a.tpf"])
        engine.apply(self.game, [])
        self.assertEqual(open(os.path.join(self.game, "modlist.txt")).read(), "")
        self.assertEqual(engine.status(self.game), "installed")


class OtherTests(unittest.TestCase):
    def test_config_roundtrip_and_corrupt(self):
        p = os.path.join(tempfile.mkdtemp(), "c.json")
        c = Config(p)
        c["game_path"] = r"C:\Games\NFSMW\speed.exe"
        c["mods"].append({"id": "x1", "name": "a.tpf"})
        c.save()
        c2 = Config(p)
        self.assertEqual(c2["game_path"], r"C:\Games\NFSMW\speed.exe")
        self.assertEqual(c2.find_mod("x1")["name"], "a.tpf")
        open(p, "w").write("{not json")
        c3 = Config(p)
        self.assertEqual(c3["mods"], [])
        self.assertTrue(os.path.exists(p + ".rusak"))

    def test_classify(self):
        self.assertEqual(classify(5, 3221225477, 25)["verdict"], "crash")
        self.assertEqual(classify(5, 0, 25)["verdict"], "quick")
        self.assertEqual(classify(300, 0, 25)["verdict"], "ok")

    def test_pe_machine_and_preflight(self):
        d = tempfile.mkdtemp()
        exe = os.path.join(d, "speed.exe")
        hdr = bytearray(64)
        hdr[:2] = b"MZ"
        struct.pack_into("<I", hdr, 0x3C, 64)
        open(exe, "wb").write(bytes(hdr) + b"PE\0\0" + struct.pack("<H", 0x14C) + b"\0" * 100)
        self.assertEqual(gamecheck.pe_machine(exe), 0x14C)
        items = gamecheck.preflight(exe, {"available": True, "verified": True})
        by = {i["id"]: i for i in items}
        self.assertEqual(by["game"]["level"], "ok")
        self.assertIn("admin", by)
        bad = gamecheck.preflight(os.path.join(d, "shortcut.lnk"), {"available": True, "verified": True})
        self.assertEqual({i["id"]: i for i in bad}["game"]["level"], "fail")
        noeng = gamecheck.preflight(exe, {"available": False, "detail": "hilang"})
        self.assertEqual({i["id"]: i for i in noeng}["engine"]["level"], "fail")
        open(os.path.join(d, "dinput8.dll"), "wb").write(b"x")
        warn = gamecheck.preflight(exe, {"available": True, "verified": True})
        self.assertTrue(any(i["id"].startswith("wrapper:") and i["level"] == "warn" for i in warn))


if __name__ == "__main__":
    unittest.main()
