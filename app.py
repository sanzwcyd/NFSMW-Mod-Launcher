"""NFSMW Mod Launcher: antarmuka pywebview + logika di core/."""
import json
import os
import shutil
import time
import uuid

import webview

from core import diagnostics, engine, gamecheck
from core.config import Config
from core.paths import data_dir, mods_dir, resource_path
from core.runner import Runner
from core.tpf import inspect as inspect_mod

GAME_TITLE = "Need for Speed Most Wanted"
EXTS = (".tpf", ".zip")


class Api:
    """Semua method publik bisa dipanggil dari JavaScript (window.pywebview.api.*)."""

    def __init__(self):
        self._cfg = Config()
        self._runner = Runner()
        self._window = None
        if not self._cfg["game_path"]:
            found = gamecheck.find_game()
            if found:
                self._cfg["game_path"] = found
                self._cfg.save()

    # ---------- util internal ----------
    def _emit(self, event: dict) -> None:
        if self._window is not None:
            try:
                self._window.evaluate_js("window.onLauncherEvent(%s)" % json.dumps(event))
            except Exception:
                pass

    def _checks(self) -> list:
        return gamecheck.preflight(self._cfg["game_path"], engine.info())

    def _mod_view(self, m: dict) -> dict:
        big = m.get("unpacked_bytes", 0) > self._cfg["big_mod_mb"] * 1048576
        return {
            "id": m["id"], "name": m["name"], "enabled": bool(m.get("enabled")),
            "textures": m.get("textures", 0),
            "size_mb": round(m.get("unpacked_bytes", 0) / 1048576, 1),
            "ok": bool(m.get("ok")), "problems": m.get("problems", []), "big": big,
        }

    def _enabled_paths(self) -> list:
        return [os.path.join(mods_dir(), m["file"]) for m in self._cfg["mods"]
                if m.get("enabled") and m.get("ok") and os.path.isfile(os.path.join(mods_dir(), m["file"]))]

    # ---------- state ----------
    def get_state(self) -> dict:
        game = self._cfg["game_path"]
        return {
            "version": diagnostics.APP_VERSION,
            "theme": self._cfg["theme"],
            "game": {"title": GAME_TITLE, "path": game},
            "checks": self._checks(),
            "mods": [self._mod_view(m) for m in self._cfg["mods"]],
            "busy": self._runner.busy,
            "settings": {"big_mod_mb": self._cfg["big_mod_mb"], "crash_window_sec": self._cfg["crash_window_sec"]},
            "engine_status": engine.status(os.path.dirname(game)) if game and os.path.isdir(os.path.dirname(game)) else "",
        }

    # ---------- game ----------
    def pick_game(self) -> dict:
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False,
                                              file_types=("speed.exe (speed.exe)", "Semua file (*.*)"))
        if res:
            self._cfg["game_path"] = os.path.normpath(res[0])
            self._cfg.save()
        return self.get_state()

    # ---------- mod ----------
    def pick_mods(self) -> dict:
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True,
                                              file_types=("Mod tekstur (*.tpf;*.zip)", "Semua file (*.*)"))
        return self.add_mods(list(res or []))

    def add_mods(self, paths: list) -> dict:
        added, rejected = [], []
        for p in paths:
            base = os.path.basename(p)
            ext = os.path.splitext(base)[1].lower()
            if ext not in EXTS:
                rejected.append({"name": base, "reason": "Format tidak didukung. Pakai file .tpf atau .zip."})
                continue
            mod_id = uuid.uuid4().hex[:8]
            stored = "%s%s" % (mod_id, ext)
            try:
                shutil.copy2(p, os.path.join(mods_dir(), stored))
            except OSError as ex:
                rejected.append({"name": base, "reason": "File tidak bisa disalin: %s" % ex.strerror})
                continue
            info = inspect_mod(os.path.join(mods_dir(), stored))
            self._cfg["mods"].append({
                "id": mod_id, "name": base, "file": stored, "ok": info["ok"],
                "textures": info["textures"], "unpacked_bytes": info["unpacked_bytes"],
                "problems": info["problems"], "enabled": bool(info["ok"]),
                "enabled_at": time.time() if info["ok"] else 0,
            })
            added.append(base)
        self._cfg.save()
        return {"added": added, "rejected": rejected, "state": self.get_state()}

    def set_enabled(self, mod_id: str, enabled: bool) -> dict:
        m = self._cfg.find_mod(mod_id)
        if m:
            if enabled and not m.get("ok"):
                return {"error": "Mod ini bermasalah dan tidak bisa dinyalakan: " + "; ".join(m.get("problems", [])),
                        "state": self.get_state()}
            m["enabled"] = bool(enabled)
            m["enabled_at"] = time.time() if enabled else 0
            self._cfg.save()
        return {"state": self.get_state()}

    def remove_mod(self, mod_id: str) -> dict:
        m = self._cfg.find_mod(mod_id)
        if m:
            try:
                os.remove(os.path.join(mods_dir(), m["file"]))
            except OSError:
                pass
            self._cfg["mods"] = [x for x in self._cfg["mods"] if x["id"] != mod_id]
            self._cfg.save()
        return self.get_state()

    # ---------- pengaturan ----------
    def set_theme(self, theme: str) -> dict:
        if theme in ("auto", "light", "dark"):
            self._cfg["theme"] = theme
            self._cfg.save()
        return self.get_state()

    def set_settings(self, big_mod_mb, crash_window_sec) -> dict:
        try:
            self._cfg["big_mod_mb"] = max(10, min(4000, int(big_mod_mb)))
            self._cfg["crash_window_sec"] = max(5, min(180, int(crash_window_sec)))
            self._cfg.save()
        except (TypeError, ValueError):
            pass
        return self.get_state()

    def restore_game(self) -> dict:
        game = self._cfg["game_path"]
        if not game or not os.path.isdir(os.path.dirname(game)):
            return {"ok": False, "message": "Lokasi game belum valid."}
        if self._runner.busy:
            return {"ok": False, "message": "Tutup game dulu, baru kembalikan folder game."}
        try:
            done = engine.restore(os.path.dirname(game))
        except engine.EngineError as ex:
            return {"ok": False, "message": str(ex)}
        return {"ok": True, "message": ("; ".join(done) if done else "Folder game sudah dalam kondisi asli.")}

    def open_data_folder(self) -> bool:
        try:
            os.startfile(data_dir())  # type: ignore[attr-defined]
            return True
        except (AttributeError, OSError):
            return False

    # ---------- main ----------
    def launch(self) -> dict:
        if self._runner.busy:
            return {"ok": False, "problems": [{"label": "Game sedang berjalan", "detail": "Tutup game dulu."}]}
        checks = self._checks()
        fails = [c for c in checks if c["level"] == "fail"]
        if fails:
            return {"ok": False, "problems": fails, "state": self.get_state()}
        game = self._cfg["game_path"]
        mods = self._enabled_paths()
        try:
            engine.apply(os.path.dirname(game), mods)
        except engine.EngineError as ex:
            return {"ok": False, "problems": [{"label": "Gagal menyiapkan game", "detail": str(ex)}]}
        try:
            self._runner.launch(game, self._cfg["crash_window_sec"], self._on_game_exit)
        except OSError as ex:
            return {"ok": False, "problems": [{
                "label": "speed.exe tidak bisa dijalankan",
                "detail": "Windows menolak: %s. Pastikan aplikasi berjalan sebagai administrator." % ex.strerror}]}
        return {"ok": True, "mods": len(mods)}

    def _suspect(self):
        active = [m for m in self._cfg["mods"] if m.get("enabled") and m.get("ok")]
        if not active:
            return None
        big = [m for m in active if m.get("unpacked_bytes", 0) > self._cfg["big_mod_mb"] * 1048576]
        if big:
            m = max(big, key=lambda x: x.get("unpacked_bytes", 0))
            return {"id": m["id"], "name": m["name"], "reason": "Ukuran besar, bisa bikin game crash"}
        m = max(active, key=lambda x: x.get("enabled_at", 0))
        return {"id": m["id"], "name": m["name"], "reason": "Mod yang terakhir dinyalakan"}

    def _on_game_exit(self, res: dict) -> None:
        ev = {"type": "game_exit", "verdict": res["verdict"], "runtime": res["runtime"], "code": res["code"]}
        if res["verdict"] in ("crash", "quick"):
            ev["suspect"] = self._suspect()
            crashes = diagnostics.recent_crashes(limit=1)
            ev["crash"] = crashes[0] if crashes else None
        self._emit(ev)

    def disable_and_launch(self, mod_id: str) -> dict:
        self.set_enabled(mod_id, False)
        return self.launch()

    # ---------- cek satu-satu ----------
    def isolate(self) -> dict:
        if self._runner.busy:
            return {"ok": False, "problems": [{"label": "Game sedang berjalan", "detail": "Tutup game dulu."}]}
        checks = self._checks()
        fails = [c for c in checks if c["level"] == "fail"]
        if fails:
            return {"ok": False, "problems": fails}
        mods = [{"id": m["id"], "name": m["name"], "path": os.path.join(mods_dir(), m["file"])}
                for m in self._cfg["mods"] if m.get("enabled") and m.get("ok")]
        if not mods:
            return {"ok": False, "problems": [{"label": "Belum ada mod aktif", "detail": "Nyalakan minimal satu mod dulu."}]}
        hold = max(15, int(self._cfg["crash_window_sec"]))

        def progress(i, total, name):
            self._emit({"type": "isolate_progress", "index": i, "total": total, "name": name, "hold": hold})

        def done(results, cancelled):
            self._emit({"type": "isolate_done", "results": results, "cancelled": cancelled})

        self._runner.isolate(self._cfg["game_path"], mods, hold, progress, done)
        return {"ok": True, "total": len(mods), "hold": hold}

    def cancel_isolation(self) -> bool:
        self._runner.cancel_isolation()
        return True

    # ---------- diagnostik ----------
    def copy_diagnostics(self) -> dict:
        text = diagnostics.build_report(self._cfg, self._cfg["game_path"], self._checks(),
                                        [dict(m) for m in self._cfg["mods"]])
        ok = diagnostics.copy_to_clipboard(text)
        return {"ok": ok, "text": text if not ok else ""}

    # ---------- drag and drop ----------
    def _on_drop(self, event: dict) -> None:
        files = (event.get("dataTransfer") or {}).get("files") or []
        paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
        if paths:
            res = self.add_mods(paths)
            self._emit({"type": "mods_added", "added": res["added"], "rejected": res["rejected"]})

    def _on_loaded(self) -> None:
        try:
            from webview.dom import DOMEventHandler
            el = self._window.dom.get_element("#drop")
            if el:
                el.events.drop += DOMEventHandler(self._on_drop, True, True)
        except Exception:
            pass  # drag and drop opsional; tombol pilih file tetap jalan


def main() -> None:
    api = Api()
    window = webview.create_window(
        "NFSMW Mod Launcher", resource_path("ui", "index.html"), js_api=api,
        width=960, height=640, min_size=(900, 600), background_color="#F5F5F7",
    )
    api._window = window
    window.events.loaded += api._on_loaded
    webview.start()


if __name__ == "__main__":
    main()
