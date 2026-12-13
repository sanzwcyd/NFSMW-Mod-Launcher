# NFSMW Mod Launcher (v0.1)

Launcher untuk memasang mod tekstur `.tpf` di Need for Speed Most Wanted (2005), tanpa mengutak-atik TexMod/uMod.
Python + pywebview (tampilan HTML/CSS). Desainnya Apple style, tema terang/gelap ikut sistem.

## Cara kerja
- Mesinnya **gMod** (kelanjutan uMod, GPL-3.0) yang dipasang sebagai `d3d9.dll` di folder game.
- Launcher menulis `modlist.txt` (daftar mod aktif) di folder game, lalu menjalankan `speed.exe`. Tanpa GUI uMod.
- `d3d9.dll` lain milik program lain di-backup dulu, dan semuanya bisa dikembalikan lewat **Pengaturan > Pulihkan folder game**.
- File `.tpf` dibaca dan divalidasi sebelum dipakai (jumlah tekstur, ukuran, gambar rusak).

## Cara dapat `.exe` tanpa install apa-apa (GitHub Actions)
1. Upload isi folder ini ke repo GitHub (private boleh).
2. Buka tab **Actions > build > Run workflow**.
3. Setelah selesai, unduh artifact **NFSMWModLauncher** (berisi `NFSMWModLauncher.exe`).

Build lokal: jalankan `build.bat` (butuh Python 3.12). Jalan dari source: `python tools/fetch_engine.py`, lalu `python app.py` dari terminal administrator.

## Cara pakai
1. Jalankan `.exe` (otomatis minta izin administrator).
2. Pilih `speed.exe` kalau belum terdeteksi (**Ganti lokasi game**).
3. Tarik file `.tpf`/`.zip` ke kotak mod, atau klik kotaknya.
4. Nyalakan mod yang diinginkan, tekan **Main**.
5. Kalau game crash: dialog muncul dengan mod yang dicurigai. Pakai **Cek mod satu-satu** untuk mencari mod bermasalah, dan **Salin diagnostik** untuk dikirim ke chat.

## Yang sudah dites dan yang belum
Sudah dites (di Linux, bukan di Windows): pembaca `.tpf` terhadap zip berenkripsi asli, pasang/pulihkan folder game, konfigurasi, logika tampilan dengan API tiruan (23 pemeriksaan), dan hash gMod terhadap rilis resmi.

**Belum dites:** jalan di Windows, build PyInstaller + pywebview, drag and drop, pembacaan Event Viewer, deteksi crash, dan **apakah gMod (dibuat untuk Guild Wars) bisa memuat mod di NFSMW**. Itu yang paling perlu dites lebih dulu. Tampilan juga belum dilihat langsung di layar.

## Kalau tidak jalan
- "Mode administrator" gagal: klik kanan `.exe`, Run as administrator.
- Game crash saat mod dimuat: pakai Cek mod satu-satu; periksa mod besar; coba pindahkan `dinput8.dll`/ReShade dari folder game.
- Ingin kembali bersih: Pengaturan > Pulihkan folder game.

## Struktur
`app.py` (jendela + API) · `core/` (tpf, engine, gamecheck, runner, diagnostics, config) · `ui/index.html` · `tools/fetch_engine.py` · `tests/` · `.github/workflows/build.yml`
