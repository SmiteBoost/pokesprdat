#!/usr/bin/env python3
"""Build a validated PXG sprite catalog (PNG + SQLite) from decrypted SPR shards.

KIDX indices are stored as a separate namespace and linked only through the
repository's exact shard/ordinal crosswalk. They are never treated as native
ThingType IDs or final Redemption SPR IDs.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
import struct
import zlib
from pathlib import Path

WIDTH_XOR = 0xFACE
LENGTH_XOR = 0xBABACA11


def png_chunk(kind: bytes, data: bytes) -> bytes:
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)


def write_png(path: Path, width: int, height: int, rgba: bytes) -> None:
    if len(rgba) != width * height * 4:
        raise ValueError("RGBA byte count mismatch")
    scan = bytearray()
    stride = width * 4
    for y in range(height):
        scan.append(0)
        scan.extend(rgba[y * stride:(y + 1) * stride])
    raw = (b"\x89PNG\r\n\x1a\n"
           + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
           + png_chunk(b"IDAT", zlib.compress(bytes(scan), 9))
           + png_chunk(b"IEND", b""))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def read_shard(path: Path):
    data = path.read_bytes()
    if len(data) < 12:
        raise ValueError("shard too small")
    offset = 4
    ordinal = 0
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError("truncated header at {}".format(offset))
        ew, eh, el = struct.unpack_from("<HHI", data, offset)
        width, height, size = ew ^ WIDTH_XOR, eh ^ WIDTH_XOR, el ^ LENGTH_XOR
        if not (1 <= width <= 8192 and 1 <= height <= 8192 and 1 <= size <= 16*1024*1024):
            raise ValueError("invalid record header at {}".format(offset))
        start, end = offset + 8, offset + 8 + size
        if end > len(data):
            raise ValueError("truncated payload at {}".format(offset))
        compressed = data[start:end]
        inflater = zlib.decompressobj()
        rgba = inflater.decompress(compressed) + inflater.flush()
        if not inflater.eof or inflater.unused_data or inflater.unconsumed_tail:
            raise ValueError("invalid ZLIB stream at record {}".format(ordinal))
        if len(rgba) != width * height * 4:
            raise ValueError("RGBA size mismatch at record {}".format(ordinal))
        yield {
            "ordinal": ordinal, "header_offset": offset, "payload_offset": start,
            "width": width, "height": height, "compressed_size": size,
            "rgba": rgba, "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
            "rgba_sha256": hashlib.sha256(rgba).hexdigest(),
        }
        ordinal += 1
        offset = end
    if offset != len(data) or ordinal == 0:
        raise ValueError("empty or misaligned shard")


def load_crosswalk(path: Path | None):
    rows = []
    if path is None:
        return rows
    with path.open("r", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row.get("status", "MATCH") != "MATCH":
                continue
            rows.append({
                "kidx_index": int(row["kidx_index"]),
                "shard": int(row["shard"]),
                "ordinal": int(row["ordinal"]),
                "offset": row.get("offset", ""),
                "delta_payload": int(row.get("delta_payload") or 0),
                "width": int(row.get("width") or 0),
                "height": int(row.get("height") or 0),
            })
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("decrypted_folder", type=Path)
    ap.add_argument("-o", "--output", type=Path, default=Path("pxg_sprite_catalog"))
    ap.add_argument("--kidx-map", type=Path, help="all_shards_mapping.csv from this repository")
    args = ap.parse_args()
    root, out = args.decrypted_folder.resolve(), args.output.resolve()
    if not root.is_dir():
        ap.error("decrypted_folder does not exist")
    if out == root or root in out.parents:
        ap.error("output must be outside decrypted input folder")
    shards = sorted(root.rglob("things*.spr"))
    shards = [p for p in shards if out not in p.parents]
    if not shards:
        ap.error("no decrypted thingsN.spr shards found")
    crosswalk = load_crosswalk(args.kidx_map)
    by_record = {}
    for row in crosswalk:
        by_record.setdefault((row["shard"], row["ordinal"]), []).append(row)

    out.mkdir(parents=True, exist_ok=True)
    db_path = out / "sprite_catalog.sqlite3"
    if db_path.exists():
        db_path.unlink()
    db = sqlite3.connect(str(db_path))
    db.executescript("""
      PRAGMA foreign_keys=ON;
      CREATE TABLE sprite_records(
        id INTEGER PRIMARY KEY, shard INTEGER NOT NULL, ordinal INTEGER NOT NULL,
        header_offset INTEGER NOT NULL, payload_offset INTEGER NOT NULL,
        width INTEGER NOT NULL, height INTEGER NOT NULL, compressed_size INTEGER NOT NULL,
        rgba_path TEXT NOT NULL, compressed_sha256 TEXT NOT NULL, rgba_sha256 TEXT NOT NULL,
        UNIQUE(shard, ordinal));
      CREATE TABLE kidx_references(
        kidx_index INTEGER NOT NULL, shard INTEGER NOT NULL, ordinal INTEGER NOT NULL,
        source_offset TEXT, delta_payload INTEGER NOT NULL,
        FOREIGN KEY(shard,ordinal) REFERENCES sprite_records(shard,ordinal));
      CREATE INDEX idx_kidx_index ON kidx_references(kidx_index);
      CREATE INDEX idx_sprite_hash ON sprite_records(rgba_sha256);
    """)
    # SQLite composite FK requires a matching unique index.
    db.execute("CREATE UNIQUE INDEX idx_sprite_shard_ordinal ON sprite_records(shard,ordinal)")
    total, links, failures = 0, 0, []
    manifest = {"input_folder": str(root), "crosswalk": str(args.kidx_map) if args.kidx_map else None,
                "shards": [], "records": 0, "kidx_links": 0}
    try:
        for shard_path in shards:
            digits = "".join(ch for ch in shard_path.stem if ch.isdigit())
            if not digits:
                failures.append({"file": str(shard_path), "error": "cannot determine shard number"})
                continue
            shard_id = int(digits)
            shard_rows = []
            try:
                for rec in read_shard(shard_path):
                    rel = Path("rgba") / "things{}".format(shard_id) / "sprite_{:06d}.png".format(rec["ordinal"])
                    write_png(out / rel, rec["width"], rec["height"], rec["rgba"])
                    db.execute("""INSERT INTO sprite_records
                      (shard,ordinal,header_offset,payload_offset,width,height,compressed_size,
                       rgba_path,compressed_sha256,rgba_sha256)
                      VALUES(?,?,?,?,?,?,?,?,?,?)""",
                      (shard_id, rec["ordinal"], rec["header_offset"], rec["payload_offset"],
                       rec["width"], rec["height"], rec["compressed_size"], rel.as_posix(),
                       rec["compressed_sha256"], rec["rgba_sha256"]))
                    for link in by_record.get((shard_id, rec["ordinal"]), []):
                        # Crosswalks are version-sensitive; require matching geometry.
                        if link["width"] != rec["width"] or link["height"] != rec["height"]:
                            continue
                        db.execute("""INSERT INTO kidx_references
                          (kidx_index,shard,ordinal,source_offset,delta_payload)
                          VALUES(?,?,?,?,?)""",
                          (link["kidx_index"], shard_id, rec["ordinal"], link["offset"],
                           link["delta_payload"]))
                        links += 1
                    shard_rows.append({"ordinal": rec["ordinal"], "width": rec["width"],
                        "height": rec["height"], "rgba_path": rel.as_posix(),
                        "rgba_sha256": rec["rgba_sha256"]})
                    total += 1
                manifest["shards"].append({"shard": shard_id, "file": str(shard_path),
                                           "records": len(shard_rows), "status": "VALID"})
            except Exception as exc:
                failures.append({"file": str(shard_path), "error": str(exc)})
                manifest["shards"].append({"shard": shard_id, "file": str(shard_path),
                                           "status": "FAILED", "error": str(exc)})
        db.commit()
    finally:
        db.close()
    manifest["records"], manifest["kidx_links"] = total, links
    manifest["failures"] = failures
    manifest["status"] = "PASS" if not failures and total else "PARTIAL"
    (out / "catalog_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Validated sprite records: {}".format(total))
    print("KIDX links attached: {}".format(links))
    print("Failed shards: {}".format(len(failures)))
    print("SQLite: {}".format(db_path))
    print("Manifest: {}".format(out / "catalog_manifest.json"))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
