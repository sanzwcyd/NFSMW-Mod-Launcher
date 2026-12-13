"""Unduh mesin mod (gMod) dari rilis resmi dan periksa hash-nya sebelum dipakai.
Jalankan sekali sebelum build:  python tools/fetch_engine.py
"""
import hashlib
import os
import sys
import urllib.request

BASE = "https://github.com/gwdevhub/gMod/releases/download/v1.10.4.0/"
FILES = {
    "gMod.dll": "6a741f72f55066829f97e2a3603578eba4f986212ad88a167740792f1ff279a9",
    "d3dx9_43.dll": "2fea401698db2764ec5943de6634bf0eb5dbe191a963b1ef3620a027730b83e9",
}


def main() -> int:
    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine")
    os.makedirs(out_dir, exist_ok=True)
    for name, expected in FILES.items():
        target = os.path.join(out_dir, name)
        if os.path.isfile(target) and hashlib.sha256(open(target, "rb").read()).hexdigest() == expected:
            print("sudah ada dan cocok:", name)
            continue
        print("mengunduh", name)
        with urllib.request.urlopen(BASE + name, timeout=60) as r:
            data = r.read()
        got = hashlib.sha256(data).hexdigest()
        if got != expected:
            print("HASH TIDAK COCOK untuk %s\n  diharapkan: %s\n  didapat:    %s" % (name, expected, got))
            return 1
        with open(target, "wb") as f:
            f.write(data)
        print("ok:", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
