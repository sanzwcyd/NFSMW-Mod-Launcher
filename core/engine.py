"""Mesin mod: gMod (kelanjutan uMod, GPL-3.0) dipasang sebagai d3d9.dll di folder game.

gMod membaca modlist.txt (satu path lengkap mod per baris) saat game mulai, jadi
tidak perlu GUI uMod. Semua perubahan di folder game dicatat di manifest dan
bisa dikembalikan lewat restore().
"""
import hashlib
import json
import os
import shutil

from .paths import resource_path

# gMod v1.10.4.0 (rilis resmi gwdevhub/gMod); diperiksa lewat tools/fetch_engine.py
EXPECTED_SHA256 = "6a741f72f55066829f97e2a3603578eba4f986212ad88a167740792f1ff279a9"
D3DX9_SHA256 = "2fea401698db2764ec5943de6634bf0eb5dbe191a963b1ef3620a027730b83e9"
BACKUP_NAME = "d3d9.dll.nfsmw-launcher-backup"
MANIFEST_NAME = "nfsmw-launcher-manifest.json"
MODLIST_NAME = "modlist.txt"


class EngineError(Exception):
    """Pesan sudah dalam bahasa pengguna."""


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def engine_dll() -> str:
    return resource_path("engine", "gMod.dll")


def d3dx9_dll() -> str:
    return resource_path("engine", "d3dx9_43.dll")


def info() -> dict:
    p = engine_dll()
    if not os.path.isfile(p):
        return {"available": False, "verified": False,
                "detail": "engine\\gMod.dll tidak ada. Jalankan tools\\fetch_engine.py atau build ulang."}
    ok = sha256_file(p) == EXPECTED_SHA256
    return {"available": True, "verified": ok,
            "detail": "" if ok else "Hash gMod.dll tidak cocok dengan versi yang diharapkan; file tidak dipakai."}


def _system_has_d3dx9() -> bool:
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return any(os.path.exists(os.path.join(root, d, "d3dx9_43.dll")) for d in ("SysWOW64", "System32"))


def _read_manifest(game_dir: str) -> dict:
    try:
        with open(os.path.join(game_dir, MANIFEST_NAME), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _write_manifest(game_dir: str, data: dict) -> None:
    with open(os.path.join(game_dir, MANIFEST_NAME), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def status(game_dir: str) -> str:
    """clean | installed | foreign (ada d3d9.dll lain di folder game)."""
    d3d9 = os.path.join(game_dir, "d3d9.dll")
    if not os.path.exists(d3d9):
        return "clean"
    try:
        return "installed" if sha256_file(d3d9) == EXPECTED_SHA256 else "foreign"
    except OSError:
        return "foreign"


def apply(game_dir: str, mod_paths: list) -> None:
    e = info()
    if not e["available"] or not e["verified"]:
        raise EngineError(e["detail"])
    d3d9 = os.path.join(game_dir, "d3d9.dll")
    backup = os.path.join(game_dir, BACKUP_NAME)
    manifest = _read_manifest(game_dir)
    try:
        st = status(game_dir)
        if st == "foreign":
            if os.path.exists(backup):
                raise EngineError(
                    "Di folder game ada d3d9.dll milik program lain, dan backup lama sudah ada. "
                    "Pindahkan d3d9.dll itu sendiri dulu, lalu coba lagi.")
            shutil.move(d3d9, backup)
            manifest["backup"] = True
        if st != "installed":
            shutil.copy2(engine_dll(), d3d9)
        if not _system_has_d3dx9() and os.path.isfile(d3dx9_dll()):
            target = os.path.join(game_dir, "d3dx9_43.dll")
            if not os.path.exists(target):
                shutil.copy2(d3dx9_dll(), target)
                manifest["copied_d3dx9"] = True
        lines = [os.path.normpath(p) for p in mod_paths]
        with open(os.path.join(game_dir, MODLIST_NAME), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + ("\n" if lines else ""))
        manifest["installed"] = True
        _write_manifest(game_dir, manifest)
    except PermissionError:
        raise EngineError("Windows menolak menulis ke folder game. Jalankan aplikasi sebagai administrator "
                          "atau pindahkan game ke C:\\Games\\NFSMW.")
    except OSError as ex:
        raise EngineError("Gagal menyiapkan folder game: %s" % ex)


def restore(game_dir: str) -> list:
    """Kembalikan folder game ke kondisi semula. Mengembalikan daftar langkah."""
    done = []
    manifest = _read_manifest(game_dir)
    d3d9 = os.path.join(game_dir, "d3d9.dll")
    backup = os.path.join(game_dir, BACKUP_NAME)
    try:
        ml = os.path.join(game_dir, MODLIST_NAME)
        if os.path.exists(ml):
            os.remove(ml)
            done.append("modlist.txt dihapus")
        if status(game_dir) == "installed":
            os.remove(d3d9)
            done.append("d3d9.dll mesin mod dihapus")
        if os.path.exists(backup) and not os.path.exists(d3d9):
            shutil.move(backup, d3d9)
            done.append("d3d9.dll asli dikembalikan")
        if manifest.get("copied_d3dx9"):
            t = os.path.join(game_dir, "d3dx9_43.dll")
            if os.path.exists(t) and sha256_file(t) == D3DX9_SHA256:
                os.remove(t)
                done.append("d3dx9_43.dll tambahan dihapus")
        mf = os.path.join(game_dir, MANIFEST_NAME)
        if os.path.exists(mf):
            os.remove(mf)
    except PermissionError:
        raise EngineError("Windows menolak mengubah folder game. Jalankan sebagai administrator.")
    except OSError as ex:
        raise EngineError("Gagal mengembalikan folder game: %s" % ex)
    return done
