# Chaos Image Encryption Benchmark — Milestone 1

Dataset acquisition and validation for Method 1 and Method 2. This package does not modify or include the prior encryption engines. Run in a new directory on Ubuntu, preferably with Python 3.10–3.12.

## Setup

```bash
sudo apt update
sudo apt install -y python3-venv curl git unzip
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Download and validate

```bash
python scripts/datasets.py acquire --dataset usc_sipi
python scripts/datasets.py validate --dataset usc_sipi
python scripts/datasets.py acquire --dataset ucid
python scripts/datasets.py validate --dataset all
```

The UCID default is a third-party GitHub mirror claiming 1,338 original images. Its exact content and availability must be checked on the VM; this package has not downloaded real datasets. A sparse checkout avoids downloading unrelated directories. If it fails, obtain the original TIFF archive from the dataset catalog or a trusted mirror, then use:

```bash
python scripts/datasets.py acquire --dataset ucid --ucid-source /path/to/ucid.zip
# alternatively a .tar.gz or directory of TIFFs
python scripts/datasets.py validate --dataset all
```

UCID references: https://qualinet.github.io/databases/image/uncompressed_colour_image_database_ucid/ ; https://service.tib.eu/ldmservice/dataset/ucid ; https://github.com/girfa/ColorImageDatasets ; https://doi.org/10.1117/12.525375 . The mirror is not independently authenticated; record the exact source and commit in the final research report. Do not substitute PNG/JPEG files or incomplete copies without documenting a revised protocol.

## Expected dataset

| Dataset/category | TIFF count |
|---|---:|
| USC-SIPI misc | 39 |
| USC-SIPI textures (unrotated) | 64 |
| USC-SIPI rotate | 91 |
| USC-SIPI aerials | 38 |
| USC-SIPI sequences | 69 |
| UCID v2 | 1338 |
| Total | 1639 |

USC-SIPI counts follow the current official checksum list at https://sipi.usc.edu/database/checksums.php rather than older catalog totals. USC-SIPI official source: https://sipi.usc.edu/database/ . Includes 2250x2250 aerial image and rotated textures, which are counted separately. Texture mosaics and sequence frames remain included; these are not independent samples. No resizing, re-encoding, conversion to RGB, or automatic deduplication is performed. Some official textures contain zero-filled rows due to original scanning; these are preserved. If official inventory changes, review the new list before changing expected counts.

## Output

- `datasets/usc_sipi/{misc,textures,rotate,aerials,sequences}/`: original TIFF files.
- `datasets/ucid/`: original UCID TIFF files.
- `downloads/`: cached archives, checksum page and optional mirror checkout.
- `metadata/sources.json`: source and archive SHA256 or Git commit.
- `metadata/dataset_manifest.csv`: one row per valid image with relative path, width, height, mode, dtype, file SHA256, pixel SHA256, official checksum status.
- `metadata/validation_report.json`: PASS/FAIL, counts, resolutions, duplicates and errors. Only start benchmarking when the report says PASS. A single-dataset validation produces suffixed files.

Validation includes full pixel decode, single-frame TIFF, uint8 grayscale/RGB, UCID expected image sizes, expected count and exact USC-SIPI filename and official POSIX cksum matches. A UCID SHA256 is a local fingerprint, not a publisher authenticity guarantee. Duplicate pixel groups are reported, never removed. A failed import leaves the destination untouched. If an archive is damaged, remove that specific cached file and retry. If a destination already exists but fails validation, move it aside first; the script never overwrites existing datasets.

## Storage and handoff

```bash
cat metadata/validation_report.json
du -sh datasets downloads
```

Reserve at least 15–20 GB free for the initial benchmark and additional space for robustness images if stored. Keep datasets and results outside Git. USC-SIPI states that many image copyrights are unknown; check dataset terms before exposing original or derived images on a public dashboard or redistributing via Drive. Use restricted access meanwhile.

Milestone 2 will integrate the previous encryption engines and measure pilot runtime. This package does not run encryption, modify old services, or deploy a dashboard.
