# KDAT candidates for native zero-payload ThingType cases 103 and 134

Date: 2026-12-23

## Native control-flow evidence

Cases 103 (`0x0067`) and 134 (`0x0086`) both target RVA `0x28EE50` in the native ThingType parser. The shared handler indexes an internal pointer array, allocates a 16-byte node, writes an internal byte value 1 at node offset +8, installs a vtable pointer, and optionally calls a virtual method on the previous node. The handler does not call any stream readers and does not advance the KDAT input cursor before returning to the parser loop. Thus these case handlers consume no serialized payload bytes. Their semantic flag names and downstream meaning remain unknown.

| Native case | KDAT tag | Occurrences | At exact gap tail | Preceded by Pickupable | Pickupable + tag ending gap | Distinct object/group pairs |
|---:|---:|---:|---:|---:|---:|---:|
| 103 | `0x0067` | 1,320 | 1,130 | 1,235 | 1,125 | 1,261 |
| 134 | `0x0086` | 7,701 | 3,537 | 2,681 | 1,294 | 5,635 |

The sequence `11 00` is the 10.98 serialized attribute for Pickupable. Exact gap-tail suffixes are useful because the native handlers consume only the U16 tag and immediately continue to the next U16 selector.

## Interpretation boundary

The combination of native zero-payload control flow and repeated KDAT Pickupable + tag gap-tail patterns strongly supports associating `0x0067` with case 103 and `0x0086` with case 134. This proves zero-byte payload shape for these parser cases, not the human-readable semantic names of the flags. Preserve the identities separately until their internal flag slots and consumers are traced. Do not invent Redemption 10.98 standard attributes for them.

## Reproduction

```powershell
py pxg_audit_kdat_true_intergroup_gaps.py
py pxg_audit_kdat_native_zero_payload_cases.py --self-test
py pxg_audit_kdat_native_zero_payload_cases.py
```

The full per-occurrence CSV is generated as `Saidas/pxg_kdat_native_zero_payload_cases_20261223.csv` by CI run #121:
https://github.com/SmiteBoost/pxgfiles/actions/runs/51381558065
