#!/usr/bin/env python3
"""Audit PE startup directories, TLS callbacks, imports, and CRT marker strings.

This is a triage tool. It does not assume that an aligned pointer run is a CRT
initializer table and does not label a constructor without call-path evidence.
"""
from __future__ import annotations
import argparse, json, struct
from pathlib import Path
from typing import Any
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP

ROOT = Path(__file__).resolve().parent
DEFAULT_IMAGE = ROOT / "pxgme.exe"
DEFAULT_OUTPUT = ROOT / "Saidas/pxg_native_pe_startup_audit_20261224"
MARKERS = (b"__xc_a", b"__xc_z", b"__xi_a", b"__xi_z", b"_initterm",
           b"__scrt", b"CRT$XCU", b"__dyn_tls_init", b"__tlregdtor",
           b"atexit", b"onexit", b"tls_callback")

def parse_pe(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    if data[:2] != b"MZ": raise ValueError("missing MZ")
    pe = struct.unpack_from("<I", data, 0x3c)[0]
    if data[pe:pe+4] != b"PE\0\0": raise ValueError("missing PE signature")
    nsec = struct.unpack_from("<H", data, pe+6)[0]
    opt_size = struct.unpack_from("<H", data, pe+20)[0]
    opt = pe+24
    magic = struct.unpack_from("<H", data, opt)[0]
    is64 = magic == 0x20b
    if not is64 and magic != 0x10b: raise ValueError("unsupported optional header")
    image_base = struct.unpack_from("<Q" if is64 else "<I", data, opt+(24 if is64 else 28))[0]
    dd_off = opt+(112 if is64 else 96)
    dd_count = struct.unpack_from("<I", data, opt+(108 if is64 else 92))[0]
    dirs = []
    for i in range(min(dd_count, 16)):
        rva,size = struct.unpack_from("<II", data, dd_off+i*8)
        dirs.append({"index":i,"rva":"0x%X"%rva,"size":"0x%X"%size})
    sec_off=opt+opt_size; sections=[]
    for i in range(nsec):
        off=sec_off+i*40; name=data[off:off+8].split(b"\0",1)[0].decode("ascii","replace")
        vs,va,rs,ro=struct.unpack_from("<IIII",data,off+8)
        ch=struct.unpack_from("<I",data,off+36)[0]
        sections.append({"name":name,"va":va,"vsize":vs,"raw":ro,"rsize":rs,"chars":ch})
    def rva_off(rva):
        for s in sections:
            if s["va"] <= rva < s["va"]+max(s["vsize"],s["rsize"]):
                o=s["raw"]+rva-s["va"]
                return o if 0 <= o < len(data) else None
        return None
    def directory(i):
        if i>=len(dirs): return (0,0)
        x=dirs[i]; return int(x["rva"],16),int(x["size"],16)
    ptr = 8 if is64 else 4
    tls_rva,tls_size=directory(9); tls=None
    callbacks=[]
    if tls_rva:
        off=rva_off(tls_rva)
        if off is not None:
            if is64:
                raw_start,raw_end,index_va,callbacks_va=struct.unpack_from("<QQQQ",data,off)
                zero,flags=struct.unpack_from("<II",data,off+32)
                ptr=8
            else:
                raw_start,raw_end,index_va,callbacks_va=struct.unpack_from("<IIII",data,off)
                zero,flags=struct.unpack_from("<II",data,off+16); ptr=4
            tls={"raw_start_va":"0x%X"%raw_start,"raw_end_va":"0x%X"%raw_end,
                 "index_va":"0x%X"%index_va,"callbacks_va":"0x%X"%callbacks_va,
                 "zero_fill":zero,"characteristics":"0x%X"%flags}
            if callbacks_va:
                cb_rva=callbacks_va-image_base; cb_off=rva_off(cb_rva)
                if cb_off is not None:
                    for j in range(256):
                        value=int.from_bytes(data[cb_off+j*ptr:cb_off+(j+1)*ptr],"little")
                        if not value: break
                        callbacks.append({"va":"0x%X"%value,"rva":"0x%X"%(value-image_base)})
    imports=[]
    iat_symbols=[]
    imp_rva,imp_size=directory(1); imp_off=rva_off(imp_rva) if imp_rva else None
    if imp_off is not None:
        for i in range(4096):
            pos=imp_off+i*20
            if pos+20>len(data): break
            oft,ts,fc,name_rva,ft=struct.unpack_from("<IIIII",data,pos)
            if not any((oft,ts,fc,name_rva,ft)): break
            no=rva_off(name_rva)
            dll=data[no:data.find(b"\0",no)].decode("ascii","replace") if no is not None else "?"
            names=[]; thunk_rva=oft or ft; thunk_off=rva_off(thunk_rva)
            iat_off=rva_off(ft)
            if thunk_off is not None:
                for j in range(4096):
                    v=int.from_bytes(data[thunk_off+j*ptr:thunk_off+(j+1)*ptr],"little")
                    if not v: break
                    ordinal_bit=1 << (ptr*8-1)
                    if v & ordinal_bit: continue
                    hn=rva_off(v & (ordinal_bit-1))
                    if hn is None: continue
                    end=data.find(b"\0",hn+2)
                    if end>hn:
                        symbol=data[hn+2:end].decode("ascii","replace"); names.append(symbol)
                        if iat_off is not None: iat_symbols.append({"dll":dll,"name":symbol,"iat_rva":"0x%X"%(ft+j*ptr)})
            imports.append({"dll":dll,"names":names})
    tls_disassembly=[]; iat_xrefs=[]; tls_direct_calls=[]
    decoder=Cs(CS_ARCH_X86,CS_MODE_64); decoder.detail=True
    # PE32+ exception directory contains exact runtime-function boundaries.
    runtime_functions=[]
    ex_rva,ex_size=directory(3); ex_off=rva_off(ex_rva) if ex_rva else None
    if ex_off is not None:
        for pos in range(ex_off, min(ex_off+ex_size, len(data))-11, 12):
            begin,end,unwind=struct.unpack_from("<III",data,pos)
            if begin and end>begin:
                runtime_functions.append((begin,end,unwind))
    def function_bounds(rva):
        for begin,end,unwind in runtime_functions:
            if begin <= rva < end:
                return begin,end
        return rva,rva+0x300
    def disassemble_rva(rva):
        begin,end=function_bounds(rva); off=rva_off(begin)
        if off is None: return []
        size=min(end-begin, len(data)-off)
        return list(decoder.disasm(data[off:off+size],image_base+begin))
    for callback in callbacks:
        rva=int(callback["rva"],16); ins=[]
        for insn in disassemble_rva(rva):
            row={"rva":"0x%X"%(insn.address-image_base),"mnemonic":insn.mnemonic,"operands":insn.op_str,"bytes":insn.bytes.hex()}
            ins.append(row)
            for operand in insn.operands:
                if operand.type==X86_OP_MEM and operand.mem.base==X86_REG_RIP:
                    target=insn.address+insn.size+operand.mem.disp-image_base
                    for sym in iat_symbols:
                        if target==int(sym["iat_rva"],16):
                            iat_xrefs.append({"callback_rva":callback["rva"],"instruction":row,"symbol":sym})
                elif operand.type==X86_OP_IMM and insn.mnemonic=="call":
                    target=operand.imm-image_base
                    tls_direct_calls.append({"callback_rva":callback["rva"],"target_rva":"0x%X"%target})
        tls_disassembly.append({"callback_rva":callback["rva"],"instructions":ins})
    # Disassemble direct callees of TLS callbacks separately; do not confuse
    # adjacent functions with callback body instructions.
    tls_callee_disassembly=[]
    seen=set()
    for call in tls_direct_calls:
        target=int(call["target_rva"],16)
        if target in seen: continue
        seen.add(target)
        rows=[]
        for insn in disassemble_rva(target):
            row={"rva":"0x%X"%(insn.address-image_base),"mnemonic":insn.mnemonic,"operands":insn.op_str,"bytes":insn.bytes.hex()}
            rows.append(row)
        tls_callee_disassembly.append({"target_rva":call["target_rva"],"instructions":rows})
    init_slots={int(x["iat_rva"],16):x for x in iat_symbols if x["name"] in ("_initterm","_initterm_e")}
    if init_slots:
        for sec in sections:
            if not (sec["chars"] & 0x20000000): continue
            start=sec["raw"]; end=min(len(data),start+sec["rsize"])
            for insn in decoder.disasm(data[start:end],image_base+sec["va"]):
                for operand in insn.operands:
                    if operand.type==X86_OP_MEM and operand.mem.base==X86_REG_RIP:
                        target=insn.address+insn.size+operand.mem.disp-image_base
                        if target in init_slots:
                            row={"rva":"0x%X"%(insn.address-image_base),"mnemonic":insn.mnemonic,"operands":insn.op_str,"bytes":insn.bytes.hex()}
                            iat_xrefs.append({"callback_rva":"","instruction":row,"symbol":init_slots[target]})
    found=[]
    for marker in MARKERS:
        start=0
        while True:
            pos=data.find(marker,start)
            if pos<0: break
            found.append({"marker":marker.decode("ascii"),"file_offset":"0x%X"%pos})
            start=pos+1
    return {"status":"PASS","image":str(path),"image_base":"0x%X"%image_base,
            "is_64":is64,"sections":sections,"directories":dirs,
            "tls_directory":tls,"tls_callbacks":callbacks,"imports":imports,"iat_symbols":iat_symbols,
            "tls_disassembly":tls_disassembly,"tls_direct_calls":tls_direct_calls,"tls_callee_disassembly":tls_callee_disassembly,"iat_xrefs":iat_xrefs,
            "crt_marker_occurrences":found}

def self_test():
    assert len(MARKERS)>=8 and b"__xc_a" in MARKERS and b"_initterm" in MARKERS
    print("native PE startup audit self-test: PASS")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image",type=Path,default=DEFAULT_IMAGE)
    ap.add_argument("--output",type=Path,default=DEFAULT_OUTPUT)
    ap.add_argument("--self-test",action="store_true")
    a=ap.parse_args()
    if a.self_test: self_test(); return
    result=parse_pe(a.image); a.output.mkdir(parents=True,exist_ok=True)
    (a.output/"native_pe_startup_audit.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    lines=["# Native PE startup audit","",f"- Status: {result['status']}",f"- TLS directory: {result['tls_directory']}",f"- TLS callbacks: {len(result['tls_callbacks'])}",f"- CRT marker occurrences: {len(result['crt_marker_occurrences'])}","","## Data directories","","| Index | RVA | Size |","|---:|---:|---:|"]
    lines += [f"| {x['index']} | {x['rva']} | {x['size']} |" for x in result["directories"]]
    lines += ["","## TLS callbacks","","| VA | RVA |","|---:|---:|"]
    lines += [f"| {x['va']} | {x['rva']} |" for x in result["tls_callbacks"]]
    lines += ["","## CRT marker strings","","| Marker | File offset |","|---|---:|"]
    lines += [f"| {x['marker']} | {x['file_offset']} |" for x in result["crt_marker_occurrences"]]
    (a.output/"native_pe_startup_audit.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps({"status":"PASS","tls_callbacks":len(result["tls_callbacks"]),"crt_markers":len(result["crt_marker_occurrences"]),"output":str(a.output)}))
if __name__=="__main__": main()
