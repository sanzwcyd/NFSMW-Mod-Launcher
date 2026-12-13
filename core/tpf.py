"""Pembaca/validator mod tekstur (.tpf dan .zip).

Format .tpf (sesuai kode uMod, dikreditkan ke TPFcreate oleh Tonttu):
  1. Setiap 4 byte di-XOR dengan 0x3FA43FA4 (little-endian); sisa byte di-XOR 0xA4.
  2. Hasilnya zip dengan enkripsi password bawaan (ZipCrypto).
  3. Di dalamnya ada texmod.def, baris "hash|namafile".
Tujuannya di sini hanya validasi, hitung jumlah tekstur, dan perkiraan ukuran.
"""
import io
import struct
import zipfile

_XOR = 0x3FA43FA4
_PW = bytes([
    0x73, 0x2A, 0x63, 0x7D, 0x5F, 0x0A, 0xA6, 0xBD,
    0x7D, 0x65, 0x7E, 0x67, 0x61, 0x2A, 0x7F, 0x7F,
    0x74, 0x61, 0x67, 0x5B, 0x60, 0x70, 0x45, 0x74,
    0x5C, 0x22, 0x74, 0x5D, 0x6E, 0x6A, 0x73, 0x41,
    0x77, 0x6E, 0x46, 0x47, 0x77, 0x49, 0x0C, 0x4B,
    0x46, 0x6F,
])
DDS_MAGIC = b"DDS "


def xor_bytes(data: bytes) -> bytes:
    """XOR simetris: dipakai untuk decode dan encode."""
    n = len(data) // 4
    words = struct.unpack("<%dI" % n, data[: n * 4])
    out = struct.pack("<%dI" % n, *[w ^ _XOR for w in words])
    tail = bytes(b ^ (_XOR & 0xFF) for b in data[n * 4:])
    return out + tail


def _trim_trailer(data: bytes) -> bytes:
    pos = len(data) - 1
    while pos > 0 and data[pos] != 0:
        pos -= 1
    if 0 < pos < len(data) - 1:
        return data[: pos + 1]
    return data


def inspect(path: str) -> dict:
    """Periksa satu file mod. Tidak pernah melempar error; hasil selalu dict:
    {ok, kind, textures, unpacked_bytes, problems: [str]}"""
    res = {"ok": False, "kind": "", "textures": 0, "unpacked_bytes": 0, "problems": []}
    lower = path.lower()
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        res["problems"].append("File tidak bisa dibuka: %s" % e.strerror)
        return res
    if not raw:
        res["problems"].append("File kosong.")
        return res

    password = None
    if lower.endswith(".tpf"):
        res["kind"] = "tpf"
        raw = _trim_trailer(xor_bytes(raw))
        password = _PW
    elif lower.endswith(".zip"):
        res["kind"] = "zip"
    else:
        res["problems"].append("Format tidak didukung (pakai .tpf atau .zip).")
        return res

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        res["problems"].append("Isi file tidak terbaca. File mungkin rusak atau tidak lengkap; coba unduh ulang.")
        return res
    if password:
        zf.setpassword(password)

    names = {i.filename.replace("\\", "/").lstrip("./").lower(): i for i in zf.infolist()}
    entries = []
    if "texmod.def" in names:
        try:
            text = zf.read(names["texmod.def"]).decode("utf-8", "ignore")
        except (RuntimeError, zipfile.BadZipFile, ValueError):
            res["problems"].append("texmod.def tidak bisa dibaca (password atau enkripsi tidak cocok).")
            return res
        for line in text.splitlines():
            if "|" not in line:
                continue
            h, fname = line.split("|", 1)
            try:
                int(h.strip(), 16)
            except ValueError:
                res["problems"].append("Baris hash tidak valid: %r" % line[:40])
                continue
            entries.append(fname.strip().replace("\\", "/").lstrip("./").lower())
    else:
        entries = [n for n in names if not n.endswith("/") and n != "content.txt"]

    missing, bad_img = 0, 0
    total = 0
    for e in entries:
        info = names.get(e)
        if info is None:
            missing += 1
            continue
        total += info.file_size
        if e.endswith(".dds"):
            try:
                with zf.open(info) as fh:
                    if fh.read(4) != DDS_MAGIC:
                        bad_img += 1
            except (RuntimeError, zipfile.BadZipFile, ValueError):
                bad_img += 1
    res["textures"] = len(entries) - missing
    res["unpacked_bytes"] = total
    if not entries:
        res["problems"].append("Tidak ada tekstur di dalam mod ini.")
    if missing:
        res["problems"].append("%d tekstur terdaftar tapi tidak ada di dalam file." % missing)
    if bad_img:
        res["problems"].append("%d gambar tidak valid (bukan DDS). Bisa bikin game crash." % bad_img)
    res["ok"] = bool(entries) and not missing and not bad_img
    return res
