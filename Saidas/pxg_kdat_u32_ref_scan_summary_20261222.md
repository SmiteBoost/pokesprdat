# KDAT u32 sprite-reference scan

Date: 2026-12-22

## Full scan

- Physical KDAT records scanned: **2,967**
- KDAT bytes scanned: **5,701,864**
- Valid sprite KIDX indices: **291,937**
- Raw u32 KIDX-valued hits: **658,272**
- Distinct KIDX indices in raw hits: **291,528**
- Entries in any 8-byte-stride run of length 2+: **495,577**
- Object-assigned entries in runs of length 4+: **458,567**
- Object-assigned entries in runs of length 8+: **392,645**
- Distinct KIDX values in runs: **246,585**
- Objects with any 8-byte-stride run: **2,668**
- Objects with runs of at least 4: **2,574**

Per-object summary: `Saidas/pxg_kdat_u32_ref_object_summary_20261222.csv`  
Per-physical-record summary: `Saidas/pxg_kdat_u32_ref_record_summary_20261222.csv`

Raw u32 equality is only a candidate signal. Repeated 8-byte runs and object-pointer ownership are the stronger evidence; a standalone integer hit is not asserted as a sprite reference.
