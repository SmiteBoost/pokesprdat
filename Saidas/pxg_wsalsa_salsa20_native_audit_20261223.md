# WSALSA native crypto and Salsa20 signature audit

Date: 2026-12-23

## Summary

Static PE64 analysis of `pxgme.exe` found the literal diagnostic strings:

- `WSALSA: invalid decryption buffer size`
- `WSALSA: invalid decryption checksum`

It also found the canonical Salsa20 256-bit sigma string:

- `expand 32-byte k`

The sigma string is stored at raw file offset `0x97B780`, RVA `0x97C380`. Two code references point to it:
- RVA `0x97F38A`, inside function `0x97F32D..0x97FDA8` (2,683 bytes).
- RVA `0x97FE2A`, inside function `0x97FDCD..0x9805EE` (2,081 bytes).

This is direct evidence that the executable includes Salsa20-256 state/round setup logic. Together with the WSALSA decryption diagnostics it makes Salsa20 the leading explanation for the WSALSA implementation. However, static string/xref co-location does not yet prove that these exact two functions are called by the `WSALSA` resource handler. That call-chain link remains to be established before we can claim the complete K-asset cipher is decoded.

## Known resource-handler evidence

The PE contains a handler/helper at RVA `0x4B8BA0..0x4B8E29` (649 bytes). Its machine code has calls into the large routine range `0x9ECF0D..0x9EFE? ` (the current .pdata range reported for targets `0x9EE2D0` and `0x9EE230` is `0x9ECF0D..0x9EF10D`) and into `0x62D3F0..0x62E9CD`. More specifically, direct callsites in the 649-byte handler include:
- RVA `0x4B8DCC` -> `0x9EDE10`
- RVA `0x4B8DDA` -> `0x9ED230`
- RVA `0x4B8DF4` -> `0x9EB2A0` (outside the current .pdata function table / requires boundary review)
- RVA `0x4B8DFC` -> `0x61AF90`
- RVA `0x4B8E0C` -> `0x9EB2A0` (outside the current .pdata function table / requires boundary review)
- RVA `0x4B8E19` -> `0x9EB2A0` (outside the current .pdata function table / requires boundary review)

The handler also has multiple callsites to `0xA37A30` and other helper routines. A previous pass associated this path with the eight-byte K-resource envelope and WSALSA size/checksum diagnostics. The exact parameter flow from this handler to the Salsa20 sigma-reference functions is still not demonstrated.

Another helper at RVA `0x4B8A60..0x4B8B1E` is 190 bytes long and appears to prepare/resolve a per-resource value from the resource path before the larger handler. Treat key derivation from the path as a hypothesis, not a confirmed fact, until registers/arguments and call graph are decoded.

## Important distinctions

- `g_crypt.xorCrypt` is a separate repeating-key XOR helper. No confirmed call from the K-resource loader to it has been found.
- XTEA symbols relate to network cryptography; no evidence links them to `.klua`, `.kdat`, `.kidx` or `.spr`.
- `expand 32-byte k` is a cryptographic algorithm signature, not a key. It does not reveal the actual 32-byte key, nonce, counter, file checksum rule, or whether PXG modifies Salsa20 rounds/state.
- Do not run standard Salsa20 against a K-resource without the key/nonce/input-layout derivation and a successful checksum/decompression validation.

## Next reverse-engineering steps

1. Establish whether `0x97F32D..0x97FDA8` and `0x97FDCD..0x9805EE` are called (directly or indirectly) by the WSALSA path.
2. Resolve the actual .pdata boundaries and indirect-call targets around `0x9ECF0D..0x9EF10D`.
3. Trace the eight-byte resource header and determine which words are size, checksum and/or salt/nonce.
4. Trace the path-derived argument prepared by `0x4B8A60` into `0x4B8BA0`.
5. Identify how the 18-byte `assets/appbuild.krev` participates in resource validation/key derivation.
6. Reconstruct the transform and validate it on at least one K-prefixed asset with a known plaintext structure.

## Reproduction evidence

- Binary: repository-root `pxgme.exe`.
- WSALSA size diagnostic: raw `0x101F5F0`, RVA `0x10215F0`.
- WSALSA checksum diagnostic: raw `0x101F618`, RVA `0x1021618`.
- Salsa20-256 sigma: raw `0x97B780`, RVA `0x97C380`.
- Sigma xrefs: `0x97F38A` and `0x97FE2A`.
- Candidate handler: `0x4B8BA0..0x4B8E29`.
- Candidate path helper: `0x4B8A60..0x4B8B1E`.

No complete `.klua` decryption routine, key, or nonce has been recovered. This audit does not change the status of the final Redemption `things.spr` / `things.dat` output: both remain pending.


## K-resource wrapper branch — confirmed from saved disassembly (2026-12-23)

The saved disassembly artifact `Saidas/pxg_kdat_disasm_v2/disassembly.txt`, section `STREAM_45BB40`, contains the complete wrapper function at RVA `0x45BB40`. Re-reading the instructions establishes the path and the register arguments.

1. The wrapper reads the resource into its output buffer, then tests the caller flag `r13b`. When that flag is nonzero, it skips the special K-resource branch.
2. Otherwise, at RVA `0x45BBC2`, it loads the literal `.k` (RVA `0x100FC6C`, raw `0x100DC6C`) into RDX. It calls helper RVA `0xCBA9A0` with:
   - RCX = resolved resource path (`rbp`)
   - RDX = `.k`
   - R8D = 0
   - R9D = 2
3. The wrapper compares RAX with `-1`. On that sentinel result it skips the K-resource path.
4. On the matching branch, at RVA `0x45BBE2`, it calls `0x4B8A60` with:
   - RCX = output metadata structure at `rsp + 0x60`
   - RDX = resolved resource path (`rbp`)
5. Immediately afterward, at RVA `0x45BBED`, it calls `0x4B8BA0` with:
   - RCX = resource buffer object (`rbx`)
   - RDX = metadata structure returned/prepared by `0x4B8A60`

This confirms that the `.k` suffix check gates a resource-path-derived metadata step, followed by the K-resource buffer handler. It does **not** yet prove that every file with a `.k` extension is encrypted, nor does it explain what all fields of the metadata structure mean.

### What this proves — and what remains unknown

- Confirmed: wrapper-level `.k` extension branch and its two calls in sequence.
- Confirmed: a per-resource value is produced from the resource path and passed with the buffer to `0x4B8BA0`.
- Strong evidence: `0x4B8BA0` belongs to the K-resource handling path because it is on the gated `.k` branch and contains the WSALSA buffer-size/checksum diagnostics in the executable.
- Not yet recovered: the path-derived metadata schema, actual key derivation, nonce/counter, checksum calculation, and exact transform output framing.
- Not yet proven: a direct call chain from `0x4B8BA0` to both Salsa20 sigma-reference functions at `0x97F32D..0x97FDA8` and `0x97FDCD..0x9805EE`.

The eight-byte K-resource envelope and the WSALSA errors remain part of the candidate handler analysis. Do not treat the `.k` suffix as proof of a specific cipher for every K-family file. Salsa20-256 remains the leading algorithm candidate because of the `expand 32-byte k` sigma literal and its code references, but the resource-handler call-chain link is pending.

Reproduction:
- Open `Saidas/pxg_kdat_disasm_v2/disassembly.txt`.
- Find `===== STREAM_45BB40 =====`.
- Verify wrapper instructions at RVAs `0x45BBC2`, `0x45BBCC`, `0x45BBE2` and `0x45BBED`.
- Literal `.k`: raw `0x100DC6C` / RVA `0x100FC6C`.

No complete `.klua` decryption routine, key or nonce has been recovered. No final Redemption `things.spr` / `things.dat` pair is generated or validated.
