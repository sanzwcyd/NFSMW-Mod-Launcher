"""Deteksi game dan pemeriksaan awal sebelum main."""
import csv
import io
import os
import struct
import subprocess
import sys

GAME_EXE = "speed.exe"
COMMON_PATHS = [
    r"C:\Program Files (x86)\EA GAMES\Need for Speed Most Wanted\speed.exe",
    r"C:\Program Files\EA GAMES\Need for Speed Most Wanted\speed.exe",
    r"C:\Games\NFSMW\speed.exe",
    r"D:\Games\NFSMW\speed.exe",
    r"C:\Games\Need for Speed Most Wanted\speed.exe",
]
_NOWINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def is_windows() -> bool:
    return sys.platform.startswith("win")


def is_admin() -> bool:
    if not is_windows():
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def find_game() -> str:
    for p in COMMON_PATHS:
        if os.path.isfile(p):
            return p
    if is_windows():
        try:
            import winreg
            for root in (winreg.HKEY_LOCAL_MACHINE,):
                for sub in (r"SOFTWARE\WOW6432Node\EA Games\Need for Speed Most Wanted",
                            r"SOFTWARE\EA Games\Need for Speed Most Wanted"):
                    try:
                        with winreg.OpenKey(root, sub) as k:
                            d, _ = winreg.QueryValueEx(k, "Install Dir")
                        cand = os.path.join(d, GAME_EXE)
                        if os.path.isfile(cand):
                            return cand
                    except OSError:
                        continue
        except Exception:
            pass
    return ""


def pe_machine(path: str):
    """Kembalikan kode arsitektur PE (0x14c = 32-bit) atau None."""
    try:
        with open(path, "rb") as f:
            head = f.read(64)
            if head[:2] != b"MZ":
                return None
            off = struct.unpack_from("<I", head, 0x3C)[0]
            f.seek(off)
            sig = f.read(6)
        if sig[:4] != b"PE\0\0":
            return None
        return struct.unpack("<H", sig[4:6])[0]
    except (OSError, struct.error):
        return None


def running_pids(exe_name: str = GAME_EXE) -> list:
    if not is_windows():
        return []
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq %s" % exe_name, "/FO", "CSV", "/NH"],
            capture_output=True, text=True, creationflags=_NOWINDOW, timeout=15,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    pids = []
    for row in csv.reader(io.StringIO(out)):
        if len(row) > 1 and row[0].lower() == exe_name.lower():
            try:
                pids.append(int(row[1]))
            except ValueError:
                pass
    return pids


def kill_game(exe_name: str = GAME_EXE) -> None:
    if is_windows():
        subprocess.run(["taskkill", "/F", "/IM", exe_name], capture_output=True,
                       creationflags=_NOWINDOW, timeout=15)


def preflight(game_path: str, engine_info: dict) -> list:
    """Daftar pemeriksaan: [{id, label, level(ok|warn|fail), detail}]."""
    items = []

    def add(i, label, level, detail=""):
        items.append({"id": i, "label": label, "level": level, "detail": detail})

    if is_admin():
        add("admin", "Mode administrator", "ok")
    else:
        add("admin", "Mode administrator", "fail",
            "Tutup aplikasi, klik kanan, lalu pilih Run as administrator.")

    if not game_path:
        add("game", "Lokasi game", "fail", "Pilih file speed.exe dulu.")
    elif not os.path.isfile(game_path):
        add("game", "Lokasi game", "fail", "File tidak ditemukan: %s" % game_path)
    elif os.path.basename(game_path).lower() != GAME_EXE:
        add("game", "Lokasi game", "fail", "Yang dipilih harus speed.exe, bukan shortcut atau file lain.")
    else:
        m = pe_machine(game_path)
        if m is None:
            add("game", "Lokasi game", "fail", "speed.exe tidak terbaca sebagai program Windows yang valid.")
        elif m != 0x14C:
            add("game", "Lokasi game", "warn", "speed.exe bukan 32-bit; mesin mod ini dibuat untuk game 32-bit.")
        else:
            low = game_path.lower()
            if "\\program files" in low:
                add("game", "Lokasi game", "warn",
                    "Game ada di Program Files. Kalau gagal, pindahkan ke C:\\Games\\NFSMW.")
            else:
                add("game", "Lokasi game valid", "ok")

    pids = running_pids()
    if pids:
        add("proc", "Proses sisa", "fail", "speed.exe masih berjalan (PID %s). Tutup dulu." % ", ".join(map(str, pids)))
    else:
        add("proc", "Tidak ada proses sisa", "ok")

    if not engine_info.get("available"):
        add("engine", "Mesin mod", "fail", engine_info.get("detail", "File mesin tidak ditemukan."))
    elif not engine_info.get("verified"):
        add("engine", "Mesin mod", "fail", engine_info.get("detail", "Hash mesin tidak cocok."))

    folder = os.path.dirname(game_path) if game_path else ""
    if folder and os.path.isdir(folder):
        for name in ("dinput8.dll", "dxgi.dll", "ReShade.ini", "dgVoodoo.conf"):
            if os.path.exists(os.path.join(folder, name)):
                add("wrapper:" + name, "Ada %s di folder game" % name, "warn",
                    "Bisa bentrok dengan mesin mod. Pindahkan sementara kalau game crash.")
    return items
