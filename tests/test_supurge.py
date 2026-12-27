"""Sahte bir kullanıcı klasöründe çalışır; gerçek dosyalara dokunmaz."""
import os
import shutil
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

BASE = Path(os.path.realpath(tempfile.mkdtemp(prefix="supurge-test-")))
HOME, WIN = BASE / "home", BASE / "Windows"
LOCAL, DISK2 = HOME / "AppData/Local", BASE / "disk2"
for p in (LOCAL, HOME / ".local/share", DISK2, WIN):
    p.mkdir(parents=True)
for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
    os.environ.pop(k, None)
os.environ.update(HOME=str(HOME), USERPROFILE=str(HOME), LOCALAPPDATA=str(LOCAL),
                  APPDATA=str(HOME / "AppData/Roaming"), WINDIR=str(WIN),
                  PROGRAMDATA=str(BASE / "ProgramData"), PUBLIC=str(BASE / "Public"),
                  XDG_DATA_HOME=str(HOME / ".local/share"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core  # noqa: E402

BLOB = os.urandom(2 << 20)
REAL_CHECK = core.check_target


def tearDownModule():
    shutil.rmtree(BASE, ignore_errors=True)


def write(path, data=b"x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.utime(path, (1e9, 1e9))
    return path


class Junk(unittest.TestCase):
    def test_clean(self):
        old = write(LOCAL / "Temp/a/b/old.tmp", b"x" * 1000)
        cache = write(LOCAL / "Google/Chrome/User Data/Default/Cache/f", b"y" * 5000)
        cookies = write(LOCAL / "Google/Chrome/User Data/Default/Cookies")
        precious = write(HOME / "precious.txt")
        core.make_junction(str(LOCAL / "Temp/link"), str(HOME))
        ctx = core.Ctx()
        by = {c.key: c for c in core.scan_junk(ctx)}
        self.assertEqual(by["temp"].count, 0, "yeni oluşan geçici dosya atlanmalı")
        later = time.time() + 2 * 86400
        with mock.patch.object(core.time, "time", lambda: later):
            cats = [c for c in core.categories() if c.key in ("temp", "chrome")]
            core.scan_junk(ctx, cats)
        self.assertEqual([c.count for c in cats], [1, 1])
        self.assertEqual(core.clean_junk(ctx, cats)["removed"], 2)
        self.assertFalse(old.exists() or cache.exists())
        self.assertTrue(cookies.exists() and precious.exists() and (LOCAL / "Temp").is_dir())


class Duplicates(unittest.TestCase):
    def test_never_removes_last_copy(self):
        root = BASE / "dup"
        for n in ("a.bin", "b.bin", "s/c.bin", ".vscode/d.bin", "node_modules/e.bin"):
            write(root / n, BLOB)
        write(root / "diff.bin", BLOB[:-1] + bytes([BLOB[-1] ^ 1]))
        os.link(root / "a.bin", root / "hard.bin")
        ctx = core.Ctx()
        groups = core.scan_duplicates(ctx, root)
        self.assertEqual(len(groups), 1)
        paths = {f[0] for f in groups[0]["files"]}
        self.assertEqual(len(paths), 3)
        self.assertEqual(core.trash_duplicates(ctx, groups, paths)["ok"], [])
        keep = groups[0]["files"][0][0]
        os.utime(keep)  # kalacak kopya değişti: silme reddedilmeli
        self.assertEqual(core.trash_duplicates(ctx, groups, paths - {keep})["ok"], [])
        groups = core.scan_duplicates(ctx, root)
        keep = groups[0]["files"][0][0]
        core.com_init()
        res = core.trash_duplicates(ctx, groups, paths - {keep})
        self.assertEqual((len(res["ok"]), res["failed"]), (2, []))
        self.assertTrue(os.path.exists(keep))


class Moving(unittest.TestCase):
    def setUp(self):
        self.src = HOME / f"Klasör {uuid.uuid4().hex[:6]}"
        write(self.src / "alt/1.bin", BLOB)
        write(self.src / "2.txt", b"hi")
        (self.src / "boş").mkdir()
        self.dst = DISK2 / self.src.name
        p = mock.patch.object(core, "check_target", lambda *a: None)
        p.start()
        self.addCleanup(p.stop)

    def intact(self):
        self.assertFalse(core.is_junction(self.src))
        self.assertEqual((self.src / "alt/1.bin").read_bytes(), BLOB)
        self.assertFalse(self.dst.exists())
        self.assertFalse(Path(str(self.src) + ".supurge-yedek").exists())

    def test_roundtrip(self):
        res = core.relocate(core.Ctx(), str(self.src), str(DISK2))
        self.assertIsNone(res["leftover"])
        self.assertTrue(core.is_junction(self.src))
        self.assertEqual((self.src / "2.txt").read_bytes(), b"hi")
        self.assertTrue((self.dst / "boş").is_dir())
        item = next(h for h in core.load_history() if h["src"] == str(self.src))
        core.undo_relocate(core.Ctx(), item)
        self.intact()

    def test_cancel(self):
        ctx = core.Ctx()

        def progress(text, pct=-1, force=False):
            if pct > 0:
                raise core.Cancelled
        ctx.progress = progress
        with self.assertRaises(core.Cancelled):
            core.relocate(ctx, str(self.src), str(DISK2))
        self.intact()

    def test_link_failure_rolls_back(self):
        with mock.patch.object(core, "make_junction", side_effect=OSError("x")):
            with self.assertRaises(core.UserError):
                core.relocate(core.Ctx(), str(self.src), str(DISK2))
        self.intact()

    @unittest.skipUnless(core.IS_WIN, "Windows")
    def test_same_drive_refused(self):
        with self.assertRaises(core.UserError):
            REAL_CHECK(str(self.src), str(DISK2))

    @unittest.skipUnless(core.IS_WIN, "Windows")
    def test_open_file_changes_nothing(self):
        with open(self.src / "2.txt", "rb"):
            with self.assertRaises(core.UserError):
                core.relocate(core.Ctx(), str(self.src), str(DISK2))
        self.intact()

    def test_protected(self):
        WIN.mkdir(exist_ok=True)
        for p in (HOME, HOME / "AppData", LOCAL, BASE, WIN):
            with self.assertRaises(core.UserError):
                core.check_relocatable(str(p))

    def test_move_does_not_overwrite(self):
        there = write(DISK2 / "m.bin", b"existing")
        src = write(HOME / "m.bin", BLOB)
        core.move_files(core.Ctx(), [str(src)], str(DISK2))
        self.assertEqual(there.read_bytes(), b"existing")
        self.assertEqual((DISK2 / "m (2).bin").read_bytes(), BLOB)
        self.assertFalse(src.exists())


class Helpers(unittest.TestCase):
    def test_split_command(self):
        for cmd, want in ((r"C:\Program Files\A b\u.exe /S", (r"C:\Program Files\A b\u.exe", "/S")),
                          (r'"C:\A b\u.exe" /x "q"', (r"C:\A b\u.exe", '/x "q"')),
                          ("MsiExec.exe /I{AB}", ("MsiExec.exe", "/I{AB}"))):
            self.assertEqual(core.split_command(cmd), want)

    def test_owned(self):
        self.assertTrue(core.owned_by_program(r"C:\Users\a\.vscode\extensions\x\y.exe"))
        self.assertFalse(core.owned_by_program(r"C:\Users\a\Videos\film.mkv"))


    def test_log_hides_user_name(self):
        for p in (r"C:\Users\Ali Veli\x.txt", "C:/Users/Ali Veli/x.txt", r"C:\\Users\\Ali Veli\\x"):
            self.assertNotIn("Ali", core.redact(f"hata: '{p}'"))
        core.setup_log()
        try:
            raise OSError(5, "izin yok", str(HOME / "gizli.txt"))
        except OSError:
            core.log.exception("deneme")
        out = core.log_tail()
        self.assertIn("izin yok", out)
        self.assertNotIn(str(HOME), out)
        for h in list(core.log.handlers):  # Windows açık dosyayı sildirmez
            h.close()
            core.log.removeHandler(h)

    def test_essential(self):
        for n in ("Microsoft Visual C++ 2015-2022 Redistributable (x64) - 14.40.33810",
                  "Microsoft Visual C++ 2022 X64 Minimum Runtime - 14.40",
                  "Microsoft Windows Desktop Runtime - 8.0.8 (x64)", "Microsoft Edge",
                  "Microsoft Edge WebView2 Runtime", "NVIDIA Grafik Sürücüsü 560.94",
                  "NVIDIA Graphics Driver 560.94", "Realtek High Definition Audio Driver",
                  "Intel(R) Management Engine Components"):
            self.assertTrue(core.is_essential(n), n)
        for n in ("OrcaSlicer", "Docker Desktop", "SOLIDWORKS 2024", "Driver Booster 11",
                  "Microsoft Visual Studio Code", "Tailscale", "Mozilla Firefox", "Python 3.12.4"):
            self.assertFalse(core.is_essential(n), n)


@unittest.skipUnless(core.IS_WIN, "Windows")
class Windows(unittest.TestCase):
    def test_broken_shortcut(self):
        from PySide6.QtCore import QFile
        core.com_init()
        good, bad = write(HOME / "good.exe"), write(HOME / "bad.exe")
        (HOME / "Desktop").mkdir(exist_ok=True)
        for t in (good, bad):
            self.assertTrue(QFile.link(str(t), str(HOME / "Desktop" / (t.stem + ".lnk"))))
        bad.unlink()
        self.assertEqual([os.path.basename(p) for p, _ in core.scan_shortcuts(core.Ctx())],
                         ["bad.lnk"])

    def test_lists(self):
        self.assertTrue(core.installed_apps())
        core.recycle_info()

    @unittest.skipUnless(os.environ.get("CI"), "kayıt defterine yazar")
    def test_startup_toggle(self):
        import winreg
        name = "SupurgeTest"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, core.RUN) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, "x.exe")

        def item():
            return next(i for i in core.startup_items() if i["name"] == name)
        self.assertTrue(item()["enabled"])
        core.set_startup(item(), False)
        self.assertFalse(item()["enabled"])
        core.set_startup(item(), True)
        self.assertTrue(item()["enabled"])


class Interface(unittest.TestCase):
    def test_scan_and_pages(self):
        import main
        from PySide6.QtTest import QTest
        write(HOME / "Belgeler/z.bin", BLOB)
        write(HOME / "Belgeler/z kopya.bin", BLOB)
        app = main.make_app()
        w = main.Main()
        w.show()
        w.pages[0].scan()
        end = time.time() + 60
        while w.job and time.time() < end:
            QTest.qWait(30)
        self.assertTrue(w.scanned)
        dup = w.pages[3]
        dup.pick_copies(True)
        self.assertTrue(dup.sel)
        dup.kind.setCurrentText("Video")
        self.assertFalse(dup.sel, "gizlenen dosya seçili kalmamalı")
        for i in range(len(w.pages)):
            w.go(i)
            app.processEvents()
        w.close()


if __name__ == "__main__":
    unittest.main()
