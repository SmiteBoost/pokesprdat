# KIDX 2 capture attempt blocked by pre-existing code detours — 2026-12-25

## Source artifacts

- Capture: `Saidas/pxg_kidx2_item100_runtime_20261225.jsonl`
- Analysis: `Saidas/pxg_kidx2_item100_runtime_analysis_20261225.json`
- Capture contains two records: one UIItem signature warning and one fatal native resolver signature mismatch.
- Analyzer status: `NOT_OBSERVED`; zero target context, fallback, seek, or resolver-result events.

## Exact signature comparison

The process memory checks show that several expected call instructions/function prologues have already been replaced by 5-byte relative JMP instructions (`E9 rel32`), while some untouched prologues still match the expected bytes.

| Location | Expected | Actual | Interpretation |
|---|---|---|---|
| UIItem renderer RVA 0x292540 | `4157415641554154555756534881ecf8020000` | same | renderer prologue matches |
| UIItem callsite RVA 0x293158 | `e893a10000` | `e9abced5ff` | original CALL replaced by JMP |
| UIItem callsite RVA 0x29364C | `e89f9c0000` | `e9b7cbd5ff` | original CALL replaced by JMP |
| Consumer RVA 0x28DC40 | `4157415641554154555756534881ec68020000` | same | consumer prologue matches |
| Resolver RVA 0x29D2F0 | `4157415641554154555756534881ec78020000` | `e91339d5ff904154555756534881ec78020000` | entry begins with relative JMP + NOP |
| Fallback RVA 0x29C9F0 | `4157415641554154555756534881ec88020000` | `e9133ed5ff908154555756534881ec88020000` | entry begins with relative JMP + NOP |
| Fallback seek RVA 0x46FEE0 | `56534883ec4880794d004889cb74113951507240` | `e9230bb8ff9080794d004889cb74113951507240` | entry begins with relative JMP + NOP |

The relative JMP targets resolve to addresses just below the loaded module range (base `0x7FF7B8101000`), in a nearby executable allocation. This pattern is consistent with pre-existing inline instrumentation/trampolines, such as an earlier Frida Interceptor attachment. The capture alone cannot identify which process/session installed them.

## Consequence

The probe correctly refused to attach its native resolver hooks because its expected original function bytes were not present. It also skipped UIItem callsite hooks because both call instructions had been detoured. Therefore this JSONL is a **hook-environment failure**, not evidence about KIDX 2 and not a ThingType 100 runtime observation.

The matching renderer/consumer prologues show that this is not simply a wholesale binary-version mismatch. The changed callsites and resolver entries are the specific blockers.

## Safe recovery procedure

1. Fully exit every PXG client process, not only the visible game window.
2. Ensure no prior Frida capture/agent remains attached to `pxgme.exe`.
3. Start a fresh `pxgme.exe` process. Do not reuse the process that produced the detoured bytes.
4. Before starting the long capture, run the probe for a short duration and inspect the first JSONL records. It must not emit the UIItem signature warning or fatal resolver signature mismatch.
5. Only after the signatures match, expose a UI surface that actually renders native Item ThingType 100 and capture its validated `reference_index=1` / KIDX 2 context.

Do not weaken the signature checks to accept arbitrary JMPs or hook the trampoline addresses. The detour target's ABI/register preservation and ownership are not established, so accepting it could produce false ThingType contexts or interfere with another session's instrumentation.

No production DAT/SPR artifact or capture script was modified by this audit.
