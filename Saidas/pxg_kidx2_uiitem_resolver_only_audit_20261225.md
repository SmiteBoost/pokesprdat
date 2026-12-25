# KIDX 2 UIItem resolver-only capture audit — 2026-12-25

## Source

- Capture: `Saidas/pxg_kidx2_uiitem_resolver_only_20261225.jsonl`
- Size: 3,619,929 bytes
- Parsed JSONL records: 2,948
- This is a resolver-only capture; it intentionally does not run the 89,055-object frame-reference snapshot.

## Capture integrity and observed activity

The capture contains a `ready` event with `resolver_hook_installed=true` at RVA `0x29D2F0`.

Event counts:

| Event | Count |
|---|---:|
| `kidx_fallback_lookup_enter` | 800 |
| `kidx_fallback_seek` | 800 |
| `kidx_image_resolver_context_result` | 726 |
| `kidx_image_resolver_result` | 618 |
| `getthingtypes_inventory` | 1 |
| `item383_frame_reference_snapshot` | 1 |
| `getthingtypes_return` | 1 |

The resolver produced real UIItem renderer contexts, including `context_valid=true`, with callsite RVA `0x293158` and frame register `rbp`. This demonstrates that the resolver-only probe is active and able to associate resolver calls with ThingType identity and reference index.

## KIDX 2 / target result

A full parse of the JSONL found:

- No resolver/context event with `kidx=2`.
- No resolver/context event with `thingtype_id=100`.
- No resolver/context event with `thingtype_id=12650`.

Therefore this capture does **not** establish how runtime resolves KIDX 2. The absence is limited to the objects rendered during this capture; it is not evidence that either ThingType or KIDX 2 is invalid or unused.

The incidental `item383_frame_reference_snapshot` event is not evidence about ThingType 100/12650.

## Interpretation

The reduced capture mode avoided the expensive 89k-object frame-reference scan while still observing substantial live resolver activity. It is the preferred mode for subsequent targeted runtime observations.

The remaining blocker is stimulus/target selection: the capture did not render ThingType 100 or 12650. The next attempt should deliberately place the actual target item in a UIItem-rendered inventory/container/shop/preview slot while the resolver-only probe is active. Keep the resolver-only mode; do not repeat the mass snapshot.

## Reproducibility

```powershell
py .\pxg_capture_thingtypes_getter.py --process pxgme.exe --duration 120 --capture-kidx-resolver --resolver-observation-seconds 20 --max-resolver-contexts 50000 --output "Saidas\pxg_kidx2_uiitem_resolver_only_20261225.jsonl"
```
