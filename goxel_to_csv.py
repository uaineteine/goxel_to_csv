#!/usr/bin/env python3
"""goxel_to_csv: simple CLI to convert Goxel .txt to CSV/Parquet using polars.

Behavior:
- Drops comment lines starting with '#'.
- Parses lines with `X Y Z RRGGBB` and keeps the original `RRGGBB` column.
- Maps each unique hex color (in first-seen order) to a numeric `type` and
  also writes `group_number` (same as the type id, 1-based order).
- Writes CSV to `out_goxel/[basename]_gox_converted.csv` and optionally
  writes a parquet (zstd) when configured.

Global configuration at top controls parquet output and compression.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, List

import polars as pl
import hashlib

# Global output configuration
GLOBAL_SAVE_AS_PARQUET = False
GLOBAL_PARQUET_COMPRESSION = "zstd"


def ensure_unique_path(path: Path) -> Path:
    """If path exists, append _v2, _v3, ... until unique."""
    if not path.exists():
        return path
    parent = path.parent
    stem = path.stem
    suffix = path.suffix
    i = 2
    while True:
        candidate = parent / f"{stem}_v{i}{suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def read_goxel_txt(path: Path) -> pl.DataFrame:
    print(f"[read] Reading input: {path}")
    rows: List[Dict[str, str]] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            if s.startswith("#"):
                # drop comment lines (the '3 line comments' and any others)
                continue
            parts = s.split()
            if len(parts) < 4:
                # skip malformed lines
                continue
            x, y, z, hexcol = parts[0], parts[1], parts[2], parts[3]
            rows.append({"x": int(x), "y": int(y), "z": int(z), "RRGGBB": hexcol.lower()})
    df = pl.DataFrame(rows)
    return df


def map_types(df: pl.DataFrame) -> tuple[pl.DataFrame, Dict[str, int]]:
    print("[mapping] Mapping unique hex colors to `type` ids (first-seen order)")
    hex_list = df.get_column("RRGGBB").to_list()
    mapping: Dict[str, int] = {}
    next_id = 1
    type_ids: List[int] = []
    for h in hex_list:
        if h not in mapping:
            mapping[h] = next_id
            next_id += 1
        type_ids.append(mapping[h])

    # attach columns
    df = df.with_columns([
        pl.Series("type", type_ids).cast(pl.Int64),
        pl.Series("group_number", type_ids).cast(pl.Int64),
    ])
    print(f"[mapping] Found {len(mapping)} unique colors")
    return df, mapping


def _sha256_of_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def save_outputs(df: pl.DataFrame, input_path: Path, mapping: Dict[str, int], save_parquet: bool | None = None) -> None:
    base = input_path.stem
    base_out_dir = input_path.parent.parent / "out_goxel" / base
    base_out_dir.mkdir(parents=True, exist_ok=True)

    # CSV
    csv_name = f"{base}_gox_converted.csv"
    csv_path = ensure_unique_path(base_out_dir / csv_name)
    print(f"[save] Writing CSV to {csv_path}")
    df.write_csv(csv_path)

    results = {
        "csv_path": csv_path,
        "csv_sha256": _sha256_of_file(csv_path),
        "num_groups": len(mapping),
        "num_blocks": df.height,
    }

    # Parquet
    should_parquet = GLOBAL_SAVE_AS_PARQUET if save_parquet is None else save_parquet
    if should_parquet:
        pq_name = f"{base}_gox_converted.parquet"
        pq_path = ensure_unique_path(base_out_dir / pq_name)
        print(f"[save] Writing Parquet (compression={GLOBAL_PARQUET_COMPRESSION}) to {pq_path}")
        df.write_parquet(pq_path, compression=GLOBAL_PARQUET_COMPRESSION)
        results["parquet_path"] = pq_path
        results["parquet_sha256"] = _sha256_of_file(pq_path)

    # compute source sha256
    print("[save] Computing source checksum")
    src_sha = _sha256_of_file(input_path)
    results["source_path"] = input_path
    results["source_sha256"] = src_sha

    # conversion log
    log_path = ensure_unique_path(base_out_dir / "conversion_log.txt")
    print(f"[save] Writing conversion log to {log_path}")
    with log_path.open("w", encoding="utf-8") as lf:
        lf.write(f"source: {input_path}\n")
        lf.write(f"source_sha256: sha256:{src_sha}\n")
        lf.write(f"num_groups: {results['num_groups']}\n")
        lf.write(f"num_blocks: {results['num_blocks']}\n")
        lf.write(f"output_csv: {results['csv_path']}\n")
        lf.write(f"output_csv_sha256: sha256:{results['csv_sha256']}\n")
        if "parquet_path" in results:
            lf.write(f"output_parquet: {results['parquet_path']}\n")
            lf.write(f"output_parquet_sha256: sha256:{results['parquet_sha256']}\n")



def build_cli() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Convert Goxel .txt to CSV (and optionally Parquet)")
    p.add_argument("input", help="Path to the .txt Goxel file to convert")
    p.add_argument("--parquet", action="store_true", help="Also write a parquet output")
    p.add_argument("--no-parquet", action="store_true", help="Do not write parquet even if globally enabled")
    return p


def main(argv: List[str] | None = None) -> int:
    parser = build_cli()
    args = parser.parse_args(argv)
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Input not found: {input_path}")
        return 2

    # Signpost steps
    print("Step 1/4: Read input")
    df = read_goxel_txt(input_path)

    print("Step 2/4: Map hex to types")
    df, mapping = map_types(df)

    print("Step 3/4: Grouping finished (group_number column added)")

    print("Step 4/4: Saving outputs and writing conversion log")
    save_parquet = None
    if args.parquet:
        save_parquet = True
    if args.no_parquet:
        save_parquet = False

    save_outputs(df, input_path, mapping=mapping, save_parquet=save_parquet)
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
