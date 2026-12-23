#!/usr/bin/env python3
# Locate native encrypted sprite buffers inside available PXG asset files.

import argparse
import csv
import hashlib
from pathlib import Path


def load_captures(root):
    captures = {}
    for path in sorted(root.rglob("*_before.bin")):
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if not data:
            continue

        sprite_id = path.name.removeprefix("sprite_").removesuffix("_before.bin")
        if not sprite_id.isdigit():
            continue
        sprite_id = int(sprite_id)

        digest = hashlib.sha256(data).hexdigest()
        captures.setdefault(digest, {
            "sprite_ids": [],
            "path": path,
            "data": data,
            "sha256": digest,
        })
        if sprite_id not in captures[digest]["sprite_ids"]:
            captures[digest]["sprite_ids"].append(sprite_id)

    return list(captures.values())


def load_mapping(root):
    path = root / "Saidas" / "pxg_kidx_all_shards_analysis" / "all_shards_mapping.csv"
    if not path.exists():
        return {}

    rows = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                index = int(row["kidx_index"])
            except (KeyError, ValueError):
                continue
            rows[index] = row
    return rows


def candidate_files(root):
    allowed = {".spr", ".kdat", ".kidx"}
    excluded_parts = {"pxg_sprite_source"}
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in allowed:
            continue
        if any(part.startswith("pxg_sprite_source") for part in path.parts):
            continue
        yield path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".", help="Project root")
    parser.add_argument("--out", default="Saidas/pxg_native_buffer_search.csv")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    captures = load_captures(root)
    mapping = load_mapping(root)

    print("Project:", root)
    print("Unique captured buffers:", len(captures))
    if not captures:
        raise SystemExit("Nenhum arquivo *_before.bin encontrado.")

    for capture in captures:
        print(
            "Capture IDs:", ",".join(map(str, capture["sprite_ids"])),
            "bytes:", len(capture["data"]),
            "sha256:", capture["sha256"],
        )

    files = list(candidate_files(root))
    print("Candidate asset files:", len(files))

    results = []
    for file_index, path in enumerate(files, 1):
        try:
            blob = path.read_bytes()
        except OSError as exc:
            print("[SKIP]", path, exc)
            continue

        file_hits = 0
        for capture in captures:
            offset = blob.find(capture["data"])
            if offset < 0:
                continue

            file_hits += 1
            for sprite_id in capture["sprite_ids"]:
                row = mapping.get(sprite_id, {})
                results.append({
                    "sprite_id": sprite_id,
                    "capture_bytes": len(capture["data"]),
                    "capture_sha256": capture["sha256"],
                    "capture_file": str(capture["path"].relative_to(root)),
                    "asset_file": str(path.relative_to(root)),
                    "match_offset": hex(offset),
                    "kidx_shard": row.get("shard", ""),
                    "kidx_offset": row.get("offset", ""),
                    "parent_ordinal": row.get("ordinal", ""),
                    "parent_header_offset": row.get("header_offset", ""),
                    "parent_payload_offset": row.get("payload_offset", ""),
                    "delta_payload": row.get("delta_payload", ""),
                    "parent_record_size": row.get("record_size", ""),
                    "parent_width": row.get("width", ""),
                    "parent_height": row.get("height", ""),
                })

        print(
            f"[{file_index}/{len(files)}] {path.relative_to(root)} "
            f"{len(blob)} bytes; matches={file_hits}"
        )

    output = root / args.out
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "sprite_id", "capture_bytes", "capture_sha256", "capture_file",
        "asset_file", "match_offset", "kidx_shard", "kidx_offset",
        "parent_ordinal", "parent_header_offset", "parent_payload_offset",
        "delta_payload", "parent_record_size", "parent_width", "parent_height",
    ]
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)

    print()
    print("Exact matches:", len(results))
    print("Report:", output)
    if not results:
        print(
            "Nenhum buffer nativo foi encontrado como sequencia contigua "
            "nos arquivos SPR/KDAT/KIDX disponiveis."
        )


if __name__ == "__main__":
    main()
