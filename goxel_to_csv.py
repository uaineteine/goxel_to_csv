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

from pathlib import Path
from typing import Dict, List, Optional

import polars as pl
import hashlib
import json
from datetime import datetime
import typer

# Global output configuration
GLOBAL_SAVE_AS_PARQUET = False
GLOBAL_PARQUET_COMPRESSION = "zstd"
# Program version
PROGRAM_VERSION = "0.1.0"
# Safety limit: refuse to process inputs larger than this (bytes)
MAX_INPUT_BYTES = 100 * 1024 * 1024  # 100 MB
 # Control whether to write conversion_log.txt
GLOBAL_WRITE_CONVERSION_LOG = True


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


def read_goxel_txt(path: Path) -> tuple[pl.DataFrame, Optional[str]]:
    print(f"[read] Reading input: {path}")
    rows: List[Dict[str, str]] = []
    version: Optional[str] = None
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            if s.startswith("#"):
                # try to extract Goxel version from comment, e.g. '# Goxel 0.15.1'
                if version is None:
                    txt = s.lstrip("#").strip()
                    parts = txt.split()
                    if parts and parts[0].lower() == "goxel" and len(parts) > 1:
                        version = parts[1]
                # drop comment lines
                continue
            parts = s.split()
            if len(parts) < 4:
                # skip malformed lines
                continue
            x, y, z, hexcol = parts[0], parts[1], parts[2], parts[3]
            rows.append({"x": int(x), "y": int(y), "z": int(z), "RRGGBB": hexcol.lower()})
    df = pl.DataFrame(rows)
    return df, version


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

    # source file size in KB
    src_size_kb = round(input_path.stat().st_size / 1024, 2)
    results["source_size_kb"] = src_size_kb

    # conversion time with timezone
    conv_time = datetime.now().astimezone().isoformat()
    results["conversion_time"] = conv_time

    # try to extract goxel version from source header
    goxel_version = None
    with input_path.open("r", encoding="utf-8") as fh:
        for _ in range(10):
            line = fh.readline()
            if not line:
                break
            s = line.strip()
            if s.startswith("#"):
                txt = s.lstrip("#").strip()
                parts = txt.split()
                if parts and parts[0].lower() == "goxel" and len(parts) > 1:
                    goxel_version = parts[1]
                    break
    results["goxel_version"] = goxel_version

    # conversion log (optional)
    if GLOBAL_WRITE_CONVERSION_LOG:
        log_path = ensure_unique_path(base_out_dir / "conversion_log.txt")
        print(f"[save] Writing conversion log to {log_path}")
        with log_path.open("w", encoding="utf-8") as lf:
            lf.write(f"source: {input_path}\n")
            lf.write(f"source_sha256: sha256:{src_sha}\n")
            lf.write(f"source_size_kb: {src_size_kb}\n")
            lf.write(f"conversion_time: {conv_time}\n")
            lf.write(f"goxel_version: {goxel_version}\n")
            lf.write(f"program_version: {PROGRAM_VERSION}\n")
            lf.write(f"num_groups: {results['num_groups']}\n")
            lf.write(f"num_blocks: {results['num_blocks']}\n")
            lf.write(f"output_csv: {results['csv_path']}\n")
            lf.write(f"output_csv_sha256: sha256:{results['csv_sha256']}\n")
            if "parquet_path" in results:
                lf.write(f"output_parquet: {results['parquet_path']}\n")
                lf.write(f"output_parquet_sha256: sha256:{results['parquet_sha256']}\n")
    else:
        print("[save] GLOBAL_WRITE_CONVERSION_LOG is False; skipping conversion_log.txt")

    # manifest (json)
    manifest = {
        "source": str(input_path),
        "source_sha256": f"sha256:{src_sha}",
        "source_size_kb": src_size_kb,
        "conversion_time": conv_time,
        "goxel_version": goxel_version,
        "program_version": PROGRAM_VERSION,
        "num_groups": results["num_groups"],
        "num_blocks": results["num_blocks"],
        "output_csv": str(results["csv_path"]),
        "output_csv_sha256": f"sha256:{results["csv_sha256"]}",
    }
    if "parquet_path" in results:
        manifest["output_parquet"] = str(results["parquet_path"])
        manifest["output_parquet_sha256"] = f"sha256:{results["parquet_sha256"]}"

    manifest_path = ensure_unique_path(base_out_dir / "manifest.json")
    with manifest_path.open("w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2)



app = typer.Typer(help="Convert Goxel .txt to CSV (and optionally Parquet)")


@app.command()
def convert(
    input: Path = typer.Argument(..., help="Path to the .txt Goxel file to convert"),
    parquet: bool = typer.Option(False, "--parquet", help="Also write a parquet output"),
    no_parquet: bool = typer.Option(False, "--no-parquet", help="Do not write parquet even if globally enabled"),
):
    """Convert a Goxel .txt file to CSV (and optionally Parquet).
    """
    input_path = input
    if not input_path.exists():
        typer.echo(f"Input not found: {input_path}")
        raise typer.Exit(code=2)

    # Program signage
    typer.echo(f"goxel_to_csv program version {PROGRAM_VERSION}")

    # Size safety check before doing any heavy work or touching git
    try:
        sz = input_path.stat().st_size
    except Exception:
        sz = 0
    if sz > MAX_INPUT_BYTES:
        typer.secho(
            f"WARNING: Input file is larger than 100MB ({round(sz/1024/1024,2)} MB). Aborting to avoid large processing.",
            fg=typer.colors.YELLOW,
        )
        typer.secho("If you really want to process this file, split it or change MAX_INPUT_BYTES in the script.", fg=typer.colors.YELLOW)
        raise typer.Exit(code=3)

    # Signpost steps
    typer.echo("Step 1/4: Read input")
    df, _version = read_goxel_txt(input_path)

    typer.echo("Step 2/4: Map hex to types")
    df, mapping = map_types(df)

    typer.echo("Step 3/4: Grouping finished (group_number column added)")

    typer.echo("Step 4/4: Saving outputs and writing conversion log")
    save_parquet = None
    if parquet:
        save_parquet = True
    if no_parquet:
        save_parquet = False

    save_outputs(df, input_path, mapping=mapping, save_parquet=save_parquet)
    typer.echo("Done.")


if __name__ == "__main__":
    app()
