"""Laporan diagnostik, pembacaan log crash Windows, dan clipboard."""
import os
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET

from . import engine, gamecheck
from .tpf import inspect as inspect_mod

APP_VERSION = "0.1.0"
_NS = {"e": "http://schemas.microsoft.com/win/2004/08/events/event"}
_NOWINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def recent_crashes(exe_name: str = "speed.exe", limit: int = 3) -> list:
    """Baca event 'Application Error' (ID 1000) terbaru untuk speed.exe dari Event Viewer."""
    if not gamecheck.is_windows():
        return []
    query = "*[System[Provider[@Name='Application Error'] and (EventID=1000)]]"
    try:
        out = subprocess.run(
            ["wevtutil", "qe", "Application", "/q:" + query, "/c:30", "/rd:true", "/f:xml"],
            capture_output=True, text=True, creationflags=_NOWINDOW, timeout=20,
        ).stdout
        root = ET.fromstring("<r>%s</r>" % out)
    except (OSError, subprocess.SubprocessError, ET.ParseError):
        return []
    found = []
    for ev in root.findall("e:Event", _NS):
        data = [(d.text or "") for d in ev.findall("e:EventData/e:Data", _NS)]
        if len(data) < 8 or data[0].lower() != exe_name.lower():
            continue
        t = ev.find("e:System/e:TimeCreated", _NS)
        found.append({
            "time": t.get("SystemTime", "") if t is not None else "",
            "module": data[3], "exception": data[6], "offset": data[7],
        })
        if len(found) >= limit:
            break
    return found


def build_report(cfg, game_path: str, checks: list, mods: list) -> str:
    L = []
    L.append("NFSMW Mod Launcher %s" % APP_VERSION)
    L.append("Windows: %s | Python %s | admin: %s" % (platform.platform(), sys.version.split()[0], gamecheck.is_admin()))
    L.append("")
    L.append("Game: %s" % (game_path or "(belum dipilih)"))
    if game_path and os.path.isfile(game_path):
        L.append("  ukuran speed.exe: %d byte | arsitektur PE: %s" % (os.path.getsize(game_path), hex(gamecheck.pe_machine(game_path) or 0)))
        folder = os.path.dirname(game_path)
        L.append("  status mesin di folder game: %s" % engine.status(folder))
        extras = [n for n in os.listdir(folder) if n.lower().endswith((".asi", ".dll", ".ini")) and n.lower() in
                  ("d3d9.dll", "dinput8.dll", "dxgi.dll", "d3dx9_43.dll", "reshade.ini", "dgvoodoo.conf", "modlist.txt")]
        L.append("  file terkait di folder game: %s" % (", ".join(sorted(extras)) or "-"))
    e = engine.info()
    L.append("Mesin gMod: tersedia=%s, hash cocok=%s" % (e["available"], e["verified"]))
    L.append("")
    L.append("Pemeriksaan awal:")
    for c in checks:
        L.append("  [%s] %s %s" % (c["level"], c["label"], ("- " + c["detail"]) if c["detail"] else ""))
    L.append("")
    L.append("Mod (%d):" % len(mods))
    for m in mods:
        L.append("  %s %s | %.1f MB diekstrak | %d tekstur | %s" % (
            "[aktif]" if m.get("enabled") else "[mati] ", m["name"], m.get("unpacked_bytes", 0) / 1048576,
            m.get("textures", 0), "; ".join(m.get("problems", [])) or "tidak ada masalah terdeteksi"))
    cr = recent_crashes()
    L.append("")
    L.append("Crash speed.exe terbaru di Event Viewer:")
    if cr:
        for c in cr:
            L.append("  %s | modul: %s | kode: %s | offset: %s" % (c["time"], c["module"], c["exception"], c["offset"]))
    else:
        L.append("  (tidak ada / tidak terbaca)")
    return "\n".join(L)


def copy_to_clipboard(text: str) -> bool:
    if not gamecheck.is_windows():
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        k32.GlobalAlloc.restype = ctypes.c_void_p
        k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        k32.GlobalLock.restype = ctypes.c_void_p
        k32.GlobalLock.argtypes = [ctypes.c_void_p]
        k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        u32.OpenClipboard.argtypes = [wintypes.HWND]
        u32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
        data = (text + "\0").encode("utf-16-le")
        if not u32.OpenClipboard(None):
            return False
        try:
            u32.EmptyClipboard()
            h = k32.GlobalAlloc(0x0002, len(data))
            p = k32.GlobalLock(h)
            ctypes.memmove(p, data, len(data))
            k32.GlobalUnlock(h)
            u32.SetClipboardData(13, h)
        finally:
            u32.CloseClipboard()
        return True
    except Exception:
        return False
