# Corrected KDAT attribute-suffix audit

Date: 2026-12-23

## Coverage

The audit uses the corrected physical-boundary group manifest, with the last eight bytes immediately before each accepted `FF FF` group marker extracted from each metadata gap.

- Corrected candidate groups: **21,194**
- Groups with metadata gaps at least eight bytes long: **11,813**
- Empty metadata gaps: **815**
- Distinct final-eight-byte patterns: **2,298**

## Final-eight-byte test

The final eight bytes were parsed as widened little-endian U16 10.10+/10.98 ThingType attribute IDs and U16 payloads, applying the standard attribute remapping.

- Suffixes that parse completely as standard attributes: **7,722 / 11,813 (65.37%)**
- Suffixes that do not parse completely as standard attributes: **4,091**
- All-zero eight-byte suffixes: **2,130** (18.03% of gaps with at least eight bytes)

This is a high-confidence pattern for many rows, but not a universal group grammar. The KDAT wrapper stores attribute IDs/payloads as widened U16 fields; this is not yet the byte-oriented DAT serialization.

## Relationship to whole-gap parsing

The complete metadata gap was parsed independently with the same standard-attribute grammar:

- Whole gaps fully parsed as standard attributes only: **9,302**
- Whole gaps that begin with standard attributes and then stop at opaque PXG data: **9,747**
- Whole gaps without a recognized leading standard attribute: **1,330**
- Empty gaps: **815**
- Truncated/odd typed payloads: **69**

Among the **7,722** valid final-eight-byte suffixes:
- **4,090** belong to whole gaps fully parsed as attributes only (52.97%).
- **3,226** belong to whole gaps with a recognized attribute prefix followed by opaque data (41.78%).
- **406** belong to whole gaps with no recognized leading attribute (5.26%).

Thus the final eight bytes are often a valid attribute substream even when the preceding gap contains PXG extension or nested records. The suffix is not a replacement for parsing the complete gap.

## Most frequent valid suffix patterns

| Final 8 bytes | Count | 10.98 interpretation |
|---|---:|---|
| `00 00 00 00 00 00 00 00` | 2,130 | Ground=0 + Ground=0 (often neutral/padding-like; see caution below) |
| `0e 00 1d 00 81 00 1f 00` | 2,100 | BlockProjectile + MinimapColor=129 + FullGround |
| `01 00 0e 00 1d 00 81 00` | 231 | GroundBorder + BlockProjectile + MinimapColor=129 |
| `00 00 00 00 00 00 01 00` | 228 | Ground=0 + Ground=1 |
| `0e 00 19 00 08 00 08 00` | 217 | BlockProjectile + Displacement=(8,8) |
| `0f 00 10 00 1d 00 ba 00` | 197 | NotPathable + NoMoveAnimation + MinimapColor=186 |
| `0d 00 0e 00 0f 00 10 00` | 169 | NotMoveable + BlockProjectile + NotPathable + NoMoveAnimation |
| `0e 00 10 00 1a 00 08 00` | 130 | BlockProjectile + NoMoveAnimation + Elevation=8 |
| `01 00 0e 00 1a 00 05 00` | 115 | GroundBorder + BlockProjectile + Elevation=5 |
| `08 00 68 00 00 00 00 00` | 101 | Writable=104 + Ground=0 (possible neutral tail) |
| `0d 00 0e 00 1d 00 ba 00` | 93 | NotMoveable + BlockProjectile + MinimapColor=186 |
| `0d 00 0e 00 1d 00 0c 00` | 78 | NotMoveable + BlockProjectile + MinimapColor=12 |
| `1a 00 08 00 1d 00 0c 00` | 50 | Elevation=8 + MinimapColor=12 |
| `0d 00 0e 00 1d 00 56 00` | 46 | NotMoveable + BlockProjectile + MinimapColor=86 |
| `0e 00 0f 00 1d 00 ba 00` | 45 | BlockProjectile + NotPathable + MinimapColor=186 |

## Common suffixes that stop at PXG-specific data

These examples are frequent, but **they are not valid complete standard attribute suffixes** because parsing stops at a non-standard word:

| Final 8 bytes | Count | Recognized standard prefix | Opaque tail |
|---|---:|---|---|
| `04 00 06 00 0e 00 86 00` | 163 | Container + ForceUse + BlockProjectile | 0x0086 |
| `1d 00 81 00 1f 00 86 00` | 160 | MinimapColor=129 + FullGround | 0x0086 |
| `0e 00 a4 00 00 01 00 00` | 96 | BlockProjectile | 0x00A4 |
| `0e 00 a4 00 01 00 00 00` | 62 | BlockProjectile | 0x00A4 |
| `0e 00 1d 00 81 00 86 00` | 55 | BlockProjectile + MinimapColor=129 | 0x0086 |

These opaque-tail rows are examples from the invalid/partial suffix population and remain preserved in the CSV sidecar.

## Interpretation cautions

- All-zero suffixes parse syntactically as two zero-valued Ground records, but **2,027 / 2,130** occur in gaps whose complete contents include opaque data. They may represent padding/neutral wrapper bytes rather than two meaningful Ground attributes.
- 0x0067, 0x0086, 0x0090 and 0x00A4 remain PXG-specific tags or nested structures. Their schemas are not established here.
- The result confirms standard attribute substreams near many group boundaries; it does not prove that each accepted `FF FF` block is a final ThingType or recover its client ID/category.
- A/B placement and the 0x00A4 animation payload remain unresolved.

## Reproduction

Run from the repository root:

```powershell
py pxg_export_corrected_kdat_sprite_refs.py
py pxg_audit_kdat_attribute_suffixes.py
```

Outputs:
- `Saidas/pxg_kdat_attribute_suffixes_20261223.csv`
- `Saidas/pxg_kdat_attribute_suffix_summary_20261223.csv`

The generated CSVs are reproducible local outputs; they are not claimed to have been uploaded by this report commit.
