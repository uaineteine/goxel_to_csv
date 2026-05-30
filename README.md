# goxel_to_csv

Small CLI to convert Goxel export `.txt` files (lines `X Y Z RRGGBB`) into
CSV and (optionally) Parquet using `polars`.

**Quick Start**

- Install dependencies:

```powershell
pip install -r requirements.txt
```

- Run conversion (examples):

```powershell
# basic
python goxel_to_csv.py src_goxel/test_1.txt

# request parquet as well
python goxel_to_csv.py src_goxel/test_1.txt --parquet

# Typer subcommand form (equivalent):
python goxel_to_csv.py convert src_goxel/test_1.txt
```

**Behavior & Outputs**

- Drops any comment lines starting with `#`.
- Parses voxel lines of the form `X Y Z RRGGBB` and preserves the original
  `RRGGBB` hex code.
- Assigns each unique color a `type` id (1-based, assigned in first-seen
  order) and writes a `group_number` column (same as `type`).
- Writes outputs under `out_goxel/<basename>/` (one directory per source file).
  - CSV: `<basename>_gox_converted.csv`
  - Optional Parquet: `<basename>_gox_converted.parquet` (ZSTD by default)
  - `conversion_log.txt` (optional — controlled by a global flag)
  - `manifest.json` (always written; structured summary)

- Existing files are never overwritten: the tool appends `_v2`, `_v3`, ...
  to avoid clobbering earlier outputs.

**Conversion Log (`conversion_log.txt`)**

When enabled, the conversion log contains plain-text key/value entries:

- `source` — source path
- `source_sha256` — `sha256:<hex>` checksum of the input
- `source_size_kb` — input file size in kilobytes (rounded)
- `conversion_time` — ISO 8601 timestamp with timezone
- `goxel_version` — extracted from source header (if present)
- `program_version` — app version baked into the tool
- `num_groups` — number of unique color groups
- `num_blocks` — number of voxel lines parsed
- `output_csv` and `output_csv_sha256`
- `output_parquet` and `output_parquet_sha256` (if parquet produced)

Example `conversion_log.txt` snippet:

```
source: src_goxel/test_1.txt
source_sha256: sha256:abcd1234...
source_size_kb: 12.34
conversion_time: 2026-05-31T12:34:56+01:00
goxel_version: 0.15.1
program_version: 0.1.0
num_groups: 3
num_blocks: 200
output_csv: out_goxel/test_1/test_1_gox_converted.csv
output_csv_sha256: sha256:deadbeef...
```

**Manifest (`manifest.json`)**

`manifest.json` is a machine-friendly JSON mirror of important fields; keys
include `source`, `source_sha256`, `source_size_kb`, `conversion_time`,
`goxel_version`, `program_version`, `num_groups`, `num_blocks`, and the
output paths and checksums.

**Configuration (in-script globals)**

- `PROGRAM_VERSION` — app version embedded in outputs.
- `GLOBAL_SAVE_AS_PARQUET` — default: `False`.
- `GLOBAL_PARQUET_COMPRESSION` — default: `"zstd"`.
- `GLOBAL_WRITE_CONVERSION_LOG` — default: `True`. Set `False` to skip
  creating `conversion_log.txt` (manifest still written).
- `MAX_INPUT_BYTES` — default: `100 * 1024 * 1024` (100MB). Inputs larger
  than this are refused with a warning; edit the value in the script to
  change behavior.

These globals are at the top of `goxel_to_csv.py` for easy editing.

**Notes & Safety**

- The tool refuses to process inputs larger than 100MB by default to avoid
  accidentally committing huge files to Git or consuming excessive resources.
- If you need to process larger files, either split the input or edit
  `MAX_INPUT_BYTES` in the script.

**License & Support**

This is a small utility script — modify and use as you need. If you want
enhancements (CLI flags, different manifest fields, or CI integration), tell me which and I’ll add them.

