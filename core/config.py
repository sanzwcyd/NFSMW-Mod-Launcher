"""Konfigurasi dan daftar mod (JSON, ditulis atomik)."""
import copy
import json
import os
import tempfile

from .paths import data_dir

DEFAULTS = {
    "game_path": "",
    "theme": "auto",          # auto | light | dark
    "big_mod_mb": 150,        # ambang peringatan ukuran mod (MB, setelah diekstrak)
    "crash_window_sec": 25,   # game yang tutup lebih cepat dari ini dianggap mencurigakan
    "mods": [],
}


class Config:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(data_dir(), "config.json")
        self.data = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                self.data.update({k: loaded[k] for k in DEFAULTS if k in loaded})
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            # file rusak: simpan salinannya, mulai dari default
            try:
                os.replace(self.path, self.path + ".rusak")
            except OSError:
                pass

    def save(self) -> None:
        folder = os.path.dirname(self.path)
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def __getitem__(self, key):
        return self.data[key]

    def __setitem__(self, key, value):
        self.data[key] = value

    def find_mod(self, mod_id: str):
        for m in self.data["mods"]:
            if m["id"] == mod_id:
                return m
        return None
