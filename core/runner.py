"""Menjalankan game, memantau apakah game tutup mendadak, dan uji mod satu-satu."""
import os
import subprocess
import threading
import time

from . import engine, gamecheck


def classify(runtime: float, code, window: float) -> dict:
    """Tebakan penyebab game tutup. 'crash' (kode keluar tidak normal),
    'quick' (tutup terlalu cepat), atau 'ok'. Ini heuristik, bukan kepastian."""
    if code not in (0, None):
        verdict = "crash"
    elif runtime < window:
        verdict = "quick"
    else:
        verdict = "ok"
    return {"verdict": verdict, "runtime": round(runtime, 1), "code": code}


class Runner:
    def __init__(self):
        self._proc = None
        self._cancel = threading.Event()
        self._busy = False

    @property
    def busy(self) -> bool:
        return self._busy

    def launch(self, game_path: str, window: float, on_exit) -> None:
        """Jalankan speed.exe, lalu panggil on_exit(hasil) di thread latar saat game tutup."""
        folder = os.path.dirname(game_path)
        proc = subprocess.Popen([game_path], cwd=folder)
        self._proc = proc
        self._busy = True
        start = time.time()

        def watch():
            code = proc.wait()
            self._busy = False
            on_exit(classify(time.time() - start, code, window))

        threading.Thread(target=watch, daemon=True).start()

    def cancel_isolation(self) -> None:
        self._cancel.set()

    def isolate(self, game_path: str, mods: list, hold_sec: float, progress, done) -> None:
        """Uji setiap mod sendirian. progress(i, total, nama) dan done(hasil) dipanggil dari thread latar.
        Game dijalankan dengan satu mod; kalau masih hidup setelah hold_sec detik, dianggap lolos dan ditutup."""
        self._cancel.clear()
        self._busy = True
        folder = os.path.dirname(game_path)

        def work():
            results = []
            try:
                for i, m in enumerate(mods):
                    if self._cancel.is_set():
                        break
                    progress(i, len(mods), m["name"])
                    try:
                        engine.apply(folder, [m["path"]])
                        proc = subprocess.Popen([game_path], cwd=folder)
                    except (engine.EngineError, OSError) as ex:
                        results.append({"id": m["id"], "name": m["name"], "verdict": "error", "detail": str(ex)})
                        break
                    start = time.time()
                    survived = True
                    while time.time() - start < hold_sec:
                        if proc.poll() is not None:
                            survived = False
                            break
                        if self._cancel.is_set():
                            break
                        time.sleep(0.5)
                    if survived:
                        try:
                            proc.terminate()
                            proc.wait(timeout=8)
                        except (OSError, subprocess.TimeoutExpired):
                            gamecheck.kill_game()
                        r = {"verdict": "ok", "runtime": round(time.time() - start, 1), "code": None}
                    else:
                        r = classify(time.time() - start, proc.returncode, hold_sec)
                        if r["verdict"] == "ok":
                            r["verdict"] = "quick"
                    r.update({"id": m["id"], "name": m["name"]})
                    results.append(r)
                    time.sleep(1.5)
            finally:
                self._busy = False
                done(results, self._cancel.is_set())

        threading.Thread(target=work, daemon=True).start()
