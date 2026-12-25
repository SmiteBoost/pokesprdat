from __future__ import annotations

import json
import random
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from pxg_decrypt_client_folder import (
    PXGDecryptError,
    decrypt_generic_file,
    decrypt_sprite_shard,
    process_client_folder,
)
from pxg_salsa20_8 import transform_generic_resource, transform_sprite, transform_buffer
from pxg_salsa20_8_fast import (
    native_status,
    transform_buffer_fast,
    transform_generic_resource_fast,
    transform_sprite_fast,
)


def generic_envelope(payload: bytes) -> bytes:
    return struct.pack("<II", len(payload), zlib.adler32(payload) & 0xFFFFFFFF) + payload


def make_spr(records: list[tuple[int, int, bytes]], *, encrypt: bool = True) -> bytes:
    # The four-byte shard prefix is deliberately opaque and must be preserved.
    output = bytearray(bytes.fromhex("b5f67d70"))
    for width, height, rgba in records:
        compressed = zlib.compress(rgba, 6)
        payload = transform_sprite(compressed) if encrypt else compressed
        output.extend(struct.pack("<HHI", width ^ 0xFACE, height ^ 0xFACE, len(payload) ^ 0xBABACA11))
        output.extend(payload)
    return bytes(output)


class NativeAccelerationTests(unittest.TestCase):
    def test_native_transform_matches_reference_across_block_boundaries(self):
        rng = random.Random(9917)
        key = bytes(rng.randrange(256) for _ in range(32))
        for size in (1, 2, 31, 63, 64, 65, 127, 128, 129, 4095, 4096, 4097):
            data = bytes(rng.randrange(256) for _ in range(size))
            for nonce0, nonce1 in ((0, 0), (0xDEADBEEF, size ^ 0xBABACA11)):
                with self.subTest(size=size, nonce0=nonce0, nonce1=nonce1):
                    self.assertEqual(
                        transform_buffer_fast(data, key, nonce0, nonce1),
                        transform_buffer(data, key, nonce0, nonce1),
                    )

    def test_native_wrappers_match_generic_and_sprite_reference(self):
        rng = random.Random(5521)
        for size in (8, 64, 65, 511, 4096):
            data = bytes(rng.randrange(256) for _ in range(size))
            self.assertEqual(
                transform_generic_resource_fast(data, "things.kdat"),
                transform_generic_resource(data, "things.kdat"),
            )
            self.assertEqual(transform_sprite_fast(data), transform_sprite(data))

    def test_native_backend_reports_a_mode(self):
        status = native_status()
        self.assertIn(status["mode"], ("native-c", "python-fallback"))
        self.assertIsInstance(status["available"], bool)


class GenericResourceTests(unittest.TestCase):
    def test_generic_transform_decrypts_and_validates_envelope(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = b"PXG generic resource test" * 19
            plain = generic_envelope(payload)
            encrypted = transform_generic_resource(plain, "things.kdat")
            source = root / "things.kdat"
            target = root / "out" / "things.kdat"
            source.write_bytes(encrypted)
            report = decrypt_generic_file(source, target)
            self.assertEqual(target.read_bytes(), plain)
            self.assertEqual(report["mode"], "decrypted_salsa20_8_generic")
            self.assertTrue(report["envelope_size_ok"])
            self.assertTrue(report["envelope_adler32_ok"])

    def test_already_decrypted_generic_resource_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plain = generic_envelope(b"already decrypted" * 10)
            source = root / "things.kidx"
            target = root / "out" / "things.kidx"
            source.write_bytes(plain)
            report = decrypt_generic_file(source, target)
            self.assertEqual(target.read_bytes(), plain)
            self.assertEqual(report["mode"], "already_decrypted")

    def test_invalid_generic_envelope_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "things.kdat"
            source.write_bytes(b"not a valid PXG resource" * 5)
            with self.assertRaises(PXGDecryptError):
                decrypt_generic_file(source, root / "out.kdat")


class SpriteShardTests(unittest.TestCase):
    def test_encrypted_spr_shard_round_trip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rng = random.Random(42)
            rgba_a = bytes(rng.randrange(256) for _ in range(16 * 12 * 4))
            rgba_b = bytes(rng.randrange(256) for _ in range(32 * 32 * 4))
            source = root / "things0.spr"
            target = root / "out" / "things0_decrypted.spr"
            report_path = root / "out" / "things0_report.csv"
            raw = make_spr([(16, 12, rgba_a), (32, 32, rgba_b)], encrypt=True)
            source.write_bytes(raw)
            report = decrypt_sprite_shard(source, target, report_path)
            self.assertEqual(report["layout"], "u16_xor_face_width_u16_xor_face_height_u32_xor_babaca11_size_le")
            self.assertEqual(report["records"], 2)
            self.assertEqual(report["decrypted_records"], 2)
            self.assertEqual(report["already_decrypted_records"], 0)
            self.assertEqual(target.stat().st_size, source.stat().st_size)
            decrypted = target.read_bytes()
            self.assertEqual(decrypted[:4], raw[:4])
            cursor = 4
            recovered = []
            for width, height in [(16, 12), (32, 32)]:
                stored_w, stored_h, stored_size = struct.unpack_from("<HHI", decrypted, cursor)
                w, h, size = stored_w ^ 0xFACE, stored_h ^ 0xFACE, stored_size ^ 0xBABACA11
                cursor += 8
                compressed = decrypted[cursor:cursor + size]
                cursor += size
                self.assertEqual((w, h), (width, height))
                recovered.append(zlib.decompress(compressed))
            self.assertEqual(recovered, [rgba_a, rgba_b])
            self.assertTrue(report_path.is_file())

    def test_plaintext_spr_shard_is_detected_and_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rgba = bytes((i * 13) % 256 for i in range(10 * 10 * 4))
            source = root / "things1.spr"
            target = root / "out.spr"
            report_path = root / "out.csv"
            raw = make_spr([(10, 10, rgba)], encrypt=False)
            source.write_bytes(raw)
            report = decrypt_sprite_shard(source, target, report_path)
            self.assertEqual(target.read_bytes(), raw)
            self.assertEqual(report["already_decrypted_records"], 1)
            self.assertEqual(report["decrypted_records"], 0)

    def test_invalid_spr_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "things0.spr"
            source.write_bytes(struct.pack("<I", 1) + b"\xff" * 8 + b"bad")
            with self.assertRaises(PXGDecryptError):
                decrypt_sprite_shard(source, root / "out.spr", root / "report.csv")


class FolderPipelineTests(unittest.TestCase):
    def test_full_client_folder_pipeline(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            client = base / "PXG"
            things = client / "assets" / "things"
            things.mkdir(parents=True)
            for name in ("things.kdat", "things.kidx"):
                plain = generic_envelope((name + " payload").encode("ascii") * 30)
                (things / name).write_bytes(transform_generic_resource(plain, name))
            rng = random.Random(7)
            rgba = bytes(rng.randrange(256) for _ in range(8 * 9 * 4))
            (things / "things0.spr").write_bytes(make_spr([(8, 9, rgba)], encrypt=True))
            output = base / "PXG_DECRYPTED"
            messages = []
            manifest = process_client_folder(client, output, messages.append)
            self.assertTrue(manifest["summary"]["all_k_resources_valid"])
            self.assertTrue(manifest["summary"]["all_sprites_valid"])
            self.assertEqual(manifest["summary"]["sprite_records"], 1)
            self.assertTrue((output / "Saidas" / "pxg_kdat_decrypted" / "things.kdat").is_file())
            self.assertTrue((output / "Saidas" / "pxg_kdat_decrypted" / "things.kidx").is_file())
            self.assertTrue((output / "Saidas" / "pxg_sprite_decrypted" / "things0_decrypted.spr").is_file())
            self.assertTrue((output / "pxg_decryption_manifest.json").is_file())
            saved = json.loads((output / "pxg_decryption_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["summary"]["sprite_shards"], 1)

    def test_multiple_resource_directories_are_not_silently_selected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for rel in ("one/assets/things", "two/assets/things"):
                folder = root / rel
                folder.mkdir(parents=True)
                (folder / "things.kdat").write_bytes(b"x")
                (folder / "things.kidx").write_bytes(b"x")
                (folder / "things0.spr").write_bytes(b"x")
            from pxg_decrypt_client_folder import find_resource_directory
            with self.assertRaises(PXGDecryptError):
                find_resource_directory(root)


    def test_existing_output_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            client = base / "PXG"
            things = client / "assets" / "things"
            things.mkdir(parents=True)
            for name in ("things.kdat", "things.kidx"):
                plain = generic_envelope((name + " payload").encode("ascii"))
                (things / name).write_bytes(transform_generic_resource(plain, name))
            rgba = bytes([10, 20, 30, 255] * 4)
            (things / "things0.spr").write_bytes(make_spr([(2, 2, rgba)], encrypt=True))
            output = base / "results"
            output.mkdir()
            sentinel = output / "keep.txt"
            sentinel.write_text("preserve", encoding="utf-8")
            with self.assertRaises(PXGDecryptError):
                process_client_folder(client, output)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "preserve")

    def test_output_inside_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            things = root / "assets" / "things"
            things.mkdir(parents=True)
            for name in ("things.kdat", "things.kidx"):
                (things / name).write_bytes(b"x")
            (things / "things0.spr").write_bytes(b"x")
            with self.assertRaises(PXGDecryptError):
                process_client_folder(root, root / "assets" / "things" / "output")


if __name__ == "__main__":
    unittest.main()