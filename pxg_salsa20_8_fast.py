#!/usr/bin/env python3
"""Optional native acceleration for PXG Salsa20/8; Python fallback is exact."""
from __future__ import annotations

import ctypes
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from pxg_salsa20_8 import SPRITE_KEY, key_from_basename, transform_buffer

_C_SOURCE = r"""
#include <stdint.h>
#include <stddef.h>
#include <string.h>
static uint32_t ld32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static void st32(uint8_t *p, uint32_t v) {
    p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8); p[2]=(uint8_t)(v>>16); p[3]=(uint8_t)(v>>24);
}
static uint32_t rol(uint32_t x, unsigned n) { return (x<<n) | (x>>(32-n)); }
static void block(const uint32_t base[16], uint64_t index, uint8_t out[64]) {
    uint32_t s[16], x[16]; uint64_t ctr=(uint64_t)base[8] | ((uint64_t)base[9]<<32); size_t i;
    ctr+=index; memcpy(s,base,sizeof(s)); s[8]=(uint32_t)ctr; s[9]=(uint32_t)(ctr>>32); memcpy(x,s,sizeof(x));
    for(i=0;i<4;i++) {
        x[4]^=rol(x[0]+x[12],7); x[8]^=rol(x[4]+x[0],9); x[12]^=rol(x[8]+x[4],13); x[0]^=rol(x[12]+x[8],18);
        x[9]^=rol(x[5]+x[1],7); x[13]^=rol(x[9]+x[5],9); x[1]^=rol(x[13]+x[9],13); x[5]^=rol(x[1]+x[13],18);
        x[14]^=rol(x[10]+x[6],7); x[2]^=rol(x[14]+x[10],9); x[6]^=rol(x[2]+x[14],13); x[10]^=rol(x[6]+x[2],18);
        x[3]^=rol(x[15]+x[11],7); x[7]^=rol(x[3]+x[15],9); x[11]^=rol(x[7]+x[3],13); x[15]^=rol(x[11]+x[7],18);
        x[1]^=rol(x[0]+x[3],7); x[2]^=rol(x[1]+x[0],9); x[3]^=rol(x[2]+x[1],13); x[0]^=rol(x[3]+x[2],18);
        x[6]^=rol(x[5]+x[4],7); x[7]^=rol(x[6]+x[5],9); x[4]^=rol(x[7]+x[6],13); x[5]^=rol(x[4]+x[7],18);
        x[11]^=rol(x[10]+x[9],7); x[8]^=rol(x[11]+x[10],9); x[9]^=rol(x[8]+x[11],13); x[10]^=rol(x[9]+x[8],18);
        x[12]^=rol(x[15]+x[14],7); x[13]^=rol(x[12]+x[15],9); x[14]^=rol(x[13]+x[12],13); x[15]^=rol(x[14]+x[13],18);
    }
    for(i=0;i<16;i++) st32(out+i*4,x[i]+s[i]);
}
int pxg_salsa20_8_xor(uint8_t *data, uint64_t length, const uint8_t key[32], uint32_t n0, uint32_t n1) {
    static const uint32_t sigma[4]={0x61707865u,0x3320646eu,0x79622d32u,0x6b206574u};
    uint32_t s[16]; uint64_t rem=length&63u, full=length-rem, off; uint8_t stream[64]; size_t i;
    if ((length && !data) || !key) return -1;
    s[0]=sigma[0]; for(i=0;i<4;i++) s[1+i]=ld32(key+i*4);
    s[5]=sigma[1]; s[6]=n0; s[7]=n1; s[8]=0; s[9]=0; s[10]=sigma[2];
    for(i=0;i<4;i++) s[11+i]=ld32(key+(i+4)*4); s[15]=sigma[3];
    for(off=0;off<full;off+=64) { block(s,off/64,stream); for(i=0;i<64;i++) data[off+i]^=stream[i]; }
    if(rem) { block(s,full/64,stream); for(i=0;i<(size_t)rem;i++) data[i]^=stream[i]; }
    return 0;
}
"""

_LOCK = threading.Lock()
_LIBRARY = None
_ATTEMPTED = False
_ERROR = ""

def _compile_library():
    digest = hashlib.sha256(_C_SOURCE.encode("utf-8")).hexdigest()[:16]
    tag = f"{digest}_{platform.system().lower()}_{platform.machine().lower()}"
    cache = Path(tempfile.gettempdir()) / "pokesprdat_native" / tag
    cache.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        output = cache / "pxg_salsa20_8.dll"
    elif sys.platform == "darwin":
        output = cache / "libpxg_salsa20_8.dylib"
    else:
        output = cache / "libpxg_salsa20_8.so"
    if output.is_file() and output.stat().st_size:
        return output
    source = cache / "pxg_salsa20_8.c"
    source.write_text(_C_SOURCE, encoding="utf-8")
    if os.name == "nt":
        base = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        vswhere = base / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
        if vswhere.is_file():
            found = subprocess.run([str(vswhere), "-latest", "-products", "*", "-requires",
                "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                capture_output=True, text=True, timeout=15, check=False)
            install = found.stdout.strip() if found.returncode == 0 else ""
            vcvars = Path(install) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat" if install else None
            if vcvars and vcvars.is_file():
                cmd = f'call "{vcvars}" >nul && cl /nologo /O2 /LD "{source}" /Fe:"{output}"'
                result = subprocess.run(["cmd.exe", "/d", "/s", "/c", cmd], cwd=cache,
                    capture_output=True, text=True, timeout=90, check=False)
                if result.returncode == 0 and output.is_file():
                    return output
    errors = []
    for name in ("cc", "gcc", "clang", "cl"):
        compiler = shutil.which(name)
        if not compiler:
            continue
        leaf = Path(compiler).name.casefold()
        if leaf in ("cl", "cl.exe"):
            command = [compiler, "/nologo", "/O2", "/LD", str(source), f"/Fe:{output}"]
        elif os.name == "nt":
            command = [compiler, "-O3", "-shared", str(source), "-o", str(output)]
        elif sys.platform == "darwin":
            command = [compiler, "-O3", "-dynamiclib", str(source), "-o", str(output)]
        else:
            command = [compiler, "-O3", "-fPIC", "-shared", str(source), "-o", str(output)]
        try:
            result = subprocess.run(command, cwd=cache, capture_output=True, text=True, timeout=90, check=False)
            if result.returncode == 0 and output.is_file() and output.stat().st_size:
                return output
            errors.append(f"{compiler}: {result.stderr[-500:]}")
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append(f"{compiler}: {exc}")
    raise RuntimeError("No C compiler available for PXG acceleration: " + " | ".join(errors))

def _library():
    global _LIBRARY, _ATTEMPTED, _ERROR
    if _ATTEMPTED:
        return _LIBRARY
    with _LOCK:
        if _ATTEMPTED:
            return _LIBRARY
        _ATTEMPTED = True
        if os.environ.get("PXG_DISABLE_NATIVE_SALSA") == "1":
            _ERROR = "disabled by PXG_DISABLE_NATIVE_SALSA=1"
            return None
        try:
            lib = ctypes.CDLL(str(_compile_library()))
            fn = lib.pxg_salsa20_8_xor
            ptr = ctypes.POINTER(ctypes.c_uint8)
            fn.argtypes = [ptr, ctypes.c_uint64, ptr, ctypes.c_uint32, ctypes.c_uint32]
            fn.restype = ctypes.c_int
            _LIBRARY = lib
        except Exception as exc:
            _ERROR = str(exc)
        return _LIBRARY

def native_status():
    lib = _library()
    return {"available": lib is not None, "mode": "native-c" if lib is not None else "python-fallback", "error": _ERROR}

def transform_buffer_fast(data: bytes, key: bytes, nonce0: int = 0, nonce1: int = 0) -> bytes:
    if len(key) != 32:
        raise ValueError("Salsa20/8 key must be exactly 32 bytes.")
    if not data:
        return b""
    lib = _library()
    if lib is None:
        return transform_buffer(data, key, nonce0, nonce1)
    result = bytearray(data)
    buf = (ctypes.c_uint8 * len(result)).from_buffer(result)
    key_buf = (ctypes.c_uint8 * 32).from_buffer_copy(key)
    code = lib.pxg_salsa20_8_xor(buf, len(result), key_buf, nonce0, nonce1)
    if code:
        raise RuntimeError(f"Native Salsa20/8 failed: {code}")
    return bytes(result)

def transform_generic_resource_fast(data: bytes, basename: str) -> bytes:
    return transform_buffer_fast(data, key_from_basename(basename))

def transform_sprite_fast(data: bytes) -> bytes:
    return transform_buffer_fast(data, SPRITE_KEY, 0xDEADBEEF,
                                 (len(data) ^ 0xBABACA11) & 0xffffffff)
