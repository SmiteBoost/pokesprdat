#!/usr/bin/env python3
"""Compatibility entry point for the corrected physical-boundary exporter.

The former implementation depended on the superseded global-pointer CSV with
113,646 rows and 43,321 groups. Run this corrected exporter instead:
    py pxg_export_corrected_kdat_sprite_refs.py
"""
from __future__ import annotations

from pxg_export_corrected_kdat_sprite_refs import main


if __name__ == "__main__":
    raise SystemExit(main())
