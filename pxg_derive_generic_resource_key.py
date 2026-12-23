#!/usr/bin/env python3
"""Derive the generic PXG K-resource Salsa20/8 key from a resource basename.

The native generic-resource path hashes the basename with SHA-256, converts
the digest to lowercase hexadecimal, and uses the first 32 ASCII hex bytes.
This helper derives the key only; it does not decrypt the resource.
"""

from __future__ import annotations

import argparse
import hashlib
import sys


def basename_from_path(value: str) -> str:
    """Extract the final path component for either Windows or POSIX paths."""
    normalized = value.replace("\\", "/").rstrip("/")
    return normalized.rsplit("/", 1)[-1]


def derive_key(value: str) -> tuple[str, str, str]:
    """Return (basename, full_sha256_hex, 32-character_ascii_key)."""
    basename = basename_from_path(value)
    if not basename:
        raise ValueError("The resource path must contain a filename.")

    digest = hashlib.sha256(basename.encode("utf-8")).hexdigest()
    return basename, digest, digest[:32]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Derive the generic PXG K-resource SHA-256 basename key."
    )
    parser.add_argument("resource_path", help="Resource path or basename")
    args = parser.parse_args()

    try:
        basename, digest, key = derive_key(args.resource_path)
    except (UnicodeEncodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(f"basename: {basename}")
    print(f"sha256:   {digest}")
    print(f"key:      {key}")
    print(f"key_len:  {len(key)} ASCII bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
