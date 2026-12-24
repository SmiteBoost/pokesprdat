# Native KIDX namespace constant scan — historical size-comparison note

Date: 2026-12-23
Repository: `SmiteBoost/pokesprdat`

> Superseded clarification: the repository-root `pxgme.exe` is the updated executable identified by the user as the one used in runtime capture. The earlier comparison between 20,762,624 bytes and 21,606,400 bytes compared on-disk file length with Frida's loaded module/image extent. They are different measurements and do not establish a binary-version mismatch.

The original static scan found zero executable-code immediate operands equal to 2,967 (`0xB97`), 294,904 (`0x47FF8`) or 294,903 (`0x47FF7`). This remains a limited negative result for the scanner's immediate-operand search; it does not rule out data-based bounds, computed values, indirect dispatch or helper-based lookup.

The current interpretation and full static parser caller/vector-loop findings are documented in `Saidas/pxg_native_pxgme_updated_binary_revalidation_20261223.md`. The KIDX namespace resolver remains unresolved.
