#!/usr/bin/env python3
"""Convert the official Faroe DTM GeoTIFF into Godot terrain tiles."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import numpy as np
    import rasterio
    from rasterio.enums import Resampling
except ImportError as exc:  # pragma: no cover - exercised by command line users.
    print(
        "Missing terrain dependencies. Install rasterio and numpy first:\n"
        "  python3 -m pip install rasterio numpy",
        file=sys.stderr,
    )
    raise SystemExit(2) from exc


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = REPO_ROOT / "godot/assets/world/faroe/terrain/generated"
DEFAULT_SOURCE_DIR = REPO_ROOT / "data/world/faroe/raw"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate scale-accurate Godot terrain tiles from a Faroe DTM GeoTIFF."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="Path to the official DTM GeoTIFF. Defaults to the first .tif/.tiff in data/world/faroe/raw/.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Directory for terrain_manifest.json and tile JSON files.",
    )
    parser.add_argument(
        "--sample-spacing",
        type=float,
        default=50.0,
        help="Target spacing between generated vertices in meters.",
    )
    parser.add_argument(
        "--tile-samples",
        type=int,
        default=65,
        help="Samples per tile edge, including shared border samples.",
    )
    parser.add_argument(
        "--max-tiles",
        type=int,
        default=0,
        help="Optional cap for quick smoke tests. 0 writes all non-empty tiles.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Read the raster and print the planned tile set without writing files.",
    )
    return parser.parse_args()


def find_default_source() -> Path:
    candidates = sorted(DEFAULT_SOURCE_DIR.glob("*.tif")) + sorted(DEFAULT_SOURCE_DIR.glob("*.tiff"))
    if not candidates:
        raise FileNotFoundError(
            f"No GeoTIFF found in {DEFAULT_SOURCE_DIR}. Download the 10 m DTM from "
            "https://www.foroyakort.fo/tak-datur-nidur/dtm-og-dsm-haeddarmodell "
            "and pass it with --source."
        )
    return candidates[0]


def compact_float(value: float | None) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), 2)


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")


def projected_center(bounds) -> tuple[float, float]:
    return ((bounds.left + bounds.right) * 0.5, (bounds.bottom + bounds.top) * 0.5)


def pixel_center(transform, row: int, col: int) -> tuple[float, float]:
    x, y = transform * (col + 0.5, row + 0.5)
    return float(x), float(y)


def tile_ranges(sample_rows: int, sample_cols: int, tile_samples: int):
    stride = tile_samples - 1
    for row_start in range(0, sample_rows - 1, stride):
        row_end = min(row_start + tile_samples, sample_rows)
        if row_end - row_start < 2:
            continue
        for col_start in range(0, sample_cols - 1, stride):
            col_end = min(col_start + tile_samples, sample_cols)
            if col_end - col_start < 2:
                continue
            yield row_start, row_end, col_start, col_end


def generate_tiles(args: argparse.Namespace) -> int:
    source = args.source or find_default_source()
    source = source.resolve()

    if not source.exists():
        raise FileNotFoundError(f"Terrain source does not exist: {source}")
    if args.sample_spacing <= 0:
        raise ValueError("--sample-spacing must be greater than zero.")
    if args.tile_samples < 3:
        raise ValueError("--tile-samples must be at least 3.")

    with rasterio.open(source) as dataset:
        if dataset.transform.b == 0.0 and dataset.transform.d == 0.0:
            source_pixel_x = abs(float(dataset.transform.a))
            source_pixel_y = abs(float(dataset.transform.e))
        else:
            raise ValueError("Rotated rasters are not supported yet.")

        stride_x = max(1, round(args.sample_spacing / source_pixel_x))
        stride_y = max(1, round(args.sample_spacing / source_pixel_y))
        sample_cols = max(2, math.ceil(dataset.width / stride_x))
        sample_rows = max(2, math.ceil(dataset.height / stride_y))
        actual_spacing_x = source_pixel_x * stride_x
        actual_spacing_y = source_pixel_y * stride_y

        sampled = dataset.read(
            1,
            out_shape=(sample_rows, sample_cols),
            masked=True,
            resampling=Resampling.bilinear,
        ).astype("float32")
        heights = sampled.filled(np.nan)
        sampled_transform = dataset.transform * dataset.transform.scale(
            dataset.width / sample_cols,
            dataset.height / sample_rows,
        )
        center_easting, center_northing = projected_center(dataset.bounds)
        valid_mask = np.isfinite(heights)

        manifest_tiles: list[dict] = []
        tile_dir = args.output / "tiles"
        written = 0
        total_candidates = 0

        for row_start, row_end, col_start, col_end in tile_ranges(
            sample_rows, sample_cols, args.tile_samples
        ):
            tile_values = heights[row_start:row_end, col_start:col_end]
            tile_valid = np.isfinite(tile_values)
            valid_samples = int(tile_valid.sum())
            if valid_samples == 0:
                continue

            total_candidates += 1
            tile_id = f"tile_r{row_start:05d}_c{col_start:05d}"
            tile_path = tile_dir / f"{tile_id}.json"
            origin_easting, origin_northing = pixel_center(sampled_transform, row_start, col_start)
            end_easting, end_northing = pixel_center(sampled_transform, row_end - 1, col_end - 1)

            tile_meta = {
                "id": tile_id,
                "path": f"tiles/{tile_id}.json",
                "row_start": row_start,
                "col_start": col_start,
                "grid_width": int(col_end - col_start),
                "grid_depth": int(row_end - row_start),
                "valid_samples": valid_samples,
                "min_elevation": compact_float(float(np.nanmin(tile_values))),
                "max_elevation": compact_float(float(np.nanmax(tile_values))),
                "local_bounds": {
                    "min_x": compact_float(min(origin_easting, end_easting) - center_easting),
                    "max_x": compact_float(max(origin_easting, end_easting) - center_easting),
                    "min_z": compact_float(min(origin_northing, end_northing) - center_northing),
                    "max_z": compact_float(max(origin_northing, end_northing) - center_northing),
                },
            }
            manifest_tiles.append(tile_meta)

            if args.dry_run:
                continue
            if args.max_tiles and written >= args.max_tiles:
                continue

            flat_heights = [compact_float(value) for value in tile_values.reshape(-1)]
            tile_payload = {
                "id": tile_id,
                "grid_width": int(col_end - col_start),
                "grid_depth": int(row_end - row_start),
                "origin": {
                    "x": compact_float(origin_easting - center_easting),
                    "z": compact_float(origin_northing - center_northing),
                },
                "step": {
                    "x": compact_float(float(sampled_transform.a)),
                    "z": compact_float(float(sampled_transform.e)),
                },
                "heights": flat_heights,
            }
            write_json(tile_path, tile_payload)
            written += 1

        valid_values = heights[valid_mask]
        manifest = {
            "version": 1,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": {
                "path": str(source),
                "name": source.name,
                "crs": str(dataset.crs) if dataset.crs else None,
                "width": dataset.width,
                "height": dataset.height,
                "bounds": {
                    "left": compact_float(float(dataset.bounds.left)),
                    "bottom": compact_float(float(dataset.bounds.bottom)),
                    "right": compact_float(float(dataset.bounds.right)),
                    "top": compact_float(float(dataset.bounds.top)),
                },
                "pixel_size": {
                    "x": compact_float(source_pixel_x),
                    "y": compact_float(source_pixel_y),
                },
                "nodata": compact_float(dataset.nodata),
            },
            "scale": {
                "godot_units": "meters",
                "easting_axis": "x",
                "elevation_axis": "y",
                "northing_axis": "z",
                "center_easting": compact_float(center_easting),
                "center_northing": compact_float(center_northing),
            },
            "sampling": {
                "requested_spacing": compact_float(args.sample_spacing),
                "actual_spacing_x": compact_float(actual_spacing_x),
                "actual_spacing_z": compact_float(actual_spacing_y),
                "stride_x": stride_x,
                "stride_y": stride_y,
                "sample_cols": sample_cols,
                "sample_rows": sample_rows,
                "tile_samples": args.tile_samples,
            },
            "elevation": {
                "min": compact_float(float(np.nanmin(valid_values))),
                "max": compact_float(float(np.nanmax(valid_values))),
            },
            "attribution": (
                "Data from the Faroese Environment Agency, Umhvorvisstovan: "
                "DTM haeddarmodell."
            ),
            "tiles": manifest_tiles if not args.max_tiles else manifest_tiles[: args.max_tiles],
        }

        if args.dry_run:
            print(
                json.dumps(
                    {
                        "source": manifest["source"],
                        "sampling": manifest["sampling"],
                        "elevation": manifest["elevation"],
                        "non_empty_tiles": total_candidates,
                    },
                    indent=2,
                )
            )
            return 0

        args.output.mkdir(parents=True, exist_ok=True)
        write_json(args.output / "terrain_manifest.json", manifest)
        print(
            f"Wrote {written} terrain tiles to {args.output} "
            f"({sample_cols} x {sample_rows} samples, {total_candidates} non-empty tiles)."
        )
        return 0


def main() -> int:
    try:
        return generate_tiles(parse_args())
    except Exception as exc:
        print(f"Terrain generation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
