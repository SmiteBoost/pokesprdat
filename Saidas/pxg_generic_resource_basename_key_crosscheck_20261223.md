# Generic K-resource basename key cross-check across KLUA, KLUI and KPNG

Date: 2026-12-23

## Scope

This audit cross-checks saved native TRANSFORM_4BA2D0 contexts from call 2, call 4 and call 6 in Saidas/pxg_kdat_trace_20261220_002343/metadata.jsonl against files in the repository. It tests whether the 32 ASCII hexadecimal characters present in the captured Salsa-compatible state equal SHA-256(basename)[:32].

## 1. Basename key matches

| Native call | Repository resource | SHA-256(basename) first 32 hex | Context key fragments | Match |
|---|---|---|---|---|
| 2 | assets/modules/game_slotmachine/slotmachine.klua | a5cfa1122f690485255421e8b5021ed3 | a5cfa1122f690485 + 255421e8b5021ed3 | exact |
| 4 | assets/modules/game_slotmachine/slotmachine.klui | 62944b73f75b898a1f8693de2ee9cf89 | 62944b73f75b898a + 1f8693de2ee9cf89 | exact |
| 6 | assets/modules/game_slotmachine/images/slotwindow.kpng | 667e5db90072bce67f27de5ac6cc694d | 667e5db90072bce6 + 7f27de5ac6cc694d | exact |

This independently confirms the basename-derived key rule across three different K-prefixed resource extensions. The context stores the 64-character SHA-256 digest only partially: the first 32 ASCII hex characters are used as the observed 32-byte Salsa-compatible key.

## 2. Output types differ by resource

The saved post-transform buffers show distinct output formats:

- Call 2 (.klua): begins with LuaJIT bytecode signature/version bytes 1B 4C 4A 02, followed by the resource path for slotmachine.klua.
- Call 4 (.klui): begins with readable UI text, SlotMachineWindow < UIWindow, followed by widget declarations and the id slotMachineWindow.
- Call 6 (.kpng): begins with the PNG signature 89 50 4E 47 0D 0A 1A 0A and a valid IHDR for a 250x250 image.

This establishes that TRANSFORM_4BA2D0 is used by a generic K-resource path whose outputs can be LuaJIT bytecode, UI source text or PNG bytes. It is not a KLUA-only transform.

## 3. Transform-length observations — extension-specific, not a universal envelope

Saved call metadata records:

| Call | Repository file size | Native R8 transform length | Difference |
|---|---:|---:|---:|
| 2 (.klua) | 2,465 | 2,449 (0x9A1) | 16 |
| 4 (.klui) | 1,434 | 1,434 (0x59A) | 0 |
| 6 (.kpng) | 97,933 | 97,805 (0x17E8D) | 128 |

For call 2, the 128-byte before-RDX capture matches the repository KLUA file prefix byte-for-byte, including its 16-byte prefix. The transform length is exactly file length minus 16. This supports a 16-byte KLUA envelope outside the declared transform payload length.

For calls 4 and 6, the saved before-RDX dump files do not byte-match the repository KLUI/KPNG files at offset zero. Their stored sizes are 188 and 192 bytes, although the trace metadata describes 128-byte probes. These capture files are not valid byte-exact source prefixes and must not be used to infer the real file header or payload offset for KLUI/KPNG.

Therefore:
- The basename key derivation is independently corroborated for all three extensions.
- The KLUA 16-byte prefix observation is byte-exact for call 2.
- The KLUI zero-difference and KPNG 128-byte difference are size correlations only; the underlying input buffer dumps are not byte-exact and cannot establish their envelope schemas.

## 4. What is still unknown

1. Whether the KPNG 128-byte length difference is a file header, compressed metadata, a resource descriptor or an output buffer accounting difference.
2. Why the saved KLUI/KPNG before-RDX probes do not match the repository bytes and why their binary files exceed the requested 128-byte probe size.
3. The precise use of the 16-byte KLUA prefix (nonce, checksum, salt, size metadata or another extension-specific field).
4. The exact Salsa20/8 state/counter/alignment behavior and checksum validation.
5. Full offline, byte-for-byte decryption of at least one K-resource and then clientid.klua.

## 5. Reproduction evidence

- Native call metadata: Saidas/pxg_kdat_trace_20261220_002343/metadata.jsonl
- Call 2 context/input/output: call_0002_TRANSFORM_4BA2D0_before_rcx.bin, before_rdx.bin and after_rcx.bin.
- Call 4 context/input/output: call_0004_TRANSFORM_4BA2D0_before_rcx.bin, before_rdx.bin and after_rcx.bin.
- Call 6 context/input/output: call_0006_TRANSFORM_4BA2D0_before_rcx.bin, before_rdx.bin and after_rcx.bin.
- Related key derivation: Saidas/pxg_generic_resource_key_derivation_sha256_20261223.md
- KLUA-specific length audit: Saidas/pxg_klua_envelope_and_transform_length_audit_20261223.md

No generic K-resource decryptor is claimed. No client-ID mapping or final Redemption DAT has been recovered.
