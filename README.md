# goxel_to_csv

Small CLI to convert Goxel export `.txt` files (lines `X Y Z RRGGBB`) to CSV
and optionally Parquet using `polars`.

Quick usage:

```
python goxel_to_csv.py src_goxel/test_1.txt
python goxel_to_csv.py src_goxel/test_1.txt --parquet
```

Outputs are written to `out_goxel/[basename]_gox_converted.csv` and
`out_goxel/[basename]_gox_converted.parquet`. Existing files are not
overwritten — a `_v2`, `_v3`, ... suffix is appended when needed.

Configuration:
- Edit `GLOBAL_SAVE_AS_PARQUET` and `GLOBAL_PARQUET_COMPRESSION` at the
  top of `goxel_to_csv.py` to change default parquet behavior.
