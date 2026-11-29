# Chaos Image Encryption Benchmark

Benchmark komparatif enkripsi citra asimetris berbasis chaos pada dataset USC-SIPI dan UCID. Repository ini sudah menyertakan kedua engine; tidak perlu clone repository metode secara terpisah.

| Metode | Chaotic map | Kriptografi asimetris |
|---|---|---|
| Method 1 | 2D Hénon | RSA dan ECC |
| Method 2 | 2DLMUTF | RSA dan ECC |

## 1. Persyaratan

- Python 3.12 (versi yang digunakan dalam eksperimen referensi).
- Git, curl, dan utilitas POSIX `cksum`.
- RAM 8 GB atau lebih sebagai rekomendasi awal; mulai dengan 1–2 worker apabila memori terbatas.
- Disarankan menyediakan minimal 25 GB ruang kosong untuk dataset, environment, dan keluaran benchmark. Runner berhenti sebelum chunk baru jika ruang kosong kurang dari 10 GiB.
- Internet untuk instalasi paket dan pengunduhan dataset.

**Windows:** gunakan WSL2 dengan Ubuntu 24.04. Script saat ini menggunakan `fcntl` untuk penguncian runner, `cksum` untuk verifikasi USC-SIPI, serta symbolic link untuk input batch. Python native Windows (PowerShell/CMD) belum didukung untuk keseluruhan pipeline tanpa perubahan kode.

**Linux dan macOS:** dapat menggunakan terminal langsung dengan dependency yang sesuai.

## 2. Instalasi

### A. Windows 10/11 (WSL2 — direkomendasikan)

1. Buka PowerShell sebagai Administrator. Pada Windows yang mendukung WSL2, jalankan:

   ```powershell
   wsl --install -d Ubuntu-24.04
   ```

2. Restart Windows jika diminta. Buka Ubuntu 24.04 dari Start Menu dan buat username serta password Linux saat instalasi pertama. Password tersebut tidak tampil ketika diketik.

3. Jika perlu, periksa versi WSL dari PowerShell:

   ```powershell
   wsl -l -v
   ```

   Pastikan distribusi Ubuntu menggunakan versi 2. Jika WSL sudah terpasang, gunakan distribusi Ubuntu 24.04 yang tersedia. Lihat [panduan resmi Microsoft](https://learn.microsoft.com/windows/wsl/install) apabila instalasi gagal atau virtualisasi belum aktif.

4. **Mulai langkah berikutnya di terminal Ubuntu, bukan PowerShell.** Instal dependency sistem:

   ```bash
   sudo apt update
   sudo apt install -y python3.12 python3.12-venv git curl coreutils
   ```

5. Simpan repository di filesystem Linux (`~/projects`), bukan `/mnt/c`, untuk mengurangi kendala I/O dan symbolic link:

   ```bash
   mkdir -p ~/projects
   cd ~/projects
   git clone https://github.com/idrislind/chaos-image-encryption-benchmark.git
   cd chaos-image-encryption-benchmark
   python3.12 -m venv .venv
   source .venv/bin/activate
   ```

   Lanjutkan ke bagian C. Python yang terpasang di Windows tidak menggantikan Python di Ubuntu WSL.

### B. Linux (Ubuntu 24.04) / macOS

Ubuntu:

```bash
sudo apt update
sudo apt install -y python3.12 python3.12-venv git curl coreutils
```

macOS: pastikan Git dan Python 3.12 sudah tersedia. Jika menggunakan Homebrew, `brew install python@3.12 git` dapat digunakan bila diperlukan. macOS sudah menyediakan curl dan cksum.

Untuk keduanya:

```bash
git clone https://github.com/idrislind/chaos-image-encryption-benchmark.git
cd chaos-image-encryption-benchmark
python3.12 -m venv .venv
source .venv/bin/activate
```

### C. Instal dependency Python (semua platform yang didukung)

Jalankan di root repository, dengan virtual environment aktif:

```bash
python --version
python -m pip install --upgrade pip
python -m pip install -r requirements.txt -r engines/method_1/requirements.txt -r engines/method_2/requirements.txt
python -m pip check
```

`requirements.txt` di root hanya mencakup dependency pengelolaan dataset; dependency kedua engine juga diperlukan untuk benchmark. `requirements-lock.txt` merupakan snapshot environment eksperimen sebelumnya. Untuk mencoba mereproduksi versi paket tersebut, gunakan environment baru dan tambahkan `-c requirements-lock.txt` pada command instalasi dependency di atas. Ketersediaan versi paket dapat berbeda antarplatform; catat versi yang benar-benar berhasil dipasang (`python -m pip freeze`).

Periksa utilitas dan CLI:

```bash
git --version
curl --version
command -v cksum
python scripts/datasets.py --help
python scripts/run_dataset_benchmark_parallel.py --help
```

## 3. Download dan validasi dataset

Jalankan dari root repository:

```bash
python scripts/datasets.py acquire --dataset usc_sipi
python scripts/datasets.py validate --dataset usc_sipi
python scripts/datasets.py acquire --dataset ucid
python scripts/datasets.py validate --dataset all
cat metadata/validation_report.json
```

UCID secara default diperoleh dari mirror GitHub pihak ketiga. Jika mirror tidak tersedia atau tidak lengkap, gunakan arsip TIFF asli dari sumber tepercaya:

```bash
python scripts/datasets.py acquire --dataset ucid --ucid-source /path/to/ucid.zip
python scripts/datasets.py validate --dataset all
```

Contoh path arsip yang ada di folder Downloads Windows, dari Ubuntu WSL (ganti `USERNAME`):

```bash
python scripts/datasets.py acquire --dataset ucid --ucid-source "/mnt/c/Users/USERNAME/Downloads/ucid.zip"
python scripts/datasets.py validate --dataset all
```

Opsi `--ucid-source` juga menerima direktori TIFF atau arsip tar.gz. Dataset yang sudah ada tidak ditimpa secara otomatis. Jika validasi gagal, periksa laporan, pindahkan dataset bermasalah ke lokasi cadangan, dan unduh atau impor ulang. Untuk arsip cache yang rusak, hapus hanya arsip yang bersangkutan sebelum mencoba ulang.

Jumlah citra yang diharapkan:

| Dataset/kategori | Jumlah TIFF |
|---|---:|
| USC-SIPI misc | 39 |
| USC-SIPI textures (unrotated) | 64 |
| USC-SIPI rotate | 91 |
| USC-SIPI aerials | 38 |
| USC-SIPI sequences | 69 |
| **USC-SIPI total** | **301** |
| **UCID v2** | **1.338** |
| **Total** | **1.639** |

Validasi mencakup decoding piksel, format TIFF satu frame, tipe uint8, mode grayscale/RGB, ukuran UCID, jumlah file dan nama serta checksum POSIX resmi USC-SIPI. Citra tidak di-resize, di-reencode, atau dihapus berdasarkan duplikasi. Rotasi, mosaik tekstur, frame sekuens, citra aerial 2250×2250, dan baris nol dari hasil pemindaian asli dipertahankan. Sebagian sampel berkaitan satu sama lain; jangan menganggap semuanya independen secara statistik. SHA256 UCID adalah fingerprint lokal, bukan bukti autentisitas dari penerbit.

**Jangan lanjut ke benchmark sebelum validasi dataset menunjukkan PASS.**

## 4. Uji awal (extended pilot)

Disarankan sebelum menjalankan eksperimen penuh. Pilot menggunakan citra representatif dari setiap kombinasi mode dan ukuran, tetapi dataset lengkap harus sudah tersedia.

```bash
python scripts/run_dataset_benchmark_parallel.py --phase extended_pilot --method all --dataset all --chunk-size 20 --workers 1
```

Periksa apakah setiap kombinasi metode dan dataset mencapai `COMPLETE`. Hasil tersimpan di `results/extended_pilot/`.

## 5. Jalankan full benchmark

Untuk eksperimen kedua metode, kedua dataset, RSA dan ECC:

```bash
python scripts/run_dataset_benchmark_parallel.py --phase full --method all --dataset all --chunk-size 20 --workers 4
```

Gunakan 1 atau 2 worker apabila RAM terbatas. Contoh:

```bash
python scripts/run_dataset_benchmark_parallel.py --phase full --method all --dataset all --chunk-size 20 --workers 2
```

Untuk pengujian terisolasi dari worker benchmark lainnya, gunakan `--workers 1` pada eksperimen baru. Waktu pada mode multi-worker bukan latency terisolasi. Untuk perbandingan performa yang adil, gunakan konfigurasi worker, versi paket, dan kondisi perangkat yang konsisten.

Pilihan menjalankan satu kombinasi saja, misalnya Method 2 pada UCID:

```bash
python scripts/run_dataset_benchmark_parallel.py --phase full --method method_2 --dataset ucid --chunk-size 20 --workers 4
```

Arti parameter:

| Parameter | Pilihan |
|---|---|
| `--phase` | `extended_pilot`, `full` |
| `--method` | `method_1`, `method_2`, `all` |
| `--dataset` | `usc_sipi`, `ucid`, `all` |
| `--chunk-size` | Jumlah citra per batch (default 20) |
| `--workers` | Jumlah subprocess engine yang dapat berjalan bersamaan (default 1) |

Runner menjalankan RSA dan ECC serta menyimpan citra terenkripsi dan terdekripsi secara otomatis. Jalankan hanya satu runner per phase.

### Menyimpan log (opsional)

```bash
mkdir -p logs
set -o pipefail
python -u scripts/run_dataset_benchmark_parallel.py --phase full --method all --dataset all --chunk-size 20 --workers 4 2>&1 | tee -a logs/full_benchmark.log
```

Di Windows, biarkan Ubuntu WSL berjalan dan hindari sleep/shutdown selama eksperimen. Jika dihentikan, gunakan mekanisme resume di bawah.

### Resume setelah terputus

Aktifkan kembali virtual environment di root repository dan ulangi perintah dengan konfigurasi yang sama. Batch yang memiliki hasil lengkap dan penanda `done.json` akan diperiksa dan dilewati. Batch yang belum selesai dapat dijalankan ulang; runner menyimpan direktori hasil parsial sebagai cadangan.

Jangan mengubah source code, commit Git, dataset atau ukuran chunk di tengah eksperimen. Runner membandingkan `plan.json` dengan konfigurasi saat ini. Jika muncul `existing plan differs`, simpan atau pindahkan hasil lama ke lokasi cadangan sebelum memulai eksperimen baru. Jangan mencampur hasil dengan jumlah worker berbeda untuk analisis waktu yang terkontrol.

Runner memerlukan checkout Git yang bersih dari perubahan tracked. Karena engine disertakan sebagai folder biasa, Git menggunakan commit repository benchmark sebagai identitas checkout; `metadata/engine_versions.txt` mencatat informasi asal engine sebelum penggabungan (jika tersedia). Gunakan `git status --short` sebelum eksperimen. Jangan menjalankan dengan source dari tombol Download ZIP GitHub tanpa metadata Git.

## 6. Hasil dan cara membaca output

Ekspektasi jumlah baris full benchmark:

| Metode | Dataset | RSA | ECC | Total |
|---|---|---:|---:|---:|
| Method 1 | USC-SIPI | 301 | 301 | 602 |
| Method 1 | UCID | 1338 | 1338 | 2676 |
| Method 2 | USC-SIPI | 301 | 301 | 602 |
| Method 2 | UCID | 1338 | 1338 | 2676 |
| **Total** | | **3278** | **3278** | **6556** |

File utama:

```text
results/full/
├── method_1/
│   ├── usc_sipi/per_image_all.csv
│   └── ucid/per_image_all.csv
└── method_2/
    ├── usc_sipi/per_image_all.csv
    └── ucid/per_image_all.csv
```

Pada masing-masing kombinasi, `plan.json` menyimpan identitas eksperimen dan setiap folder `chunk_XXXX/` berisi metrik, citra hasil, log worker, konfigurasi eksekusi serta penanda penyelesaian. `per_image_all.csv` diperbarui setelah batch tervalidasi.

Metrik mencakup karakteristik statistik ciphertext (entropy, korelasi piksel, NPCR, UACI), kualitas rekonstruksi (MSE, PSNR, SSIM, exact match), dan waktu komputasi. Untuk citra 8-bit, entropy mendekati 8, NPCR mendekati 99,6094% dan UACI mendekati 33,4635% adalah acuan ideal statistik; angka tersebut bukan bukti keamanan kriptografis. Rekonstruksi piksel identik ditandai `exact_match=true`, MSE 0, SSIM 1, dan PSNR tak hingga.

Periksa jumlah baris CSV tanpa menghitung header:

```bash
python - <<'PY'
import csv
from pathlib import Path
for method in ('method_1', 'method_2'):
    for dataset, expected in (('usc_sipi', 602), ('ucid', 2676)):
        p = Path('results/full') / method / dataset / 'per_image_all.csv'
        if not p.exists():
            print(method, dataset, 'MISSING')
            continue
        with p.open(newline='', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
        exact = sum(r.get('exact_match', '').lower() == 'true' for r in rows)
        print(method, dataset, f'{len(rows)}/{expected}', f'exact={exact}',
              'PASS' if len(rows) == exact == expected else 'CHECK')
PY
```

### Membuka hasil di Windows

Dari root repository di Ubuntu WSL:

```bash
explorer.exe .
```

Windows File Explorer akan membuka folder repository. Buka `results/full/` untuk menyalin CSV ke folder Windows atau membukanya dengan Excel. Untuk menyerahkan hasil penelitian, prioritaskan CSV dan metadata eksperimen; tidak perlu mengirim seluruh citra hasil yang berukuran besar.

## 7. Struktur repository

```text
chaos-image-encryption-benchmark/
├── engines/
│   ├── method_1/              # implementasi Hénon
│   └── method_2/              # implementasi 2DLMUTF
├── scripts/
│   ├── datasets.py            # acquisition dan validasi
│   ├── run_dataset_benchmark.py
│   └── run_dataset_benchmark_parallel.py
├── metadata/                  # versi engine dan metadata dataset
├── requirements.txt
├── requirements-lock.txt
└── README.md
```

`datasets/`, `downloads/`, `results/`, `logs/`, dan `.venv/` dibuat atau diisi secara lokal dan tidak perlu dipublikasikan. Metadata yang dihasilkan saat akuisisi mencakup `sources.json`, `dataset_manifest.csv`, serta `validation_report.json`.

## 8. Troubleshooting

| Masalah | Solusi |
|---|---|
| `No module named 'fcntl'` | Gunakan Python di Ubuntu WSL, bukan Python native Windows. |
| `cksum` tidak ditemukan | Instal `coreutils` di Ubuntu. |
| `No module named ...` | Aktifkan `.venv` lalu instal dependency root dan kedua engine. |
| `Free disk below 10 GiB` | Tambah ruang kosong; jangan hapus hasil yang masih diperlukan. |
| `tracked source modifications` | Periksa `git status`; gunakan checkout bersih atau commit perubahan yang disengaja sebelum eksperimen baru. |
| `existing plan differs` | Pertahankan hasil lama, lalu mulai phase baru setelah memindahkan folder hasil yang konflik. |
| `Another upgraded runner is active` | Pastikan runner lama sudah berhenti; jangan menjalankan dua runner pada phase yang sama. |
| UCID tidak lengkap | Gunakan arsip TIFF yang lengkap dan ulangi validasi. |
| RAM terbatas | Mulai dengan `--workers 1` pada eksperimen baru. |

## 9. Reproduksibilitas dan sumber

Eksperimen referensi dijalankan pada MacBook Pro Apple M2, RAM 8 GB, SSD 256 GB, macOS dan Python 3.12, dengan 4 worker dan chunk size 20. Hasil waktu di perangkat Windows/WSL dapat berbeda. Catat OS, CPU, RAM, versi Python, dependency, commit Git, sumber dataset, worker dan chunk size pada setiap pengulangan.

Sumber dataset:

- [USC-SIPI Image Database](https://sipi.usc.edu/database/)
- [USC-SIPI official checksums](https://sipi.usc.edu/database/checksums.php)
- [UCID dataset catalog](https://qualinet.github.io/databases/image/uncompressed_colour_image_database_ucid/)
- [UCID dataset reference (DOI)](https://doi.org/10.1117/12.525375)
- [UCID catalog mirror listing](https://service.tib.eu/ldmservice/dataset/ucid)
- [Third-party UCID GitHub mirror](https://github.com/girfa/ColorImageDatasets)

Mirror UCID tidak diautentikasi secara independen. Simpan commit mirror atau hash arsip di metadata. Periksa ketentuan hak cipta sebelum mendistribusikan citra asli atau turunannya; jangan mengunggah private key, dataset, atau keluaran eksperimen secara tidak sengaja.

Panduan Windows di atas disesuaikan dengan dependensi POSIX pada source code repository. Pengujian referensi dilakukan di macOS, bukan Windows/WSL; lakukan extended pilot pada perangkat baru sebelum menjalankan benchmark penuh.
