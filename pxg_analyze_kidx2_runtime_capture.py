#!/usr/bin/env python3
"""Analyze runtime resolver events specifically for Item ThingType 100 / KIDX 2."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

TARGET_KIDX = 2
TARGET_CATEGORY = 0
TARGET_THINGTYPE_ID = 100

CONTEXT_KINDS = {
    "kidx_image_resolver_context_result",
    "kidx_image_resolver_context_update",
    "kidx_image_resolver_context_image_update",
}
FALLBACK_KINDS = {
    "kidx_fallback_lookup_enter",
    "kidx_fallback_seek",
    "kidx_fallback_lookup_without_seek",
}


def is_target(event: dict[str, Any]) -> bool:
    if event.get("kidx") != TARGET_KIDX:
        return False
    if event.get("thingtype_category") != TARGET_CATEGORY:
        return False
    if event.get("thingtype_id") != TARGET_THINGTYPE_ID:
        return False
    if event.get("kind") in CONTEXT_KINDS:
        return event.get("reference_index") == 1
    return True


def analyze_events(events: Iterable[dict[str, Any]]) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    contexts: list[dict[str, Any]] = []
    fallbacks: list[dict[str, Any]] = []
    unrelated_kidx2: list[dict[str, Any]] = []

    for event in events:
        kind = event.get("kind", "unknown")
        if event.get("kidx") != TARGET_KIDX:
            continue
        if kind in CONTEXT_KINDS:
            if is_target(event):
                counts[kind] += 1
                contexts.append(event)
            else:
                unrelated_kidx2.append(event)
        elif kind in FALLBACK_KINDS:
            if is_target(event):
                counts[kind] += 1
                fallbacks.append(event)
            else:
                unrelated_kidx2.append(event)

    resolved = [
        event for event in contexts
        if event.get("image_resolved") is True
    ]
    valid_contexts = [
        event for event in contexts
        if event.get("context_valid") is True
        and event.get("context_source") == "uiitem_thingtype_renderer_callsite"
    ]
    seeks = [event for event in fallbacks if event.get("kind") == "kidx_fallback_seek"]
    no_seek = [
        event for event in fallbacks
        if event.get("kind") == "kidx_fallback_lookup_without_seek"
    ]
    matched_seeks = [
        event for event in seeks
        if event.get("reader_pointer_matches_table") is True
        and event.get("seek_offset_matches_table") is True
    ]

    if resolved:
        status = "RESOLVED"
    elif valid_contexts and (seeks or no_seek):
        status = "RUNTIME_PATH_OBSERVED_UNRESOLVED"
    elif valid_contexts:
        status = "RESOLVER_CONTEXT_OBSERVED"
    elif fallbacks:
        status = "FALLBACK_OBSERVED_WITHOUT_VALID_ITEM100_CONTEXT"
    else:
        status = "NOT_OBSERVED"

    return {
        "status": status,
        "target": {
            "kidx": TARGET_KIDX,
            "thingtype_category": TARGET_CATEGORY,
            "thingtype_id": TARGET_THINGTYPE_ID,
            "expected_reference_index": 1,
        },
        "event_counts": dict(sorted(counts.items())),
        "valid_uiitem_context_count": len(valid_contexts),
        "context_result_count": len(contexts),
        "image_resolved_count": len(resolved),
        "fallback_lookup_count": sum(
            event.get("kind") == "kidx_fallback_lookup_enter"
            for event in fallbacks
        ),
        "fallback_seek_count": len(seeks),
        "fallback_seek_table_match_count": len(matched_seeks),
        "fallback_without_seek_count": len(no_seek),
        "unrelated_kidx2_event_count": len(unrelated_kidx2),
        "contexts": contexts,
        "fallback_events": fallbacks,
        "unrelated_kidx2_events": unrelated_kidx2,
    }


def self_test() -> int:
    sample = [
        {
            "kind": "kidx_image_resolver_context_result",
            "kidx": 2,
            "thingtype_category": 0,
            "thingtype_id": 100,
            "reference_index": 1,
            "context_valid": True,
            "context_source": "uiitem_thingtype_renderer_callsite",
            "image_resolved": True,
            "width": 32,
            "height": 32,
        },
        {
            "kind": "kidx_fallback_lookup_enter",
            "kidx": 2,
            "thingtype_category": 0,
            "thingtype_id": 100,
            "reader_index": 0,
            "reader_offset": 4,
        },
        {
            "kind": "kidx_fallback_seek",
            "kidx": 2,
            "thingtype_category": 0,
            "thingtype_id": 100,
            "reader_pointer_matches_table": True,
            "seek_offset_matches_table": True,
        },
        {
            "kind": "kidx_fallback_seek",
            "kidx": 2,
            "thingtype_category": 0,
            "thingtype_id": 101,
        },
    ]
    result = analyze_events(sample)
    assert result["status"] == "RESOLVED"
    assert result["valid_uiitem_context_count"] == 1
    assert result["image_resolved_count"] == 1
    assert result["fallback_seek_table_match_count"] == 1
    assert result["unrelated_kidx2_event_count"] == 1

    no_context = analyze_events([
        {"kind": "kidx_fallback_lookup_enter", "kidx": 2,
         "thingtype_category": 0, "thingtype_id": 101}
    ])
    assert no_context["status"] == "NOT_OBSERVED"
    print(json.dumps({"status": "PASS", "cases": 2}))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if args.input is None or not args.input.is_file():
        parser.error("--input must point to an existing JSONL capture")

    events: list[dict[str, Any]] = []
    with args.input.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"Invalid JSON at line {line_number}: {exc}") from exc
            if isinstance(event, dict):
                events.append(event)

    result = analyze_events(events)
    rendered = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(json.dumps({
        "status": result["status"],
        "valid_uiitem_context_count": result["valid_uiitem_context_count"],
        "image_resolved_count": result["image_resolved_count"],
        "fallback_lookup_count": result["fallback_lookup_count"],
        "fallback_seek_count": result["fallback_seek_count"],
        "fallback_seek_table_match_count": result["fallback_seek_table_match_count"],
        "fallback_without_seek_count": result["fallback_without_seek_count"],
        "output": str(args.output) if args.output else None,
    }, indent=2, ensure_ascii=False))
    return 0 if result["status"] != "NOT_OBSERVED" else 3


if __name__ == "__main__":
    sys.exit(main())
