"""Lokasi folder data dan resource (aman untuk PyInstaller)."""
import os
import sys

APP_NAME = "NFSMWModLauncher"


def project_root() -> str:
    if getattr(sys, "_MEIPASS", None):
        return sys._MEIPASS  # type: ignore[attr-defined]
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_path(*parts: str) -> str:
    return os.path.join(project_root(), *parts)


def data_dir() -> str:
    """Folder data (config, mod, log). Dipilih di ProgramData supaya path-nya
    sederhana (tanpa nama user/spasi) dan bisa ditulis saat jalan sebagai admin."""
    override = os.environ.get("NFSMW_LAUNCHER_HOME")
    if override:
        base = override
    else:
        base = os.path.join(os.environ.get("ProgramData") or r"C:\ProgramData", APP_NAME)
    os.makedirs(base, exist_ok=True)
    return base


def mods_dir() -> str:
    p = os.path.join(data_dir(), "mods")
    os.makedirs(p, exist_ok=True)
    return p
