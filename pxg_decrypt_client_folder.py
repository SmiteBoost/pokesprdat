#!/usr/bin/env python3
"""Decrypt PXG K resources and SPR shards before the existing KDAT/KIDX pipeline.

This tool is PXG-specific. It uses the committed pxg_salsa20_8.py transform:
- generic K resources: SHA-256(basename) derived Salsa20/8 + size/Adler envelope
- per-sprite payloads: native captured key/nonce Salsa20/8 + zlib validation

It preserves KDAT/KIDX outer envelopes and SPR record headers. It does not
pretend that KDAT is already a standard Tibia DAT; conversion to Redemption
10.98 remains the responsibility of the repository's native ThingType/DAT
reconstruction pipeline.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import tempfile
from datetime import datetime
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from pxg_salsa20_8 import validate_generic_envelope
from pxg_salsa20_8_fast import (
    transform_generic_resource_fast as transform_generic_resource,
    transform_sprite_fast as transform_sprite,
)

SHARD_RE = re.compile(r"^things(?P<index>\d+)\.spr$", re.IGNORECASE)
MAX_RESOURCE_BYTES = 2 * 1024 * 1024 * 1024
MAX_RECORDS = 2_000_000
MAX_DIMENSION = 2048
MAX_COMPRESSED_RECORD = 64 * 1024 * 1024
MAX_DECOMPRESSED_RECORD = 32 * 1024 * 1024
SKIP_DIRS = {".git", "__pycache__", "node_modules", "saidas", "resultados", "results", "pxg_decrypted", "pxg_decrypted_output"}


class PXGDecryptError(RuntimeError):
    pass


@dataclass(frozen=True)
class SpriteLayout:
    name: str
    width_offset: int
    width_format: str
    height_offset: int
    height_format: str
    size_offset: int
    size_format: str


# The PXG native reader stores obfuscated fields in this exact 8-byte order.
# This is confirmed by pxg_verify_native_spr_matches.py:
# width = stored_u16 ^ 0xFACE, height = stored_u16 ^ 0xFACE,
# compressed_size = stored_u32 ^ 0xBABACA11.
LAYOUTS = (
    SpriteLayout("u16_xor_face_width_u16_xor_face_height_u32_xor_babaca11_size_le", 0, "<H", 2, "<H", 4, "<I"),
)


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_read(path: Path, limit: int = MAX_RESOURCE_BYTES) -> bytes:
    size = path.stat().st_size
    if size <= 0 or size > limit:
        raise PXGDecryptError(f"Tamanho de arquivo invalido: {path.name} ({size} bytes).")
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) != size:
        raise PXGDecryptError(f"Leitura incompleta: {path.name}.")
    return data


def _is_ignored_path(path: Path) -> bool:
    return any(part.casefold() in SKIP_DIRS or part.casefold().endswith("_decrypted") for part in path.parts)


def find_resource_directory(selected: Path) -> Path:
    selected = selected.expanduser().resolve()
    if not selected.is_dir():
        raise PXGDecryptError(f"A pasta selecionada nao existe: {selected}")

    def qualifies(directory: Path) -> bool:
        if _is_ignored_path(directory.relative_to(selected) if directory != selected else Path(".")):
            return False
        kdat = directory / "things.kdat"
        kidx = directory / "things.kidx"
        if not (kdat.is_file() and kidx.is_file()):
            return False
        return any(SHARD_RE.fullmatch(item.name) for item in directory.iterdir() if item.is_file())

    if qualifies(selected):
        return selected

    matches: list[Path] = []
    for current, dirs, files in os.walk(selected):
        current_path = Path(current)
        dirs[:] = [d for d in dirs if d.casefold() not in SKIP_DIRS and not d.casefold().endswith("_decrypted")]
        names = set(files)
        if "things.kdat" in names and "things.kidx" in names and any(SHARD_RE.fullmatch(name) for name in names):
            matches.append(current_path)
            if len(matches) > 1:
                break
    if not matches:
        raise PXGDecryptError(
            "Nao encontrei uma pasta com things.kdat, things.kidx e pelo menos um thingsN.spr. "
            "Selecione a raiz do cliente ou a pasta assets/things."
        )
    if len(matches) > 1:
        rendered = "\n".join(f" - {item}" for item in matches)
        raise PXGDecryptError(f"Mais de uma pasta de recursos PXG foi encontrada:\n{rendered}\nSelecione a pasta correta diretamente.")
    return matches[0]


def default_output_directory(selected: Path) -> Path:
    selected = selected.expanduser().resolve()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    repository_root = Path(__file__).resolve().parent
    return repository_root / "Saidas" / "pxg_resource_decrypt_runs" / f"{selected.name}_{stamp}"


def decrypt_generic_file(source: Path, destination: Path) -> dict:
    raw = _safe_read(source)
    before_valid, before_adler, *_ = validate_generic_envelope(raw)
    if before_valid and before_adler:
        output = raw
        mode = "already_decrypted"
    else:
        output = transform_generic_resource(raw, source.name)
        size_ok, adler_ok, size_word, adler_word, expected_adler = validate_generic_envelope(output)
        if not (size_ok and adler_ok):
            raise PXGDecryptError(
                f"{source.name}: transformacao Salsa20/8 nao passou no envelope. "
                f"size={size_word}/{len(output)-8}, adler={adler_word & 0xffffffff:08x}/{expected_adler:08x}."
            )
        mode = "decrypted_salsa20_8_generic"
    destination.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write(destination, output)
    return {
        "source": source.name,
        "output": destination.name,
        "mode": mode,
        "input_bytes": len(raw),
        "output_bytes": len(output),
        "input_sha256": sha256_bytes(raw),
        "output_sha256": sha256_bytes(output),
        "envelope_size_ok": validate_generic_envelope(output)[0],
        "envelope_adler32_ok": validate_generic_envelope(output)[1],
    }


def _atomic_write(destination: Path, data: bytes) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=destination.name + ".", suffix=".tmp", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, destination)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _read_payload(handle, length: int) -> bytes:
    payload = handle.read(length)
    if len(payload) != length:
        raise PXGDecryptError("Registro SPR truncado ao ler o payload comprimido.")
    return payload


def _decompress_exact(payload: bytes, expected_size: int) -> bytes | None:
    if expected_size <= 0 or expected_size > MAX_DECOMPRESSED_RECORD:
        return None
    try:
        decoder = zlib.decompressobj()
        decoded = decoder.decompress(payload, expected_size + 1)
        if len(decoded) > expected_size or decoder.unconsumed_tail:
            return None
        if not decoder.eof:
            tail = decoder.flush(expected_size + 1 - len(decoded))
            decoded += tail
        if len(decoded) != expected_size:
            return None
        if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            return None
        return decoded
    except (zlib.error, ValueError):
        return None


def _layout_fields(header: bytes, layout: SpriteLayout) -> tuple[int, int, int]:
    stored_width = struct.unpack_from(layout.width_format, header, layout.width_offset)[0]
    stored_height = struct.unpack_from(layout.height_format, header, layout.height_offset)[0]
    stored_size = struct.unpack_from(layout.size_format, header, layout.size_offset)[0]
    # Do not use stored header words as plain dimensions or lengths. PXG XORs
    # each field independently before the per-payload Salsa20/8 transform.
    width = stored_width ^ 0xFACE
    height = stored_height ^ 0xFACE
    size = stored_size ^ 0xBABACA11
    return int(width), int(height), int(size)


def _candidate_valid(handle, file_size: int, layout: SpriteLayout, sample_records: int = 12) -> int | None:
    """Walk record boundaries to EOF; the leading four bytes stay opaque.

    Repository evidence confirms the first SPR record starts at offset 0x4,
    but does not establish a universal meaning/mask for that prefix. Do not
    misinterpret it as a plain or globally XOR-masked record count.
    """
    try:
        handle.seek(4)
        ordinal = 0
        while handle.tell() < file_size:
            header = handle.read(8)
            if len(header) != 8:
                return None
            width, height, compressed_size = _layout_fields(header, layout)
            if not (1 <= width <= MAX_DIMENSION and 1 <= height <= MAX_DIMENSION):
                return None
            if not (1 <= compressed_size <= MAX_COMPRESSED_RECORD):
                return None
            if handle.tell() + compressed_size > file_size:
                return None
            if ordinal < sample_records:
                encrypted = _read_payload(handle, compressed_size)
                expected = width * height * 4
                if _decompress_exact(encrypted, expected) is None:
                    decoded = transform_sprite(encrypted)
                    if _decompress_exact(decoded, expected) is None:
                        return None
            else:
                handle.seek(compressed_size, 1)
            ordinal += 1
            if ordinal > MAX_RECORDS:
                return None
        if handle.tell() != file_size or ordinal == 0:
            return None
        return ordinal
    except (OSError, PXGDecryptError, struct.error):
        return None
    finally:
        handle.seek(0)


def detect_sprite_layout(source: Path) -> tuple[int, SpriteLayout]:
    file_size = source.stat().st_size
    if file_size < 12 or file_size > MAX_RESOURCE_BYTES:
        raise PXGDecryptError(f"Tamanho SPR invalido: {source.name} ({file_size} bytes).")
    with source.open("rb") as handle:
        candidates = []
        for layout in LAYOUTS:
            count = _candidate_valid(handle, file_size, layout)
            if count is not None:
                candidates.append((count, layout))
    if not candidates:
        raise PXGDecryptError(
            f"{source.name}: nenhum layout de cabecalho SPR passou pela validacao Salsa20/8 + ZLIB + EOF."
        )
    if len(candidates) != 1:
        names = ", ".join(item.name for _, item in candidates)
        raise PXGDecryptError(f"{source.name}: layout SPR ambiguo ({names}); nao vou escolher por suposicao.")
    return candidates[0]


def decrypt_sprite_shard(source: Path, destination: Path, report_path: Path) -> dict:
    count, layout = detect_sprite_layout(source)
    file_size = source.stat().st_size
    destination.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=destination.name + ".", suffix=".tmp", dir=destination.parent)
    rows: list[dict] = []
    input_hash = hashlib.sha256()
    output_hash = hashlib.sha256()
    total_decoded = 0
    decrypted_count = 0
    already_count = 0
    offset = 4
    try:
        with source.open("rb") as src, os.fdopen(fd, "wb") as dst:
            prefix_bytes = src.read(4)
            if len(prefix_bytes) != 4:
                raise PXGDecryptError(f"{source.name}: prefixo inicial de quatro bytes truncado.")
            # Preserve the unknown per-shard 4-byte prefix verbatim.
            dst.write(prefix_bytes)
            input_hash.update(prefix_bytes)
            output_hash.update(prefix_bytes)
            for ordinal in range(count):
                header = src.read(8)
                if len(header) != 8:
                    raise PXGDecryptError(f"{source.name}: cabecalho ausente no registro {ordinal}.")
                width, height, compressed_size = _layout_fields(header, layout)
                if not (1 <= width <= MAX_DIMENSION and 1 <= height <= MAX_DIMENSION):
                    raise PXGDecryptError(f"{source.name}: dimensao invalida no registro {ordinal}: {width}x{height}.")
                if not (1 <= compressed_size <= MAX_COMPRESSED_RECORD):
                    raise PXGDecryptError(f"{source.name}: compressed_size invalido no registro {ordinal}: {compressed_size}.")
                encrypted = _read_payload(src, compressed_size)
                input_hash.update(header)
                input_hash.update(encrypted)
                expected_raw = width * height * 4
                plain = _decompress_exact(encrypted, expected_raw)
                if plain is not None:
                    compressed_plain = encrypted
                    status = "already_decrypted"
                    already_count += 1
                else:
                    compressed_plain = transform_sprite(encrypted)
                    plain = _decompress_exact(compressed_plain, expected_raw)
                    if plain is None:
                        raise PXGDecryptError(
                            f"{source.name}: ZLIB/RGBA invalidos no registro {ordinal} "
                            f"({width}x{height}, {compressed_size} bytes)."
                        )
                    status = "decrypted_salsa20_8_sprite"
                    decrypted_count += 1
                dst.write(header)
                dst.write(compressed_plain)
                output_hash.update(header)
                output_hash.update(compressed_plain)
                rows.append({
                    "ordinal": ordinal,
                    "header_offset": hex(offset),
                    "width": width,
                    "height": height,
                    "compressed_size": compressed_size,
                    "expected_raw_size": expected_raw,
                    "decoded_size": len(plain),
                    "zlib_ok": True,
                    "size_ok": len(plain) == expected_raw,
                    "status": status,
                    "error": "",
                })
                total_decoded += len(plain)
                offset += 8 + compressed_size
            if src.read(1):
                raise PXGDecryptError(f"{source.name}: bytes extras apos o ultimo registro; arquivo nao terminou em EOF.")
            if offset != file_size:
                raise PXGDecryptError(f"{source.name}: fim calculado {offset} difere do tamanho {file_size}.")
            dst.flush()
            os.fsync(dst.fileno())
        os.replace(temp_name, destination)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise

    with report_path.open("w", encoding="utf-8", newline="") as handle:
        fields = ["ordinal", "header_offset", "width", "height", "compressed_size", "expected_raw_size", "decoded_size", "zlib_ok", "size_ok", "status", "error"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    return {
        "source": source.name,
        "output": destination.name,
        "report": report_path.name,
        "layout": layout.name,
        "records": count,
        "decrypted_records": decrypted_count,
        "already_decrypted_records": already_count,
        "decoded_rgba_bytes": total_decoded,
        "input_bytes": file_size,
        "output_bytes": destination.stat().st_size,
        "input_sha256": input_hash.hexdigest(),
        "output_sha256": output_hash.hexdigest(),
        "all_records_zlib_valid": all(row["zlib_ok"] for row in rows),
        "all_records_size_valid": all(row["size_ok"] for row in rows),
    }


def process_client_folder(selected: Path, output: Path | None = None, progress: Callable[[str], None] | None = None) -> dict:
    log = progress or (lambda _message: None)
    selected = selected.expanduser().resolve()
    source_dir = find_resource_directory(selected)
    output_dir = (output.expanduser().resolve() if output else default_output_directory(selected))
    if output_dir == source_dir or source_dir in output_dir.parents:
        raise PXGDecryptError("A pasta de saida nao pode ficar dentro da pasta original de recursos.")
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    if output_dir.exists() and any(output_dir.iterdir()):
        raise PXGDecryptError(f"A pasta de saida ja contem arquivos: {output_dir}. Escolha outra pasta para nao sobrescrever resultados.")

    staging_dir = Path(tempfile.mkdtemp(prefix=output_dir.name + ".tmp-", dir=output_dir.parent))
    try:
        kdat_out = staging_dir / "Saidas" / "pxg_kdat_decrypted" / "things.kdat"
        kidx_out = staging_dir / "Saidas" / "pxg_kdat_decrypted" / "things.kidx"
        spr_dir = staging_dir / "Saidas" / "pxg_sprite_decrypted"
        report_dir = spr_dir
        log(f"Recursos encontrados em: {source_dir}")
        log("Descriptografando things.kdat...")
        kdat_report = decrypt_generic_file(source_dir / "things.kdat", kdat_out)
        log("Descriptografando things.kidx...")
        kidx_report = decrypt_generic_file(source_dir / "things.kidx", kidx_out)
        shards = sorted((p for p in source_dir.iterdir() if p.is_file() and SHARD_RE.fullmatch(p.name)),
                        key=lambda p: int(SHARD_RE.fullmatch(p.name).group("index")))
        shard_numbers = [int(SHARD_RE.fullmatch(p.name).group("index")) for p in shards]
        if not shards:
            raise PXGDecryptError("Nenhum thingsN.spr encontrado na pasta de recursos.")
        if len(shard_numbers) != len(set(shard_numbers)):
            raise PXGDecryptError("Existem nomes de shard SPR duplicados (diferenca apenas de maiusculas/minusculas).")
        spr_reports = []
        for index, shard in enumerate(shards, 1):
            match = SHARD_RE.fullmatch(shard.name)
            shard_number = int(match.group("index"))
            log(f"Processando {shard.name} ({index}/{len(shards)})...")
            output_name = f"things{shard_number}_decrypted.spr"
            report_name = f"things{shard_number}_report.csv"
            spr_reports.append(decrypt_sprite_shard(shard, spr_dir / output_name, report_dir / report_name))
        manifest = {
            "tool": "pokesprdat PXG resource decryptor",
            "version": "1.0.0",
            "source_directory": str(source_dir),
            "output_directory": str(output_dir),
            "algorithm": {
                "generic_resources": "PXG native Salsa20/8; key=SHA256(basename UTF-8).hexdigest()[:32] as ASCII; output keeps 8-byte size/Adler32 envelope",
                "sprite_container": "preserve opaque 4-byte prefix; parse 8-byte records through EOF; header width/height XOR 0xFACE and compressed_size XOR 0xBABACA11",
            "sprite_payloads": "PXG native Salsa20/8; captured 32-byte key; nonce0=0xDEADBEEF; nonce1=compressed_size XOR 0xBABACA11",
            },
            "k_resources": [kdat_report, kidx_report],
            "sprite_shards": spr_reports,
            "summary": {
                "sprite_shards": len(spr_reports),
                "sprite_records": sum(item["records"] for item in spr_reports),
                "decrypted_sprite_records": sum(item["decrypted_records"] for item in spr_reports),
                "already_decrypted_sprite_records": sum(item["already_decrypted_records"] for item in spr_reports),
                "all_sprites_valid": all(item["all_records_zlib_valid"] and item["all_records_size_valid"] for item in spr_reports),
                "all_k_resources_valid": all(item["envelope_size_ok"] and item["envelope_adler32_ok"] for item in (kdat_report, kidx_report)),
            },
            "note": "KDAT/KIDX continuam sendo fluxos PXG, nao um things.dat Tibia final. Os SPR de saida continuam em shards PXG descriptografados, nao um things.spr Redemption combinado. Use-os como entrada para os analisadores e builders nativos do repositorio.",
        }
        manifest_path = staging_dir / "pxg_decryption_manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if output_dir.exists():
            output_dir.rmdir()
        os.replace(staging_dir, output_dir)
        manifest["output_directory"] = str(output_dir)
        log(f"Concluido: {manifest['summary']['sprite_records']} registros SPR validados.")
        log(f"Saida: {output_dir}")
        return manifest
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Pasta do cliente PXG ou pasta assets/things")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Pasta de saida (padrao: pasta irma <cliente>_PXG_DESCRIPTOGRAFADO)")
    args = parser.parse_args(argv)
    try:
        manifest = process_client_folder(args.source, args.output, print)
    except (OSError, PXGDecryptError, zlib.error) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(manifest["summary"], ensure_ascii=False, indent=2))
    return 0 if manifest["summary"]["all_sprites_valid"] and manifest["summary"]["all_k_resources_valid"] else 3


if __name__ == "__main__":
    raise SystemExit(main())