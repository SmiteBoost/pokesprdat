#!/usr/bin/env python3
"""Build a 185-case native ThingType parser evidence matrix."""
from __future__ import annotations
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

PARSER_RVA = 0x28ECD0
CONTINUE_RVA = 0x28EEB0
IMAGE_BASE = 0x140000000
HELPERS = {0x46FFB0:"U8",0x470070:"U16",0x470130:"U32",0x470240:"U64",0x470320:"STR_U16LEN",0x46FF70:"SKIP"}
TARGET_CONTRACT = {
    0:("Ground speed","U16"),8:("Writable","U16"),9:("WritableOnce","U16"),
    10:("FluidContainer","no payload"),22:("Light","U16x2"),25:("Displacement","U16x2"),
    26:("Elevation","U16"),29:("MinimapColor","U16"),30:("LensHelp","U16"),
    33:("Cloth","U16"),34:("Market","variable"),35:("DefaultAction","U16"),
    101:("Opacity","no payload"),253:("FloorChange","no payload"),254:("Usable","no payload")
}
NATIVE_SEMANTICS = {
    22:"Light",25:"Displacement",26:"Elevation",
    29:"MinimapColor (strong target-contract match)",
    100:"Opacity (U8 scaled by 0.01 at ThingType +0x8C)",
    104:"Unidentified two-U16 field pair at ThingType +0x5C/+0x60",
    115:"SoundData",116:"string-to-string map",
    117:"ThingAnimationTypes plus vector<string>",144:"MarketData",
    161:"Shadow",162:"FadeVisibility",164:"Animation",
    171:"vector<tuple<uint8,uint32>> plus vector<string>",
    172:"vector<string>",181:"list<pair<CollisionRect,uint8>>",
    182:"DayCycleTransition"
}

def read_csv(path):
    with Path(path).open("r",newline="",encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def as_int(value):
    try:
        if value in (None,""): return None
        return int(value,0) if isinstance(value,str) and value.lower().startswith("0x") else int(value)
    except (TypeError,ValueError):
        return None

def immediate_rva(operands):
    m=re.search(r"0x([0-9a-fA-F]+)",operands)
    if not m: return None
    v=int(m.group(1),16)
    return v-IMAGE_BASE if IMAGE_BASE <= v < IMAGE_BASE+0x10000000 else None

def successors(item,nxt,by):
    m=item["mnemonic"]; t=immediate_rva(item["operands"])
    if m in {"ret","retq","ud2","int3"}: return []
    if m=="jmp": return [t] if t in by else []
    if (m.startswith("j") and m!="jmp") or m.startswith("loop"):
        return [v for v in (t,nxt) if v in by]
    return [nxt] if nxt in by else []

def fingerprint(start,instructions):
    by={int(x["rva"]):x for x in instructions}
    ordered=sorted(by)
    next_by={r:(ordered[i+1] if i+1<len(ordered) else None) for i,r in enumerate(ordered)}
    pending=[start]; seen=set(); calls=[]; indirect=set()
    while pending:
        r=pending.pop()
        if r==CONTINUE_RVA or r in seen or r not in by: continue
        seen.add(r); x=by[r]
        if x["mnemonic"]=="call":
            t=immediate_rva(x["operands"])
            if t in HELPERS: calls.append(HELPERS[t])
            elif t is None or "ptr [" in x["operands"]: indirect.add(r)
        pending.extend(reversed(successors(x,next_by[r],by)))
    c=Counter(calls)
    fp=",".join("{}x{}".format(n,c[n]) for n in ("U8","U16","U32","U64","STR_U16LEN","SKIP") if c[n])
    return fp,len(seen),len(indirect)

def short_type(name):
    if "holder<std::map<" in name: return "holder<map<string,string>>"
    if "holder<std::vector<std::__cxx11::basic_string" in name: return "holder<vector<string>>"
    if "holder<std::vector<std::tuple<unsigned char, unsigned int>" in name: return "holder<vector<tuple<u8,u32>>>"
    if "holder<std::__cxx11::list<std::pair<CollisionRect, unsigned char>" in name: return "holder<list<pair<CollisionRect,u8>>>"
    return name.replace("stdext::any::","")

def build(dispatch,instructions,rtti,candidates,joined):
    holders=defaultdict(set)
    for x in rtti.get("rows",[]):
        for case in x.get("native_case_values",[]): holders[int(case)].add(short_type(x.get("demangled_name","")))
    aliases=Counter(as_int(x.get("target_rva")) for x in dispatch)
    cand=defaultdict(list); hits=defaultdict(list)
    for x in candidates:
        if as_int(x.get("exact_gap_tail"))==1 and as_int(x.get("native_case")) is not None:
            cand[as_int(x["native_case"])].append(x)
    for x in joined:
        if as_int(x.get("native_case")) is not None: hits[as_int(x["native_case"])].append(x)
    out=[]
    for d in dispatch:
        case=as_int(d["case_value"]); target=as_int(d["target_rva"])
        fp,visited,indirect=fingerprint(target,instructions)
        c=cand[case]; h=hits[case]
        exact=sum(x.get("native_match_type")=="EXACT_SINGLE_GROUP_MATCH" for x in h)
        ambiguous=sum(x.get("native_match_type")=="AMBIGUOUS_SINGLE_GROUP_MATCH" for x in h)
        ids=sorted({x.get("native_thingtype_id","") for x in h if x.get("native_thingtype_id")},key=lambda v:int(v))
        values=Counter((x.get("payload_u16_0") or x.get("payload_u8_0") or "") for x in h)
        values.pop("",None)
        target_name,target_payload=TARGET_CONTRACT.get(case,("",""))
        out.append({
            "case_value":case,"candidate_tag_same_number":"0x{:04X}".format(case),
            "target_rva":"0x{:06X}".format(target),"target_alias_count":aliases[target],
            "reader_fingerprint":fp,"reachable_instruction_count":visited,"indirect_call_count":indirect,
            "native_holder_types":"; ".join(sorted(holders[case])),
            "native_semantic_label":NATIVE_SEMANTICS.get(case,""),
            "target_contract_same_numeric_id":target_name,"target_contract_payload":target_payload,
            "exact_tail_candidate_rows":len(c),"candidate_object_count":len({x.get("object_index") for x in c}),
            "joined_rows":len(h),"joined_exact_rows":exact,"joined_ambiguous_rows":ambiguous,
            "joined_thingtype_ids":";".join(ids),
            "joined_payload_u16_0_distribution":"; ".join("{}:{}".format(k,v) for k,v in values.most_common(8))
        })
    return out

def self_test():
    ins=[{"rva":0x28EEE8,"mnemonic":"call","operands":"0x140470070"},
         {"rva":0x28EEEB,"mnemonic":"jmp","operands":"0x14028eeb0"},
         {"rva":0x28EEB0,"mnemonic":"ret","operands":""}]
    fp,n,ind=fingerprint(0x28EEE8,ins)
    assert (fp,n,ind)==("U16x1",2,0)
    d=[{"case_value":"29","target_rva":"0x28eee8"}]
    r={"rows":[{"demangled_name":"holder<uint16>","native_case_values":[29]}]}
    c=[{"native_case":"29","exact_gap_tail":"1","object_index":"7"}]
    h=[{"native_case":"29","native_match_type":"EXACT_SINGLE_GROUP_MATCH","native_thingtype_id":"100","payload_u16_0":"215"}]
    row=build(d,ins,r,c,h)[0]
    assert row["native_holder_types"]=="holder<uint16>" and row["joined_exact_rows"]==1

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("dispatch-csv","functions-json","rtti-json","candidate-csv","joined-crosswalk-csv","output-csv","report"):
        p.add_argument("--"+n,type=Path)
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:
        self_test(); print("native case matrix self-test: PASS"); return
    required=(a.dispatch_csv,a.functions_json,a.rtti_json,a.candidate_csv,a.joined_crosswalk_csv,a.output_csv,a.report)
    if not all(required): p.error("all input/output paths are required unless --self-test is used")
    dispatch=read_csv(a.dispatch_csv)
    functions=json.loads(a.functions_json.read_text(encoding="utf-8"))
    fn=next((x for x in functions if int(x["begin_rva"])==PARSER_RVA),None)
    if fn is None: raise SystemExit("native ThingType parser function not found")
    matrix=build(dispatch,fn["instructions"],json.loads(a.rtti_json.read_text(encoding="utf-8")),
                 read_csv(a.candidate_csv),read_csv(a.joined_crosswalk_csv))
    a.output_csv.parent.mkdir(parents=True,exist_ok=True)
    with a.output_csv.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(matrix[0])); w.writeheader(); w.writerows(matrix)
    groups=defaultdict(list)
    for x in matrix: groups[x["reader_fingerprint"] or "(no direct reader)"].append(x["case_value"])
    lines=["# Native ThingType parser: 185-case evidence matrix","","Date: 2026-12-24","",
      "Combines switch dispatch, reachable stream-reader calls, RTTI holder types, fixed-width KDAT gap-tail candidates and the partial native ThingType/KDAT group join.","",
      "## Coverage","",
      "- Native switch cases: {}".format(len(matrix)),
      "- Distinct handler targets: {}".format(len({x["target_rva"] for x in matrix})),
      "- Cases with RTTI holder types: {}".format(sum(bool(x["native_holder_types"]) for x in matrix)),
      "- Cases with exact-tail KDAT candidates: {}".format(sum(x["exact_tail_candidate_rows"]>0 for x in matrix)),
      "- Cases with native ThingType/KDAT joined rows: {}".format(sum(x["joined_rows"]>0 for x in matrix)),"",
      "## Reader fingerprint groups","","| Reachable reader calls | Cases |","|---|---:|"]
    for fp,ids in sorted(groups.items(),key=lambda z:(-len(z[1]),z[0])):
        lines.append("| {} | {} |".format(fp,", ".join(map(str,ids))))
    lines += ["","## Cases with native semantic/type evidence","","| Case | Native semantic | Reader | Holder | Exact-tail candidates | Joined exact/ambiguous |","|---:|---|---|---|---:|---:|"]
    for x in matrix:
        if x["native_semantic_label"]:
            lines.append("| {} | {} | {} | {} | {} | {}/{} |".format(
                x["case_value"],x["native_semantic_label"],x["reader_fingerprint"],
                x["native_holder_types"] or "direct ThingType fields",x["exact_tail_candidate_rows"],
                x["joined_exact_rows"],x["joined_ambiguous_rows"]))
    lines += ["","## Interpretation limits","",
      "- Reader fingerprints are control-flow reachability summaries, not full payload grammars.",
      "- RTTI holder types identify C++ storage types, not property names by themselves.",
      "- Same-number KDAT tags and fixed-width gap-tail matches are candidates, not a sequential KDAT parser proof.",
      "- The native ThingType snapshot is partial; no-join cases are not negative evidence.",
      "- Target 10.98 names in the CSV are the contract at the same numeric ID, not proof that PXG native IDs always share that namespace.",
      "- No case is automatically promoted to the production DAT writer.","",
      "## Reproduction","","Run py pxg_build_native_case_matrix.py --self-test and supply the five input files from the native PE and KDAT Actions artifacts.","",
      "CSV: {}".format(a.output_csv.as_posix()),""]
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text("\n".join(lines),encoding="utf-8")
    print("\n".join(lines[:24]))

if __name__=="__main__":
    main()
