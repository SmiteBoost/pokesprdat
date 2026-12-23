# Safe 500-capture inventory

Date: 2026-12-22

## Why this version exists

The previous inventory builder looked up mapping[native_sprite_id]. That silently treated a native SPR runtime ID as a KIDX index. The parent-record audit in pxg_native_id_kidx_collision_audit_20261222.md demonstrated that this numeric join is unsafe.

This inventory builder does not perform that join. It resolves KIDX entries only from the explicit linked_kidx_ids field in pxg_native_capture_kdat_links_20261222.csv. For each KIDX reference it records the parent record from the all-shards KIDX map.

Locations in the candidate file are retained as size-pair candidates only. They are not promoted to exact byte matches.

## Current coverage

- Native capture records in inventory: **500**.
- Captures with a parent-record link row: **19**.
- Captures with explicit KIDX references: **16**.
- Captures whose full linked KIDX reference set resolves to the linked parent: **16**.

These counts are the state of the current link manifest, not a claim that the other captures are missing from the asset files.

## Output columns

- Native capture ID and call metadata, including compressed/RGBA sizes and RGBA SHA-256.
- Source capture event counts and observed lengths/phases.
- Dimensions and parent locations from size-pair search, explicitly labelled as candidates.
- Capture-parent link row, KIDX IDs explicitly linked by that row, KIDX parent records, and whether every linked KIDX ref resolves back to that parent.
- KDAT object indices and labels.

## Reproduction

    py pxg_build_500_sprite_inventory.py

Output: Saidas/pxg_500_sprite_inventory_safe_20261222.csv

## Interpretation boundary

Do not infer native-ID-to-KIDX conversion by numeric equality. The native capture ID and KIDX index are separate spaces. The link manifest is currently sparse and does not provide a full 500-record KIDX bridge. Dimensions inferred only from matching compressed/RGBA sizes remain candidate values, not exact confirmations.
