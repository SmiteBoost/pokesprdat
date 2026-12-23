# Byte-exact native capture matching

Two ambiguous size-pair joins were tested directly against the complete zlib
payload in the decrypted shard:

- Capture 136442 (508 bytes): three size candidates; only shard 11, ordinal
  6177 matches all bytes. The other candidates differ in 502 and 503 bytes.
- Capture 137170 (684 bytes): two size candidates; only shard 11, ordinal
  6905 matches all bytes. The alternative differs in 676 bytes.

The decisive test compares the whole *_after.bin stream against the bytes at
header_offset + 8 in the shard. It does not rely on length alone.

Run the automated 500-capture comparison from repository root:

    py pxg_match_native_captures_exact.py

It loads one shard at a time, compares all candidates, checks the stored raw
RGBA output length and SHA256, and writes:
Saidas/pxg_native_capture_exact_matches_20261222.csv

The all-500 exact comparison has not yet been run in this environment; only the
two examples above have been directly checked.
