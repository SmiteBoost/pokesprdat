# Generic .klua envelope and native transform correlation

Date: 2026-12-23

## Scope

This report joins an existing read-only runtime trace of pxgme.exe with the exact repository copy of assets/modules/game_slotmachine/slotmachine.klua. It records evidence for the generic K-resource reader path and distinguishes confirmed observations from remaining crypto unknowns.

## 1. Exact file size and transform length

Repository source file:
- Path: assets/modules/game_slotmachine/slotmachine.klua
- SHA-1: 7a3c3ac10ca6f4d172803f5172b85cffc9cd3393
- File length: **2,465 bytes**
- First 16 bytes: ad 54 4e db 7d a5 c8 a6 82 e7 5a df 9c c0 46 e5

In Saidas/pxg_kdat_trace_20261220_002343/metadata.jsonl, the matching TRANSFORM_4BA2D0 call is call 2:
- RCX context: 0x3b5bffe190
- RDX input buffer: 0x199583a4820
- R8 length: **0x9A1 = 2,449**
- R9: zero.

The exact arithmetic is:

2465 - 16 = 2449 = 0x9A1

The saved 128-byte before_rdx dump begins with the same 16-byte prefix as the repository file. This establishes that the native call receives a pointer to the source resource buffer while the length argument excludes exactly 16 bytes. The first 16 bytes are therefore an envelope/prefix outside the transform payload length. Their meaning (nonce, checksum, salt, size metadata or another field) is not decoded yet.

## 2. Key/context layout observed before transform

The saved call_0002_TRANSFORM_4BA2D0_before_rcx.bin buffer contains the following recognizable 64-byte Salsa state layout:

| State offset | Bytes / content | Meaning |
|---:|---|---|
| 0x00 | expand 32-byte k constant, split as standard Salsa words | Sigma constant |
| 0x04..0x13 | a5cfa1122f690485 | first 16 ASCII key characters |
| 0x14 | constant word nd 3 | Sigma constant |
| 0x18..0x27 | zero bytes | nonce/counter state area at this observation |
| 0x28 | constant word 2-by | Sigma constant |
| 0x2C..0x3B | 255421e8b5021ed3 | second 16 ASCII key characters |
| 0x3C | constant word te k | Sigma constant |
| 0x40 | U32 value 8 | observed round-count/config field |
| 0x44 | U32 value 1 | observed additional transform-state field |

Concatenating the two 16-byte key fragments gives:
a5cfa1122f690485255421e8b5021ed3

This matches the first 32 hexadecimal characters of SHA-256 over the basename slotmachine.klua, as independently described in Saidas/pxg_generic_resource_key_derivation_sha256_20261223.md.

The memory pattern supports a Salsa-compatible 256-bit key state and an 8-round transform. It does not, by itself, prove the nonce/counter interpretation of the trailing context fields.

## 3. Post-transform bytes are LuaJIT bytecode

The saved call_0002_TRANSFORM_4BA2D0_after_rcx.bin starts:

1b 4c 4a 02 08 32 40 2f 61 73 73 65 74 73 2f 6d 6f 64 75 6c 65 73 2f 67 61 6d 65 5f 73 6c 6f 74 6d 61 63 68 69 6e 65 2f 73 6c 6f 74 6d 61 63 68 69 6e 65 2e 6b 6c 75 61

The first four bytes are the LuaJIT bytecode signature/version marker (hex 1B 4C 4A 02). The following bytes contain the resource path /assets/modules/game_slotmachine/slotmachine.klua. This demonstrates that the transform output buffer is LuaJIT bytecode, not plaintext Lua source.

## 4. Current replay limitation

A first offline replay experiment used the observed basename-derived key and tested ordinary Salsa20/8 blocks with zero nonce and counters 0, 1 and 2 against the source payload (starting after the 16-byte prefix) and the saved post-transform bytecode prefix. It did **not** reproduce the captured output.

This failed replay is important: knowing the filename-derived 32-byte key and recognizing the Salsa state layout is not enough to claim a working decryptor. The unexplained 16-byte envelope and the exact transform state/counter/alignment behavior still need to be integrated. Do not publish a general .klua decryptor from this partial match.


## Cross-capture caveat

The call 2 pre-transform RDX capture is a byte-exact 128-byte prefix match for the repository copy of slotmachine.klua.

The call 4 and call 6 saved before-RDX dump files do not byte-match the repository copies of slotmachine.klui and slotwindow.kpng at offset zero. Their stored sizes are 188 and 192 bytes respectively, while the trace metadata describes 128-byte memory probes. These saved dumps therefore cannot be treated as raw, byte-exact input prefixes for those two calls. Their basename-key context values match the filename hashes, but their input buffer bytes and payload offsets need a corrected raw capture before deriving file envelope rules for those extensions.

## 5. Reproduction evidence files

- Source: assets/modules/game_slotmachine/slotmachine.klua
- Trace metadata: Saidas/pxg_kdat_trace_20261220_002343/metadata.jsonl
- Pre-transform context: Saidas/pxg_kdat_trace_20261220_002343/call_0002_TRANSFORM_4BA2D0_before_rcx.bin
- Pre-transform input: Saidas/pxg_kdat_trace_20261220_002343/call_0002_TRANSFORM_4BA2D0_before_rdx.bin
- Post-transform output: Saidas/pxg_kdat_trace_20261220_002343/call_0002_TRANSFORM_4BA2D0_after_rcx.bin
- Related key derivation: Saidas/pxg_generic_resource_key_derivation_sha256_20261223.md
- Related native routine audit: Saidas/pxg_wsalsa_salsa20_native_audit_20261223.md

## 6. Next steps

1. Determine the 16-byte resource envelope schema by comparing several .klua resources with different filenames and sizes against their native transform calls.
2. Capture or infer how the envelope contributes to the stream state, checksum and/or block alignment.
3. Replay the exact 8-round native operation from the observed context and compare the complete output buffer byte-for-byte, not only the first 128 bytes.
4. Once one file is reproduced, validate at least one different .klua basename and then attempt clientid.klua / clientid.klua32 to recover client ID tables.

No .klua file has been successfully decrypted offline by this audit. No final Redemption DAT is claimed.
