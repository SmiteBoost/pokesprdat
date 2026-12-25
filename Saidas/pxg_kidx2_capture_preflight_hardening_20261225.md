# KIDX resolver capture preflight hardening (2026-12-25)

## Motivation

The 2026-12-25 Item ThingType 100 / KIDX 2 capture stopped before observing a target resolver context. Its native resolver, fallback and seek entry points began with relative JMP instructions instead of the expected build signatures. The UIItem resolver callsites were also changed from CALL to JMP. The prior capture correctly refused the native resolver hook, but the refusal happened only after the probe had already attached to two resolver-consumer callsites.

## Change

`pxg_capture_thingtypes_getter.py` now validates all four native resolver/reader entry signatures (consumer, resolver, fallback lookup and fallback seek) at the beginning of `attachKidxResolverHook`, before installing any resolver-related Interceptor:

- consumer: RVA `0x28DC40`
- resolver: RVA `0x29D2F0`
- fallback lookup: RVA `0x29C9F0`
- fallback seek: RVA `0x46FEE0`

If any signature differs, the function emits one fatal event and returns without attaching UIItem callsite, consumer callsite, resolver, fallback or seek hooks. It does not follow a trampoline, rewrite code, or weaken signature checks.

The fatal event now includes per-entry `*_starts_with_near_jump` fields and `likely_preexisting_inline_detour`. These are diagnostic hints for an initial `E9` opcode only; they do not prove who installed the jump or that every mismatch is an instrumentation hook.

The Python self-test now checks that this preflight appears before the resolver-consumer hook installation code and that the near-JMP diagnostic is present in the generated Frida agent.

## Interpretation and limits

- This is capture-safety hardening, not new evidence about KIDX 2's meaning or image resolution.
- The earlier JSONL remains `NOT_OBSERVED`; it contains no valid Item 100 / KIDX 2 resolver context, fallback lookup, or seek result.
- A clean capture still requires a fresh `pxgme.exe` process with all prior instrumentation detached, followed by a short preflight capture and then an action that actually renders native Item ThingType 100.
- The new self-test assertions have been added but must still be observed passing in CI or locally. No claim is made here that the runtime capture has succeeded.
- No production SPR/DAT data was modified.

## Reproduction

From the repository root:

```powershell
py pxg_capture_thingtypes_getter.py --self-test
```

After a fresh client restart, use the existing resolver-only or focused KIDX 2 capture workflow with a new output filename. Preserve the raw JSONL even when it fails.
