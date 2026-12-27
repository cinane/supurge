"""Süpürge - tarama, temizleme ve taşıma motoru (arayüzden bağımsız)."""
from __future__ import annotations

import ctypes
import glob
import hashlib
import json
import logging
import logging.handlers
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

VERSION = "1.0.0"
IS_WIN = sys.platform == "win32"
if IS_WIN:
    import winreg

ATTR_REPARSE = 0x400
# OFFLINE | RECALL_ON_OPEN | RECALL_ON_DATA_ACCESS: yalnızca bulutta duran dosyalar.
# Bunları okumak dosyayı indirir, o yüzden hiç dokunulmaz.
ATTR_CLOUD = 0x1000 | 0x40000 | 0x400000
LINK_TAGS = {0xA0000003, 0xA000000C}  # junction, symlink

SYSTEM_DIRS = {"windows", "program files", "program files (x86)", "programdata",
               "$recycle.bin", "system volume information", "recovery", "windows.old",
               "$windows.~bt", "$windows.~ws", "appdata"}
SYSTEM_FILES = {"pagefile.sys", "hiberfil.sys", "swapfile.sys"}
# İçinde kopya dosya bulunması normal olan yazılım klasörleri
DEV_DIRS = {".git", "node_modules", "venv", ".venv", "env", "site-packages", "__pycache__"}


log = logging.getLogger("supurge")


class Cancelled(Exception):
    pass


class UserError(Exception):
    """Kullanıcıya olduğu gibi gösterilecek hata."""


class Ctx:
    """İş parçacığından arayüze ilerleme bildirir, iptali kontrol eder."""

    def __init__(self, on_progress=None):
        self.on_progress = on_progress
        self.cancelled = False
        self._last = 0.0

    def check(self):
        if self.cancelled:
            raise Cancelled()

    def progress(self, text, pct=-1, force=False):
        self.check()
        now = time.monotonic()
        if self.on_progress and (force or now - self._last > 0.08):
            self._last = now
            self.on_progress(text, pct)


def fmt_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.2f} {unit}".replace(".", ",")
        n /= 1024
    return f"{n:.2f} TB".replace(".", ",")


def env_path(name: str, default: str) -> Path:
    return Path(os.environ.get(name) or default)


HOME = Path.home()
LOCAL = env_path("LOCALAPPDATA", str(HOME / "AppData/Local"))
WINDIR = env_path("WINDIR", r"C:\Windows")
PROGDATA = env_path("PROGRAMDATA", r"C:\ProgramData")
DATA_DIR = LOCAL / "Supurge"
SYS_DRIVE = os.environ.get("SystemDrive", "C:") + "\\" if IS_WIN else "/"


def redact(text: str) -> str:
    """Kullanıcı adını gizler: günlük herkese açık bir hata bildirimine eklenebilir."""
    home = str(HOME)
    for h in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
        text = re.sub(re.escape(h), "~", text, flags=re.I)
    return re.sub(r"(?i)([\\/]+users[\\/]+)(?!public\b)[^\\/\r\n\"']+", r"\1<kullanıcı>", text)


class _RedactingFormatter(logging.Formatter):
    def format(self, record):
        return redact(super().format(record))


def log_path() -> Path:
    return DATA_DIR / "supurge.log"


def setup_log():
    """Yalnızca bu bilgisayarda durur; en çok 2 x 300 KB."""
    if log.handlers:
        return
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(log_path(), maxBytes=300_000, backupCount=1,
                                                 encoding="utf-8")
    except OSError:
        return
    h.setFormatter(_RedactingFormatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)
    log.propagate = False
    log.info("Süpürge %s, %s, Python %s, yönetici: %s", VERSION, platform.platform(),
             platform.python_version(), is_admin())


def log_tail(limit=6000) -> str:
    try:
        return redact(log_path().read_text("utf-8", "replace"))[-limit:]
    except OSError:
        return ""


def is_admin() -> bool:
    if not IS_WIN:
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except OSError:
        return False


def norm(p) -> str:
    return os.path.normcase(os.path.abspath(str(p)))


def is_inside(child, parent) -> bool:
    """child, parent'ın kendisi ya da altında mı?"""
    c, p = norm(child), norm(parent)
    return c == p or c.startswith(p.rstrip(os.sep) + os.sep)


def is_link(st) -> bool:
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) in LINK_TAGS


def attrs(st) -> int:
    return getattr(st, "st_file_attributes", 0)


def walk_files(root, ctx: Ctx, skip_dirs=frozenset(), label="Taranıyor", skip_dotted=False):
    """(yol, stat) üretir. Bağlantıların (symlink/junction) içine girmez."""
    stack = [str(root)]
    while stack:
        folder = stack.pop()
        ctx.progress(f"{label}: {folder}")
        try:
            with os.scandir(folder) as it:
                entries = list(it)
        except OSError:
            continue
        for e in entries:
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if is_link(st):
                continue
            if stat.S_ISDIR(st.st_mode):
                if e.name.lower() not in skip_dirs and not (skip_dotted and e.name[0] == "."):
                    stack.append(e.path)
            elif stat.S_ISREG(st.st_mode):
                yield e.path, st


# ---------------------------------------------------------------- C sürücüsü

@dataclass
class Category:
    key: str
    title: str
    desc: str
    patterns: list            # klasör ya da dosya glob kalıpları
    default: bool = True
    min_age_h: float = 0      # bu süreden yeni dosyalara dokunma
    admin: bool = False
    icon: str = "folder"
    files: list = field(default_factory=list)   # (yol, boyut)
    size: int = 0
    count: int = 0


def _chromium(base) -> list[str]:
    return [str(base / prof / c) for prof in ("Default", "Profile *")
            for c in ("Cache", "Code Cache", "GPUCache")]


def categories() -> list[Category]:
    """default=True: silinmesi günlük kullanımı etkilemez. False: kullanıcı karar verir."""
    roam = env_path("APPDATA", str(HOME / "AppData/Roaming"))
    keeps = "Şifre, çerez ve geçmişe dokunmaz"
    return [
        Category("temp", "Geçici dosyalar", "Programların bıraktıkları (son 24 saat hariç)",
                 [str(LOCAL / "Temp")], min_age_h=24, icon="clock"),
        Category("wintemp", "Windows geçici dosyaları", "Windows\\Temp (son 24 saat hariç)",
                 [str(WINDIR / "Temp")], min_age_h=24, admin=True, icon="clock"),
        Category("chrome", "Chrome önbelleği", keeps,
                 _chromium(LOCAL / "Google/Chrome/User Data"), icon="globe"),
        Category("edge", "Edge önbelleği", keeps,
                 _chromium(LOCAL / "Microsoft/Edge/User Data"), icon="globe"),
        Category("browser", "Diğer tarayıcılar", "Firefox, Opera, Brave, Yandex. " + keeps,
                 _chromium(LOCAL / "BraveSoftware/Brave-Browser/User Data")
                 + _chromium(LOCAL / "Yandex/YandexBrowser/User Data")
                 + [str(LOCAL / "Mozilla/Firefox/Profiles/*/cache2"),
                    str(LOCAL / "Opera Software/Opera Stable/Cache"),
                    str(LOCAL / "Opera Software/Opera Stable/*/Cache")], icon="globe"),
        # Yalnızca IE alt klasörü: Content.Outlook içinde açık e-posta ekleri durabilir.
        Category("inet", "Eski internet önbelleği", "Internet Explorer bileşeninin dosyaları",
                 [str(LOCAL / "Microsoft/Windows/INetCache/IE")], min_age_h=24, icon="globe"),
        Category("apps", "Uygulama önbellekleri", "Discord, Slack, Teams, VS Code",
                 [str(roam / a / c) for a in ("discord", "Slack", "Microsoft/Teams", "Code")
                  for c in ("Cache", "Code Cache", "GPUCache")], icon="layers"),
        Category("thumbs", "Küçük resim önbelleği", "Windows yeniden oluşturur",
                 [str(LOCAL / "Microsoft/Windows/Explorer/thumbcache_*.db")], icon="image"),
        Category("crash", "Hata raporları", "Çökme dökümleri ve rapor kayıtları",
                 [str(LOCAL / "CrashDumps"), str(LOCAL / "Microsoft/Windows/WER"),
                  str(PROGDATA / "Microsoft/Windows/WER/ReportArchive"),
                  str(PROGDATA / "Microsoft/Windows/WER/ReportQueue"),
                  str(WINDIR / "Minidump"), str(WINDIR / "MEMORY.DMP")], icon="alert"),
        Category("logs", "Windows günlükleri", "Eski güncelleme ve bakım kayıtları",
                 [str(WINDIR / "Logs/CBS"), str(WINDIR / "Logs/DISM")],
                 min_age_h=24, admin=True, icon="file"),
        Category("shader", "Ekran kartı önbelleği", "Oyunlar ilk açılışta yeniden oluşturur",
                 [str(LOCAL / "D3DSCache"), str(LOCAL / "NVIDIA/DXCache"),
                  str(LOCAL / "NVIDIA/GLCache"), str(LOCAL / "AMD/DxCache")], icon="layers"),
        Category("recycle", "Geri Dönüşüm Kutusu", "Tüm sürücülerdeki kutu kalıcı boşaltılır",
                 [], default=False, icon="trash"),
        Category("winupdate", "Windows Update indirmeleri",
                 "Güncelleme sürüyorsa seçmeyin; gerekirse yeniden iner",
                 [str(WINDIR / "SoftwareDistribution/Download")],
                 default=False, admin=True, icon="down"),
        Category("driver", "Sürücü kurulum artıkları",
                 "C:\\NVIDIA, C:\\AMD: açılmış kurulum paketleri, sürücünün kendisi değil",
                 [SYS_DRIVE + "NVIDIA/DisplayDriver", SYS_DRIVE + "AMD/*Driver*"],
                 default=False, icon="tools"),
        Category("dev", "Geliştirici önbellekleri", "pip, npm, uv; sonraki kurulumlar yeniden indirir",
                 [str(LOCAL / "pip/cache"), str(LOCAL / "npm-cache"), str(LOCAL / "uv/cache")],
                 default=False, icon="code"),
    ]


class _RBInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("size", ctypes.c_int64),
                ("items", ctypes.c_int64)]


def recycle_info() -> tuple[int, int]:
    if not IS_WIN:
        return 0, 0
    info = _RBInfo(cbSize=ctypes.sizeof(_RBInfo))
    if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) != 0:
        return 0, 0
    return info.size, info.items


def scan_junk(ctx: Ctx, cats=None) -> list[Category]:
    own_tmp = getattr(sys, "_MEIPASS", None)  # exe olarak çalışırken kendi dosyaları
    cats = cats if cats is not None else categories()
    now = time.time()
    for cat in cats:
        cat.files, cat.size, cat.count = [], 0, 0
        ctx.progress(f"Taranıyor: {cat.title}", force=True)
        if cat.key == "recycle":
            cat.size, cat.count = recycle_info()
            continue
        for pattern in cat.patterns:
            for hit in glob.glob(pattern):
                try:
                    st = os.lstat(hit)
                except OSError:
                    continue
                if is_link(st):
                    continue
                items = (walk_files(hit, ctx, label=cat.title)
                         if stat.S_ISDIR(st.st_mode) else [(hit, st)])
                for path, s in items:
                    # st_ctime Windows'ta oluşturulma zamanıdır: kurulum paketleri
                    # eski tarihli dosya çıkarabildiği için ikisine de bakılır.
                    if cat.min_age_h and now - max(s.st_mtime, s.st_ctime) < cat.min_age_h * 3600:
                        continue
                    if own_tmp and is_inside(path, own_tmp):
                        continue
                    cat.files.append((path, s.st_size))
                    cat.size += s.st_size
        cat.count = len(cat.files)
    return cats


def _force_unlink(path):
    try:
        os.unlink(path)
    except PermissionError:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        os.unlink(path)


def clean_junk(ctx: Ctx, cats: list[Category]) -> dict:
    freed = removed = skipped = 0
    total = sum(len(c.files) for c in cats) or 1
    done, why = 0, Counter()
    try:
        for cat in cats:
            if cat.key == "recycle":
                if IS_WIN and cat.count:
                    # onay sorma | ilerleme gösterme | ses çalma
                    if ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7) == 0:
                        freed += cat.size
                        removed += cat.count
                    else:
                        skipped += cat.count
                continue
            parents = set()
            for path, size in cat.files:
                done += 1
                ctx.progress(f"Temizleniyor: {path}", done * 100 // total)
                try:
                    _force_unlink(path)
                    freed += size
                    removed += 1
                    parents.add(os.path.dirname(path))
                except FileNotFoundError:
                    pass
                except OSError as e:
                    skipped += 1  # kullanımda ya da yetki yok
                    why[(cat.key, getattr(e, "winerror", None) or e.errno)] += 1
            _prune_empty(parents, cat)
    except Cancelled:
        pass  # silinenler silindi; o ana kadarki sonucu bildir
    if why:
        log.info("Atlananlar (kategori, hata kodu): %s", dict(why))
    return {"freed": freed, "removed": removed, "skipped": skipped}


def _prune_empty(parents, cat):
    """Boşalan alt klasörleri kaldırır; kategorinin kök klasörü kalır."""
    roots = {norm(h) for p in cat.patterns for h in glob.glob(p)}
    for folder in sorted(parents, key=len, reverse=True):
        while norm(folder) not in roots and any(is_inside(folder, r) for r in roots):
            try:
                os.rmdir(folder)
            except OSError:
                break
            folder = os.path.dirname(folder)


# ------------------------------------------------------- büyük / kopya dosyalar

FILE_TYPES = {
    "Video": "mp4 mkv avi mov wmv webm m4v ts",
    "Görüntü": "jpg jpeg png gif bmp webp heic tif tiff psd raw cr2 nef svg",
    "Ses": "mp3 flac wav m4a aac ogg wma",
    "Belge": "pdf doc docx xls xlsx ppt pptx txt csv epub",
    "Arşiv": "zip rar 7z tar gz xz bz2",
    "Kurulum ve disk imajı": "exe msi iso img vhd vhdx vmdk vdi apk",
    "3B model": "stl 3mf step stp obj gcode f3d blend scad",
}
_EXT = {e: t for t, es in FILE_TYPES.items() for e in es.split()}


def file_type(path) -> str:
    return _EXT.get(os.path.splitext(path)[1][1:].lower(), "Diğer")


def owned_by_program(path) -> bool:
    """Bir programın parçası gibi duran dosya: tek başına taşınırsa program bozulabilir."""
    parts = [p.lower() for p in re.split(r"[\\/]+", str(path))[:-1]]
    return any((p.startswith(".") and len(p) > 1) or p in SYSTEM_DIRS or p in DEV_DIRS
               or p == "steamapps" for p in parts)


def short_path(path) -> str:
    """Kullanıcı klasörünü ~ ile kısaltır; sürüm numaralı klasör adları görünür kalır."""
    p, home = str(path), str(HOME)
    return "~" + p[len(home):] if is_inside(p, home) else p


def scan_large(ctx: Ctx, root=None, min_mb=100) -> list[tuple]:
    limit = min_mb * 1024 * 1024
    out = []
    for path, st in walk_files(root or HOME, ctx, SYSTEM_DIRS, "Büyük dosyalar"):
        if (st.st_size >= limit and not attrs(st) & ATTR_CLOUD
                and os.path.basename(path).lower() not in SYSTEM_FILES):
            out.append((path, st.st_size, st.st_mtime))
    return sorted(out, key=lambda x: -x[1])


def _hash(path, ctx: Ctx, limit=None, label="", pct=-1) -> bytes:
    h = hashlib.blake2b(digest_size=20)
    left = limit
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1 << 20 if left is None else min(left, 1 << 20))
            if not chunk:
                break
            h.update(chunk)
            if left is not None:
                left -= len(chunk)
                if left <= 0:
                    break
            ctx.progress(label, pct)
    return h.digest()


def scan_duplicates(ctx: Ctx, root=None, min_kb=1024) -> list[dict]:
    """Aynı boyut -> aynı ilk 64 KB -> aynı tam içerik özeti."""
    by_size: dict[int, list] = {}
    for path, st in walk_files(root or HOME, ctx, SYSTEM_DIRS | DEV_DIRS, "Kopya dosyalar",
                               skip_dotted=True):
        if st.st_size >= min_kb * 1024 and not attrs(st) & ATTR_CLOUD:
            by_size.setdefault(st.st_size, []).append(path)
    groups = []
    cand = [(s, p) for s, p in by_size.items() if len(p) > 1]
    for i, (size, paths) in enumerate(cand):
        pct = i * 100 // len(cand)
        inodes, unique = set(), []
        for p in paths:
            try:
                st = os.stat(p)
            except OSError:
                continue
            key = (st.st_dev, st.st_ino)
            if key in inodes:
                continue  # sabit bağlantı: ayrı yer kaplamıyor
            inodes.add(key)
            unique.append((p, st.st_mtime_ns))
        buckets = [unique]
        for limit in (65536, None):
            nxt = []
            for bucket in buckets:
                by_hash: dict[bytes, list] = {}
                for p, m in bucket:
                    try:
                        d = _hash(p, ctx, limit, f"Karşılaştırılıyor: {p}", pct)
                    except OSError:
                        continue
                    by_hash.setdefault(d, []).append((p, m))
                nxt += [b for b in by_hash.values() if len(b) > 1]
            buckets = nxt
        groups += [{"size": size, "files": sorted(b, key=lambda x: x[1])} for b in buckets]
    return sorted(groups, key=lambda g: -g["size"] * (len(g["files"]) - 1))


def dup_waste(groups) -> int:
    return sum(g["size"] * (len(g["files"]) - 1) for g in groups)


def trash_files(ctx: Ctx, paths: list[str]) -> dict:
    """Geri Dönüşüm Kutusu'na gönderir. Kutuya sığmayan dosyayı silmez."""
    from PySide6.QtCore import QFile
    ok, failed = [], []
    for i, p in enumerate(paths):
        try:
            ctx.progress(f"Geri Dönüşüm Kutusu'na taşınıyor: {p}", i * 100 // len(paths))
        except Cancelled:
            break
        res = QFile.moveToTrash(p)
        good = res[0] if isinstance(res, tuple) else res
        (ok if good and not os.path.lexists(p) else failed).append(p)
    return {"ok": ok, "failed": failed}


def trash_duplicates(ctx: Ctx, groups: list[dict], selected: set[str]) -> dict:
    """Her grupta en az bir değişmemiş kopyanın kaldığını silmeden önce doğrular."""
    todo, failed = [], []
    for g in groups:
        chosen = [f for f in g["files"] if f[0] in selected]
        if not chosen:
            continue
        def intact(item):
            try:
                st = os.stat(item[0])
            except OSError:
                return False
            return st.st_size == g["size"] and st.st_mtime_ns == item[1]
        keepers = [f for f in g["files"] if f[0] not in selected and intact(f)]
        if not keepers:
            failed += [f[0] for f in chosen]
            continue
        for f in chosen:
            (todo if intact(f) else failed).append(f[0])
    res = trash_files(ctx, todo) if todo else {"ok": [], "failed": []}
    res["failed"] += failed
    return res


# ------------------------------------------------------------------- taşıma

def _copy(src, dst, ctx: Ctx, state: dict):
    with open(src, "rb") as a, open(dst, "xb") as b:
        while chunk := a.read(4 << 20):
            b.write(chunk)
            state["done"] += len(chunk)
            ctx.progress(f"Kopyalanıyor: {src}", state["done"] * 100 // max(state["total"], 1))
    shutil.copystat(src, dst)


def unique_path(folder, name) -> str:
    base, ext = os.path.splitext(name)
    cand, i = os.path.join(folder, name), 2
    while os.path.lexists(cand):
        cand = os.path.join(folder, f"{base} ({i}){ext}")
        i += 1
    return cand


def _need_space(folder, size):
    free = shutil.disk_usage(folder).free
    if free < size + (200 << 20):
        raise UserError(f"Hedefte yeterli yer yok: {fmt_size(size)} gerekli, {fmt_size(free)} boş.")


def move_files(ctx: Ctx, paths: list[str], target: str) -> dict:
    sizes = {p: os.path.getsize(p) for p in paths if os.path.isfile(p)}
    _need_space(target, sum(sizes.values()))
    state = {"done": 0, "total": sum(sizes.values())}
    ok, failed = [], [p for p in paths if p not in sizes]
    for p in sizes:
        dst = unique_path(target, os.path.basename(p))
        part = dst + ".supurge-part"
        try:
            before = os.stat(p)
            _copy(p, part, ctx, state)
            after = os.stat(p)
            if (os.path.getsize(part) != after.st_size
                    or before.st_mtime_ns != after.st_mtime_ns):
                raise OSError("dosya kopyalanırken değişti")
            os.rename(part, dst)
            try:
                _force_unlink(p)
            except OSError:
                os.unlink(dst)  # asıl dosya kullanımda: iki kopya bırakma
                raise
            ok.append((p, dst))
        except Cancelled:
            _quiet_unlink(part)
            break
        except OSError as e:
            log.warning("Taşınamadı: %s", e)
            _quiet_unlink(part)
            failed.append(p)
    return {"ok": ok, "failed": failed}


def _quiet_unlink(p):
    try:
        os.unlink(p)
    except OSError:
        pass


def is_junction(p) -> bool:
    try:
        return is_link(os.lstat(p))
    except OSError:
        return False


def make_junction(link: str, target: str):
    if IS_WIN:
        import _winapi
        _winapi.CreateJunction(target, link)
    else:
        os.symlink(target, link)


def remove_junction(link: str):
    if not is_junction(link):
        raise UserError("Bu konumda artık bir bağlantı yok; işlem yapılmadı.")
    os.rmdir(link) if IS_WIN else os.unlink(link)


def check_relocatable(src: str):
    if not os.path.isdir(src):
        raise UserError("Klasör bulunamadı.")
    if is_junction(src):
        raise UserError("Bu klasör zaten başka bir yere yönlendirilmiş.")
    system = [WINDIR, PROGDATA, HOME / "AppData"]
    system += [Path(os.environ[v]) for v in ("ProgramFiles", "ProgramFiles(x86)") if v in os.environ]
    app = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
    for s in system:
        if is_inside(src, s) or is_inside(s, src):
            raise UserError("Sistem ve program klasörleri taşınamaz; Windows bozulabilir.")
    if is_inside(HOME, src):
        raise UserError("Kullanıcı klasörünün tamamı taşınamaz. İçinden bir klasör seçin.")
    if is_inside(app, src):
        raise UserError("Süpürge bu klasörün içinden çalışıyor, taşınamaz.")
    for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        od = os.environ.get(v)
        if od and (is_inside(src, od) or is_inside(od, src)):
            raise UserError("OneDrive klasörleri taşınamaz; eşitleme bozulur.")


def _snapshot(root, ctx: Ctx):
    """Okunamayan tek bir öğe bile varsa hata verir: eksik kopya kabul edilmez."""
    files, dirs, stack = {}, [], [str(root)]
    while stack:
        folder = stack.pop()
        ctx.progress(f"İnceleniyor: {folder}")
        with os.scandir(folder) as it:
            for e in it:
                st = os.lstat(e.path)
                rel = os.path.relpath(e.path, root)
                if is_link(st):
                    raise UserError(f"Klasörün içinde bağlantı var, taşınmadı:\n{e.path}")
                if attrs(st) & ATTR_CLOUD:
                    raise UserError(f"Yalnızca bulutta duran dosya var, taşınmadı:\n{e.path}")
                if stat.S_ISDIR(st.st_mode):
                    dirs.append(rel)
                    stack.append(e.path)
                else:
                    files[rel] = (st.st_size, st.st_mtime_ns)
    return files, dirs


def _copy_tree(src, dst, ctx: Ctx):
    files, dirs = _snapshot(src, ctx)
    total = sum(s for s, _ in files.values())
    _need_space(os.path.dirname(dst), total)
    os.mkdir(dst)
    try:
        for d in sorted(dirs, key=len):
            os.makedirs(os.path.join(dst, d), exist_ok=True)
        state = {"done": 0, "total": total}
        for rel in files:
            _copy(os.path.join(src, rel), os.path.join(dst, rel), ctx, state)
        copied, _ = _snapshot(dst, ctx)
        if {k: v[0] for k, v in copied.items()} != {k: v[0] for k, v in files.items()}:
            raise UserError("Kopya doğrulanamadı; asıl klasöre dokunulmadı.")
    except BaseException:
        _rmtree(dst)
        raise
    return files, total


def _rmtree(path) -> bool:
    def retry(fn, p, _):
        try:
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            fn(p)
        except OSError:
            pass
    shutil.rmtree(path, onerror=retry)
    return not os.path.lexists(path)


BUSY = ("Klasör şu an kullanımda. İçindeki dosyaları ve klasörü açık tutan "
        "programları kapatıp yeniden deneyin. Hiçbir şey değişmedi.")


def check_target(src: str, target_parent: str):
    if IS_WIN:
        root = os.path.splitdrive(os.path.abspath(target_parent))[0] + "\\"
        if norm(root) == norm(os.path.splitdrive(src)[0] + "\\"):
            raise UserError("Hedef başka bir sürücüde olmalı; aynı sürücüde yer açılmaz.")
        if ctypes.windll.kernel32.GetDriveTypeW(root) != 3:
            raise UserError("Hedef sabit bir disk olmalı. USB ya da ağ sürücüsü çıkarsa "
                            "klasöre erişemezsiniz.")


def relocate(ctx: Ctx, src: str, target_parent: str) -> dict:
    """Kopyala -> doğrula -> eskiyi yeniden adlandır -> junction -> eskiyi sil."""
    src = os.path.abspath(src)
    check_relocatable(src)
    if is_inside(target_parent, src):
        raise UserError("Hedef, taşınacak klasörün içinde olamaz.")
    check_target(src, target_parent)
    dst = os.path.join(target_parent, os.path.basename(src))
    if os.path.lexists(dst):
        raise UserError(f"Hedefte aynı adda bir klasör var:\n{dst}")
    files, total = _copy_tree(src, dst, ctx)
    backup = src + ".supurge-yedek"
    try:
        if os.path.lexists(backup):
            raise UserError(f"Önceki işlemden kalan klasör var:\n{backup}")
        os.rename(src, backup)
    except OSError:
        _rmtree(dst)
        raise UserError(BUSY)
    except UserError:
        _rmtree(dst)
        raise
    try:
        if _snapshot(backup, Ctx())[0] != files:
            raise UserError("Klasör kopyalanırken değişti; taşıma geri alındı.")
        make_junction(src, dst)
    except BaseException as e:
        if is_junction(src):
            remove_junction(src)
        os.rename(backup, src)
        _rmtree(dst)
        if isinstance(e, OSError):
            raise UserError(f"Bağlantı oluşturulamadı; taşıma geri alındı.\n{e}")
        raise
    hist = load_history()
    hist.append({"src": src, "dst": dst, "size": total, "time": time.time()})
    save_history(hist)
    clean = _rmtree(backup)
    return {"src": src, "dst": dst, "size": total, "leftover": None if clean else backup}


def undo_relocate(ctx: Ctx, item: dict) -> dict:
    src, dst = item["src"], item["dst"]
    if not is_junction(src) or norm(os.path.realpath(src)) != norm(os.path.realpath(dst)):
        raise UserError("Klasör artık bu hedefe yönlendirilmiyor; işlem yapılmadı.")
    if not os.path.isdir(dst):
        raise UserError("Taşınan klasör yerinde değil. Disk takılı mı?")
    tmp = src + ".supurge-geri"
    if os.path.lexists(tmp):
        raise UserError(f"Önceki işlemden kalan klasör var:\n{tmp}")
    files, total = _copy_tree(dst, tmp, ctx)
    if _snapshot(dst, Ctx())[0] != files:
        _rmtree(tmp)
        raise UserError("Klasör kopyalanırken değişti; işlem yapılmadı.")
    try:
        remove_junction(src)
    except OSError:
        _rmtree(tmp)
        raise UserError(BUSY)
    try:
        os.rename(tmp, src)
    except OSError:
        make_junction(src, dst)
        _rmtree(tmp)
        raise UserError(BUSY)
    save_history([h for h in load_history() if h["src"] != src])
    clean = _rmtree(dst)
    return {"src": src, "size": total, "leftover": None if clean else dst}


def load_history() -> list[dict]:
    try:
        return json.loads((DATA_DIR / "tasinanlar.json").read_text("utf-8"))
    except (OSError, ValueError):
        return []


def save_history(items):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = DATA_DIR / "tasinanlar.tmp"
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), "utf-8")
    os.replace(tmp, DATA_DIR / "tasinanlar.json")


def folder_sizes(ctx: Ctx, root=None) -> list[tuple]:
    """Taşınabilecek klasörler ve boyutları."""
    out = []
    root = str(root or HOME)
    try:
        names = os.listdir(root)
    except OSError:
        return out
    for name in names:
        p = os.path.join(root, name)
        try:
            check_relocatable(p)
        except (UserError, OSError):
            continue
        size = sum(st.st_size for _, st in walk_files(p, ctx, label="Klasör boyutu"))
        if size >= 50 << 20:
            out.append((p, size))
    return sorted(out, key=lambda x: -x[1])


# ------------------------------------------------------------------ kısayollar

def com_init():
    if IS_WIN:
        ctypes.windll.ole32.CoInitialize(None)


def scan_shortcuts(ctx: Ctx) -> list[tuple]:
    """Hedefi artık olmayan .lnk dosyaları. Takılı olmayan sürücüleri atlar."""
    from PySide6.QtCore import QFileInfo
    appdata = env_path("APPDATA", str(HOME / "AppData/Roaming"))
    roots = [HOME / "Desktop", env_path("PUBLIC", r"C:\Users\Public") / "Desktop",
             appdata / "Microsoft/Windows/Start Menu/Programs",
             PROGDATA / "Microsoft/Windows/Start Menu/Programs"]
    if os.environ.get("OneDrive"):
        roots += [Path(os.environ["OneDrive"]) / n for n in ("Desktop", "Masaüstü")]
    out = []
    for r in roots:
        for path, _ in walk_files(r, ctx, label="Kısayollar"):
            if not path.lower().endswith(".lnk"):
                continue
            target = QFileInfo(path).symLinkTarget()
            # Boş hedef: Mağaza uygulaması ya da Denetim Masası öğesi olabilir
            if not target or not re.match(r"^[A-Za-z]:[/\\]", target):
                continue
            if os.path.exists(target[:3]) and not os.path.lexists(target):
                out.append((path, os.path.normpath(target)))
    return out


# ------------------------------------------------------------------- başlangıç

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"


def _enum_values(hive, key):
    try:
        with winreg.OpenKey(hive, key) as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                yield winreg.EnumValue(k, i)
    except OSError:
        return


def startup_items() -> list[dict]:
    if not IS_WIN:
        return []
    cu, lm = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
    out = []

    def add(name, cmd, hive, sub, admin):
        state = {n: v for n, v, _ in _enum_values(hive, APPROVED + "\\" + sub)}.get(name)
        # Görev Yöneticisi ile aynı kayıt: ilk bayt tekse devre dışı
        enabled = not (isinstance(state, bytes) and state and state[0] & 1)
        out.append({"name": name, "cmd": cmd, "hive": hive, "sub": sub,
                    "admin": admin, "enabled": enabled})

    for hive, key, sub, adm in ((cu, RUN, "Run", False), (lm, RUN, "Run", True),
                                (lm, RUN32, "Run32", True)):
        for name, cmd, _ in _enum_values(hive, key):
            if name:
                add(name, str(cmd), hive, sub, adm)
    startup = "Microsoft/Windows/Start Menu/Programs/Startup"
    for folder, hive, adm in ((env_path("APPDATA", "") / startup, cu, False),
                              (PROGDATA / startup, lm, True)):
        try:
            for f in folder.iterdir():
                if f.name.lower() != "desktop.ini":
                    add(f.name, str(f), hive, "StartupFolder", adm)
        except OSError:
            pass
    return sorted(out, key=lambda x: x["name"].lower())


def set_startup(item: dict, enabled: bool):
    if enabled:
        data = bytes([2]) + bytes(11)
    else:
        filetime = int((time.time() + 11644473600) * 10_000_000)
        data = bytes([3, 0, 0, 0]) + filetime.to_bytes(8, "little")
    try:
        with winreg.CreateKeyEx(item["hive"], APPROVED + "\\" + item["sub"], 0,
                                winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, item["name"], 0, winreg.REG_BINARY, data)
    except PermissionError:
        raise UserError("Bu öğe tüm kullanıcılar için kurulmuş. Değiştirmek için "
                        "Süpürge'yi yönetici olarak başlatın.")


# --------------------------------------------------------------------- kaldırma

# Başka programların ya da donanımın ihtiyaç duyduğu bileşenler
_ESSENTIAL = re.compile("|".join((
    r"visual c\+\+.*(redistributable|runtime)", r"^vcredist", r"visual studio.*tools for office runtime",
    r"\.net\b.*(runtime|framework|host|targeting)", r"asp\.net core", r"windows desktop runtime",
    r"webview2", r"windows app ?(sdk )?runtime", r"\bdirectx\b", r"\bxna framework", r"\bopenal\b",
    r"^microsoft edge( update)?$", r"update health tools", r"güncelleştirme sistem durumu",
    r"\bdrivers?\b(?! ?(booster|easy|genius|updater))", r"sürücüsü", r"\bchipset\b", r"yonga seti",
    r"^realtek\b", r"^amd software", r"nvidia.*(physx|frameview|hd audio|hd ses)",
    r"^intel.*(management engine|serial io|rapid storage|graphics|wireless|bluetooth)",
)), re.I)


def is_essential(name: str) -> bool:
    return bool(_ESSENTIAL.search(re.sub(r"\((r|tm)\)|[®™]", "", name, flags=re.I)))


def installed_apps() -> list[dict]:
    if not IS_WIN:
        return []
    base = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    base32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
    seen, out = set(), []
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE, base), (winreg.HKEY_LOCAL_MACHINE, base32),
                      (winreg.HKEY_CURRENT_USER, base)):
        try:
            with winreg.OpenKey(hive, key) as k:
                subs = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
        except OSError:
            continue
        for sub in subs:
            v = {n: d for n, d, _ in _enum_values(hive, key + "\\" + sub)}
            name, cmd = v.get("DisplayName"), v.get("UninstallString")
            if not name or not cmd or v.get("SystemComponent") == 1 or v.get("ParentKeyName"):
                continue
            ident = (name, v.get("DisplayVersion"))
            if ident in seen:
                continue
            seen.add(ident)
            size = v.get("EstimatedSize")
            out.append({"name": str(name), "version": str(v.get("DisplayVersion") or ""),
                        "publisher": str(v.get("Publisher") or ""), "cmd": str(cmd),
                        "essential": v.get("NoRemove") == 1 or is_essential(str(name)),
                        "size": size * 1024 if isinstance(size, int) else 0})
    return sorted(out, key=lambda a: a["name"].lower())


def split_command(cmd: str) -> tuple[str, str]:
    """Tırnaksız ve boşluklu yolları da çözerek (program, parametreler) döndürür."""
    cmd = os.path.expandvars(cmd.strip())
    if cmd.startswith('"'):
        exe, _, rest = cmd[1:].partition('"')
        return exe, rest.strip()
    m = re.match(r"(.+?\.exe)(?=\s|$)(.*)", cmd, re.I)
    if m:
        return m.group(1), m.group(2).strip()
    exe, _, rest = cmd.partition(" ")
    return exe, rest.strip()


def shell_run(exe: str, params="", verb="open"):
    fn = ctypes.windll.shell32.ShellExecuteW
    fn.restype = ctypes.c_void_p
    rc = fn(None, verb, exe, params or None, None, 1) or 0
    if rc <= 32:
        raise UserError("İşlem başlatılamadı ya da yönetici izni verilmedi.")


def uninstall(app: dict):
    exe, params = split_command(app["cmd"])
    if os.path.basename(exe).lower() in ("msiexec", "msiexec.exe"):
        params = re.sub(r"/I(?=\s*\{)", "/X", params, flags=re.I)
    shell_run(exe, params)


def restart_as_admin():
    if getattr(sys, "frozen", False):
        shell_run(sys.executable, "", "runas")
    else:
        main = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
        shell_run(sys.executable, f'"{main}"', "runas")


def flush_dns(ctx: Ctx):
    r = subprocess.run(["ipconfig", "/flushdns"], capture_output=True,
                       creationflags=0x08000000 if IS_WIN else 0)
    if r.returncode:
        raise UserError("DNS önbelleği temizlenemedi.")
    return "DNS önbelleği temizlendi."


def hibernate_size() -> int:
    """hiberfil.sys boyutu; hazırda bekletme kapalıysa 0."""
    try:
        with os.scandir(SYS_DRIVE) as it:
            return next((e.stat().st_size for e in it if e.name.lower() == "hiberfil.sys"), 0)
    except OSError:
        return 0


def set_hibernate(on: bool):
    shell_run("powercfg.exe", "/hibernate " + ("on" if on else "off"), "runas")
