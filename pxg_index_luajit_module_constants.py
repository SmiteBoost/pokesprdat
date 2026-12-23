#!/usr/bin/env python3
"""Index literal LuaJIT strings from encrypted PXG K resources.

This is a constant index, not a source decompiler. Every row retains the
module path and prototype location needed to trace a string back to a
specific client resource.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator

from pxg_salsa20_8 import transform_generic_resource, validate_generic_envelope
from pxg_extract_clientid_mappings import parse_luajit

ROOT = Path(__file__).resolve().parent
OUTPUT_BASENAME = "pxg_luajit_string_index_20261223"
KEYWORDS = (
    "thingcategory", "thingtype", "getthingtype", "itemtype",
    "creaturetype", "effecttype", "missiletype", "oldclientid",
    "newclientid", "clientid", "kdat", "kidx", "things.dat",
    "things.spr", "g_things", "framegroup", "spritesu32",
    "itemid", "creatureid", "effectid", "missileid",
)


class IndexError(ValueError):
    """A resource cannot be safely indexed."""


def string_values(value: Any, location: str = "KGC") -> Iterator[tuple[str, bytes]]:
    if isinstance(value, bytes):
        yield location, value
    elif isinstance(value, tuple):
        if len(value) >= 2 and value[0] == "string" and isinstance(value[1], bytes):
            yield location, value[1]
        else:
            for index, item in enumerate(value):
                yield from string_values(item, "{}[{}]".format(location, index))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from string_values(item, "{}[{}]".format(location, index))
    elif isinstance(value, dict):
        if value.get("kind") == "string" and isinstance(value.get("value"), bytes):
            yield location, value["value"]
            return
        for key, item in value.items():
            if key in ("array_count", "hash_count"):
                continue
            yield from string_values(item, "{}.{}".format(location, key))


def module_key(path: Path, root: Path) -> tuple[str, str]:
    relative = path.relative_to(root).as_posix()
    if relative.endswith(".klua32"):
        return relative[:-7], "32"
    if relative.endswith(".klua"):
        return relative[:-5], "64"
    raise IndexError("unsupported extension: {}".format(relative))


def index_module(path: Path, root: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    encrypted = path.read_bytes()
    plaintext = transform_generic_resource(encrypted, path.name)
    size_ok, adler_ok, size_word, adler_word, expected_adler = (
        validate_generic_envelope(plaintext)
    )
    if not size_ok or not adler_ok:
        raise IndexError(
            "envelope mismatch size={} expected={} adler={:08x} expected={:08x}".format(
                size_word, len(plaintext) - 8, adler_word & 0xFFFFFFFF,
                expected_adler & 0xFFFFFFFF
            )
        )

    bytecode = parse_luajit(plaintext[8:])
    relative = path.relative_to(root).as_posix()
    if bytecode["chunk_name"]:
        if not bytecode["chunk_name"].endswith(relative):
            raise IndexError("chunk-name mismatch: {!r} / {!r}".format(
                bytecode["chunk_name"], relative
            ))
    elif not (bytecode["flags"] & 0x02):
        raise IndexError(
            "empty chunk name without the stripped-debug flag: {}".format(relative)
        )

    stem, variant = module_key(path, root)
    rows = []
    proto_summary = []
    for proto_index, proto in enumerate(bytecode["prototypes"]):
        count = 0
        for constant_index, constant in enumerate(proto.get("kgc", [])):
            location = "KGC[{}]".format(constant_index)
            for source, raw in string_values(constant, location):
                if not raw:
                    continue
                rows.append({
                    "path": relative,
                    "module_stem": stem,
                    "variant": variant,
                    "chunk_name": bytecode["chunk_name"],
                    "prototype_index": proto_index,
                    "constant_index": constant_index,
                    "source": source,
                    "text": raw.decode("utf-8", "replace"),
                })
                count += 1
        proto_summary.append({
            "prototype_index": proto_index,
            "kgc_count": len(proto.get("kgc", [])),
            "string_count": count,
            "instruction_count": len(proto.get("instructions", [])),
        })

    return ({
        "path": relative,
        "module_stem": stem,
        "variant": variant,
        "encrypted_bytes": len(encrypted),
        "plaintext_bytes": len(plaintext),
        "envelope_size": size_word,
        "envelope_adler32": "{:08x}".format(adler_word),
        "chunk_name": bytecode["chunk_name"],
        "chunk_flags": bytecode["flags"],
        "prototype_count": len(bytecode["prototypes"]),
        "string_count": len(rows),
        "prototypes": proto_summary,
    }, rows)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else [
        "path", "module_stem", "variant", "chunk_name",
        "prototype_index", "constant_index", "source", "text",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def self_test(root: Path) -> dict[str, Any]:
    fixtures = {
        "assets/things/things.klua": {
            "Change Device mode", "Reset", "tr"
        },
        "assets/things/things.klua32": {
            "Change Device mode", "Reset", "tr"
        },
        "assets/modules/gamelib/thing.klua": {"Thing", "isPokeball"},
        "assets/modules/gamelib/thing.klua32": {"Thing", "isPokeball"},
        "assets/modules/gamelib/const.klua": {
            "ThingCategory", "Item", "Creature", "Effect", "Missile"
        },
        "assets/modules/gamelib/const.klua32": {
            "ThingCategory", "Item", "Creature", "Effect", "Missile"
        },
        "assets/modules/gamelib/clientid.klua": {
            "OldClientIdToServerId", "NewClientIdToOldClientId"
        },
        "assets/modules/gamelib/clientid.klua32": {
            "OldClientIdToServerId", "NewClientIdToOldClientId"
        },
    }
    checked = []
    found_by_path = {}
    for relative, required in fixtures.items():
        meta, rows = index_module(root / relative, root)
        found = {row["text"] for row in rows}
        missing = required - found
        if missing:
            raise IndexError("{} missing constants: {}".format(relative, sorted(missing)))
        found_by_path[relative] = found
        checked.append({
            "path": relative,
            "encrypted_bytes": meta["encrypted_bytes"],
            "string_count": meta["string_count"],
            "prototype_count": meta["prototype_count"],
            "required_strings": sorted(required),
        })

    for stem in (
        "assets/things/things",
        "assets/modules/gamelib/thing",
        "assets/modules/gamelib/const",
        "assets/modules/gamelib/clientid",
    ):
        if found_by_path[stem + ".klua"] != found_by_path[stem + ".klua32"]:
            raise IndexError("32/64-bit literal string sets differ for {}".format(stem))

    # These protocol-login modules omit debug chunk names by design.
    for relative in (
        "assets/modules/menu_login/protocollogin.klua",
        "assets/modules/menu_login/protocollogin.klua32",
    ):
        meta, rows = index_module(root / relative, root)
        if not (meta["chunk_flags"] & 0x02) or meta["chunk_name"]:
            raise IndexError("{} should omit its debug chunk name".format(relative))
        if meta["prototype_count"] < 1:
            raise IndexError("{} contains no LuaJIT prototypes".format(relative))
        checked.append({
            "path": relative,
            "encrypted_bytes": meta["encrypted_bytes"],
            "string_count": meta["string_count"],
            "prototype_count": meta["prototype_count"],
            "chunk_name": meta["chunk_name"],
            "chunk_flags": meta["chunk_flags"],
            "required_strings": [],
            "debug_chunk_name_omitted": True,
        })
    return {"status": "PASS", "fixtures": checked}


def build_index(root: Path, output_dir: Path) -> dict[str, Any]:
    paths = sorted(
        path for path in (root / "assets").rglob("*")
        if path.is_file() and (path.name.endswith(".klua") or path.name.endswith(".klua32"))
    )
    if not paths:
        raise IndexError("no .klua/.klua32 resources found")

    modules = []
    rows: list[dict[str, Any]] = []
    errors = []
    critical = {
        "assets/things/things.klua",
        "assets/things/things.klua32",
        "assets/modules/gamelib/clientid.klua",
        "assets/modules/gamelib/clientid.klua32",
        "assets/modules/gamelib/const.klua",
    }
    for path in paths:
        relative = path.relative_to(root).as_posix()
        try:
            meta, module_rows = index_module(path, root)
            modules.append(meta)
            rows.extend(module_rows)
        except Exception as exc:
            errors.append({"path": relative, "error": str(exc)})
            if relative in critical:
                raise IndexError("critical module failed {}: {}".format(relative, exc)) from exc

    by_stem: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for row in rows:
        by_stem[row["module_stem"]][row["variant"]].add(row["text"])
    comparisons = []
    for stem, variants in sorted(by_stem.items()):
        if "32" not in variants or "64" not in variants:
            continue
        left, right = variants["64"], variants["32"]
        comparisons.append({
            "module_stem": stem,
            "same_string_set": left == right,
            "64_bit_unique_count": len(left),
            "32_bit_unique_count": len(right),
            "only_64_bit": sorted(left - right)[:20],
            "only_32_bit": sorted(right - left)[:20],
        })

    keyword_hits = []
    keyword_paths: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        folded = row["text"].casefold()
        matched = [word for word in KEYWORDS if word.casefold() in folded]
        if matched:
            keyword_hits.append({**row, "matched_keywords": ";".join(matched)})
            for word in matched:
                keyword_paths[word].add(row["path"])

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / (OUTPUT_BASENAME + ".csv")
    hits_path = output_dir / (OUTPUT_BASENAME + "_keyword_hits.csv")
    summary_path = output_dir / (OUTPUT_BASENAME + "_summary.json")
    report_path = output_dir / (OUTPUT_BASENAME + "_report.md")
    write_csv(csv_path, rows)
    write_csv(hits_path, keyword_hits)

    summary = {
        "status": "PASS" if not errors else "PARTIAL",
        "assets_found": len(paths),
        "modules_indexed": len(modules),
        "modules_failed": len(errors),
        "total_encrypted_bytes": sum(item["encrypted_bytes"] for item in modules),
        "total_prototypes": sum(item["prototype_count"] for item in modules),
        "total_string_constants": len(rows),
        "distinct_string_values": len({row["text"] for row in rows}),
        "keyword_hit_rows": len(keyword_hits),
        "keyword_path_counts": {
            key: len(value) for key, value in sorted(keyword_paths.items())
        },
        "variant_comparisons": {
            "paired_modules": len(comparisons),
            "same_string_set": sum(item["same_string_set"] for item in comparisons),
            "different_string_set": sum(not item["same_string_set"] for item in comparisons),
        },
        "errors": errors,
        "modules": modules,
        "variant_details": comparisons,
        "outputs": [str(path) for path in (csv_path, hits_path, summary_path, report_path)],
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    report = [
        "# PXG LuaJIT module literal-string index",
        "",
        "Generated by pxg_index_luajit_module_constants.py.",
        "",
        "## Coverage",
        "",
        "- Resources found: **{}**".format(len(paths)),
        "- Resources indexed: **{}**".format(len(modules)),
        "- Resources with errors: **{}**".format(len(errors)),
        "- LuaJIT prototypes: **{}**".format(summary["total_prototypes"]),
        "- Literal string constants: **{}**".format(len(rows)),
        "- Distinct string values: **{}**".format(summary["distinct_string_values"]),
        "- Keyword-hit rows: **{}**".format(len(keyword_hits)),
        "",
        "## Keyword paths",
        "",
        "| Keyword | Modules |",
        "|---|---:|",
    ]
    for key, value in sorted(keyword_paths.items()):
        report.append("| {} | {} |".format(key, len(value)))
    report.extend([
        "",
        "## 32/64-bit parity",
        "",
        "- Paired module stems: **{}**".format(len(comparisons)),
        "- Identical string sets: **{}**".format(summary["variant_comparisons"]["same_string_set"]),
        "- Different string sets: **{}**".format(summary["variant_comparisons"]["different_string_set"]),
        "",
        "This output indexes literal constants; it is not a LuaJIT source decompiler. A string does not by itself prove execution, ThingType ownership, numeric ID meaning or DAT category.",
        "",
        "## Errors",
        "",
    ])
    report.extend(
        "- {}: {}".format(item["path"], item["error"]) for item in errors
    ) if errors else report.append("None.")
    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "Saidas" / "pxg_luajit_string_index_20261223",
    )
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        if args.self_test:
            print(json.dumps(self_test(root), indent=2))
            return 0
        summary = build_index(root, args.output_dir.resolve())
        keys = (
            "status", "assets_found", "modules_indexed", "modules_failed",
            "total_prototypes", "total_string_constants", "distinct_string_values",
            "keyword_hit_rows", "variant_comparisons", "keyword_path_counts", "errors", "outputs",
        )
        print(json.dumps({key: summary[key] for key in keys}, indent=2))
        return 1 if args.strict and summary["modules_failed"] else 0
    except (OSError, IndexError, ValueError) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
