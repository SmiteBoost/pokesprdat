#!/usr/bin/env python3
"""Explore KDAT A/B placement against native capture dimension candidates.

The numeric KIDX-to-capture join is exploratory only. Dimensions are derived
from size-pair candidates, not all from byte-exact matches. Native A/B semantics
are signed destination offsets; this script only checks candidate bounds and
does not reproduce the full clipped blit or pixel blend. Use
pxg_native_blit_geometry.py for the native rectangle calculation.

Run from the repository root: py pxg_analyze_kdat_frame_offsets.py
"""
import argparse
import csv
import sys
from pathlib import Path

DEFAULT_GROUPS = "Saidas/pxg_kdat_frame_group_manifest_multi_20261222.csv"
DEFAULT_CANDIDATES = "Saidas/pxg_native_capture_candidate_locations_20261222.csv"
DEFAULT_OUTPUT = "Saidas/pxg_kdat_frame_xy_32_canvas_crosscheck_20261222.csv"
CELL_SIZE = 32

def read_csv(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))

def dimensions(value):
    result = []
    for part in (value or "").split(";"):
        try:
            width_text, height_text = part.lower().split("x", 1)
            width, height = int(width_text), int(height_text)
            if width > 0 and height > 0:
                result.append((width, height))
        except ValueError:
            continue
    return result

def entries(value):
    for part in (value or "").split(";"):
        try:
            sprite_text, xy_text = part.split(":", 1)
            a_text, b_text = xy_text.split(",", 1)
            yield int(sprite_text), int(a_text), int(b_text)
        except ValueError:
            continue

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--groups", default=DEFAULT_GROUPS)
    parser.add_argument("--candidates", default=DEFAULT_CANDIDATES)
    parser.add_argument("--out", default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    root = Path(args.root).resolve()
    groups = read_csv(root / args.groups)
    capture_rows = read_csv(root / args.candidates)
    captures = dict()
    for row in capture_rows:
        try:
            captures[int(row["native_sprite_id"])] = row
        except (KeyError, ValueError):
            continue

    fields = [
        "object_index", "marker_offset", "group_width", "group_height",
        "layers", "pattern_x", "pattern_y", "pattern_z", "animation_phases",
        "kidx_index", "field_a", "field_b", "native_capture_id_numeric_join",
        "capture_compressed_size", "capture_rgba_bytes", "candidate_dimensions",
        "dimension_candidate_count", "x_plus_width", "y_plus_height",
        "within_32_canvas", "touches_right_edge", "touches_bottom_edge", "status"
    ]
    output = []
    total_refs = 0
    overlap_refs = 0
    single_dimension_refs = 0
    within_refs = 0
    right_refs = 0
    bottom_refs = 0
    both_refs = 0
    for group in groups:
        for kidx, a, b in entries(group.get("sprite_entries", "")):
            total_refs += 1
            capture = captures.get(kidx)
            if capture is None:
                continue
            overlap_refs += 1
            dims = dimensions(capture.get("candidate_dimensions", ""))
            row = dict(
                object_index=group.get("object_index", ""),
                marker_offset=group.get("marker_offset", ""),
                group_width=group.get("width", ""),
                group_height=group.get("height", ""),
                layers=group.get("layers", ""),
                pattern_x=group.get("pattern_x", ""),
                pattern_y=group.get("pattern_y", ""),
                pattern_z=group.get("pattern_z", ""),
                animation_phases=group.get("animation_phases", ""),
                kidx_index=kidx,
                field_a=a,
                field_b=b,
                native_capture_id_numeric_join=kidx,
                capture_compressed_size=capture.get("compressed_size", ""),
                capture_rgba_bytes=capture.get("decoded_rgba_bytes", ""),
                candidate_dimensions=capture.get("candidate_dimensions", ""),
                dimension_candidate_count=len(dims),
                x_plus_width="",
                y_plus_height="",
                within_32_canvas="",
                touches_right_edge="",
                touches_bottom_edge="",
                status="AMBIGUOUS_DIMENSIONS" if len(dims) > 1 else "NO_DIMENSION_CANDIDATE"
            )
            if len(dims) == 1:
                single_dimension_refs += 1
                width, height = dims[0]
                x_end, y_end = a + width, b + height
                fits = x_end <= CELL_SIZE and y_end <= CELL_SIZE
                right, bottom = x_end == CELL_SIZE, y_end == CELL_SIZE
                row["x_plus_width"] = x_end
                row["y_plus_height"] = y_end
                row["within_32_canvas"] = fits
                row["touches_right_edge"] = right
                row["touches_bottom_edge"] = bottom
                row["status"] = "FITS_32X32_CANDIDATE" if fits else "OUTSIDE_32X32_CANDIDATE"
                within_refs += int(fits)
                right_refs += int(right)
                bottom_refs += int(bottom)
                both_refs += int(right and bottom)
            output.append(row)

    out_path = root / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output)

    print("Frame groups: %s" % len(groups))
    print("KIDX references: %s" % total_refs)
    print("Numeric overlap occurrences: %s" % overlap_refs)
    print("Single-dimension occurrences: %s" % single_dimension_refs)
    print("Candidates fitting 32x32: %s/%s" % (within_refs, single_dimension_refs))
    print("Right edge: %s; bottom edge: %s; both: %s" % (right_refs, bottom_refs, both_refs))
    print("CSV: %s" % out_path)
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("[ERROR] %s" % exc, file=sys.stderr)
        raise SystemExit(1)
