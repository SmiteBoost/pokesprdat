# Native sprite transform/decompression validation

Capture directory: C:\Users\iago_\OneDrive\Documentos\GitHub\pxgfiles\pxg_decompress_capture_20261222_222219
JSONL events: 233
Malformed JSONL lines: 0
ParserCallId groups: 14
Transform calls: 0
Candidate decoder calls: 14

## Buffer files

- Transform-before files: 0
- Transform-after files: 0
- Decompress-input files: 14
- Decompress-output files: 14
- Missing transform-before files: 0
- Missing transform-after files: 0
- Missing decompress-input files: 0
- Missing decompress-output files: 0

## Byte-level validation

- Parser calls with transform-after == decoder-input, complete zlib equality, successful decoder status and matching destination/output lengths: 0
- Parser calls with Python-zlib == native-output but no transform/input match and valid decoder status/length: 14
- Decoder calls with status=0 and actual output length equal to both native output file size and destination capacity: 14
- Transform-after buffers equal to a decoder input: 0
- Decoder outputs equal to independent zlib output: 14
- Parser calls with IV initializer event: 14
- Parser calls where IV R10 and seed match R8-derived expectation: 14
- Parser calls where IV R8 matches transform input length: 0
- Skipped capture events: {}

## Status counts
- ZLIB_OUTPUT_VERIFIED_TRANSFORM_INPUT_NOT_MATCHED: 14

A TRANSFORM_INPUT_AND_ZLIB_OUTPUT_VERIFIED result confirms three exact checks for the same parserCallId: transform-after bytes equal decoder-input bytes, decoder-input is a complete zlib stream, and independent Python zlib output equals the native decoder output.

A length match alone is never accepted as identity. This report uses parserCallId and byte equality.

IV checks are separate from decoder validation. For each parserCallId, the report records R8/R15/RSI/R10, the 8-byte seed and state snapshots from the IV initializer. R10 should equal R8 XOR 0xBABACA11 and the seed should equal LE32(0xDEADBEEF) followed by LE32(R10). R15/RSI are cross-checked against the exact SPR parent later by the matcher.

Detailed table: validation_by_parser_call.csv
