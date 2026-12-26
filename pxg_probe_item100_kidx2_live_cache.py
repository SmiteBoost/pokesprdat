#!/usr/bin/env python3
"""Read-only PXG live probe for the Item ThingType 100 / resolver input 2.

Attach to a running pxgme.exe after the client has loaded its resources.
The agent only reads process memory; it installs no hooks and calls no native
game function. It records the per-ThingType cache slot and the normalized
resolver-ID-to-SPR mapping used by 0x29D2F0 / fallback 0x29C9F0.

Do not compare these resolver IDs directly with row numbers in the raw
things.kidx pointer table; the identifier domains are not interchangeable.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from pathlib import Path
from typing import Any

DEFAULT_PROCESS = "pxgme.exe"
DEFAULT_GLOBAL_RVA = 0x1178970
DEFAULT_THINGTYPE_ID = 100
DEFAULT_CATEGORY = 0
DEFAULT_KIDX = 2

AGENT = r"""
'use strict';

function isReadable(address, size) {
    try {
        if (address.isNull()) return false;
        const range = Process.findRangeByAddress(address);
        if (!range || range.protection.indexOf('r') < 0) return false;
        const end = address.add(size);
        return end.compare(range.base.add(range.size)) <= 0;
    } catch (_) {
        return false;
    }
}

function readPointer(address) {
    if (!isReadable(address, Process.pointerSize))
        throw new Error('unreadable pointer at ' + address);
    return address.readPointer();
}

function readU32(address) {
    if (!isReadable(address, 4))
        throw new Error('unreadable U32 at ' + address);
    return address.readU32();
}

function readU64Number(address) {
    if (!isReadable(address, 8))
        throw new Error('unreadable U64 at ' + address);
    return address.readU64().toNumber();
}

function ptrText(value) {
    return value.isNull() ? '0x0' : value.toString();
}

function vectorCount(begin, end, stride) {
    if (begin.isNull() || end.isNull()) return null;
    const bytes = end.sub(begin).toInt32();
    if (bytes < 0 || bytes % stride !== 0) return null;
    return bytes / stride;
}

function findCacheNode(manager, category, thingTypeId) {
    const slot = manager.add(0x60 + category * 0x38);
    const bucketArray = readPointer(slot);
    const bucketCount = readU64Number(slot.add(8));
    // The collision-list head is at manager + category*0x38 + 0x70,
    // i.e. 0x10 bytes after the bucket-array pointer at slot + 0x00.
    const listWrapper = readPointer(slot.add(0x10));
    const listMode = readPointer(slot.add(0x18)).isNull();

    const result = {
        slot: ptrText(slot),
        bucket_array: ptrText(bucketArray),
        bucket_count: bucketCount,
        list_wrapper: ptrText(listWrapper),
        lookup_mode: listMode ? 'linked_list' : 'hash_buckets',
        found: false,
        search_path: null,
        node: '0x0',
        traversed: 0
    };

    function walk(wrapper, path) {
        if (wrapper.isNull()) return null;
        let node = readPointer(wrapper);
        let traversed = 0;
        while (!node.isNull() && traversed < 100000) {
            if (!isReadable(node, 16)) break;
            const key = readU32(node.add(8));
            traversed += 1;
            if (key === thingTypeId) {
                result.found = true;
                result.search_path = path;
                result.node = ptrText(node);
                result.traversed = traversed;
                return node;
            }
            node = readPointer(node);
        }
        result.traversed = traversed;
        return null;
    }

    let found = null;
    if (listMode) {
        if (!listWrapper.isNull())
            found = walk(listWrapper, 'category_linked_list');
    } else if (bucketCount > 0 && !bucketArray.isNull()) {
        const bucket = thingTypeId % bucketCount;
        const wrapper = readPointer(bucketArray.add(bucket * 8));
        found = walk(wrapper, 'hash_bucket_' + bucket);
    }

    if (found) {
        const begin = readPointer(found.add(0x10));
        const end = readPointer(found.add(0x18));
        const capacity = readPointer(found.add(0x20));
        const count = vectorCount(begin, end, 8);
        result.vector = {
            begin: ptrText(begin),
            end: ptrText(end),
            capacity: ptrText(capacity),
            count: count,
            stride: 8
        };
        if (count !== null && count >= 0) {
            result.kidx_slots = [];
            for (let kidx = 1; kidx <= Math.min(count, 32); kidx++) {
                const element = begin.add((kidx - 1) * 8);
                const value = readPointer(element);
                result.kidx_slots.push({
                    kidx: kidx,
                    pointer: ptrText(value)
                });
            }
        }
    }
    return result;
}

function readGlobalMapping(manager, resolverIds) {
    const mappingBegin = readPointer(manager.add(0x10));
    const mappingEnd = readPointer(manager.add(0x18));
    const mappingCapacity = readPointer(manager.add(0x20));
    const streamsBegin = readPointer(manager.add(0x28));
    const streamsEnd = readPointer(manager.add(0x30));
    const streamsCapacity = readPointer(manager.add(0x38));
    const mappingCount = vectorCount(mappingBegin, mappingEnd, 8);
    const actualStreamCount = vectorCount(streamsBegin, streamsEnd, 8);

    const rows = [];
    for (const resolverId of resolverIds) {
        const row = { resolver_input_id: resolverId, in_range: false };
        if (mappingCount === null || mappingBegin.isNull() ||
            resolverId < 1 || resolverId > mappingCount) {
            rows.push(row);
            continue;
        }
        const entry = mappingBegin.add((resolverId - 1) * 8);
        const shard = readU32(entry);
        const offset = readU32(entry.add(4));
        row.in_range = true;
        row.entry_address = ptrText(entry);
        row.shard = shard;
        row.outer_record_header_offset = offset;
        row.header_offset_valid_minimum = offset >= 4;
        row.stream_index_valid = actualStreamCount !== null && shard < actualStreamCount;
        row.stream_pointer = '0x0';
        if (row.stream_index_valid && !streamsBegin.isNull()) {
            const streamSlot = streamsBegin.add(shard * 8);
            const stream = readPointer(streamSlot);
            row.stream_pointer = ptrText(stream);
            row.stream_pointer_non_null = !stream.isNull();
        }
        rows.push(row);
    }

    return {
        mapping: {
            begin: ptrText(mappingBegin),
            end: ptrText(mappingEnd),
            capacity: ptrText(mappingCapacity),
            count: mappingCount,
            stride: 8
        },
        streams: {
            begin: ptrText(streamsBegin),
            end: ptrText(streamsEnd),
            capacity: ptrText(streamsCapacity),
            count: actualStreamCount
        },
        entries: rows
    };
}

try {
    const moduleName = 'pxgme.exe';
    const module = Process.findModuleByName(moduleName);
    if (module === null)
        throw new Error('module_not_found:' + moduleName);

    const globalRva = __GLOBAL_RVA__;
    const globalSlot = module.base.add(globalRva);
    const manager = readPointer(globalSlot);
    if (manager.isNull())
        throw new Error('sprite_manager_global_is_null; wait until resources finish loading');

    const category = __CATEGORY__;
    const thingTypeId = __THINGTYPE_ID__;
    const kidx = __KIDX__;

    const cache = findCacheNode(manager, category, thingTypeId);
    const mapping = readGlobalMapping(
        manager,
        [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 2967, 145360, 294903]
    );
    const nativeSpriteCrosscheck = mapping.entries.find(row => row.resolver_input_id === 145360) || null;
    mapping.native_sprite_id_crosscheck = {
        native_sprite_id: 145360,
        expected_shard: 13,
        expected_outer_record_header_offset: 0x156F4A9,
        observed_matches: nativeSpriteCrosscheck !== null &&
            nativeSpriteCrosscheck.shard === 13 &&
            nativeSpriteCrosscheck.outer_record_header_offset === 0x156F4A9,
        basis: 'Native sprite capture report: sprite ID 145360 is shard 13, record ordinal 2097, header 0x156F4A9. This is not the raw KIDX table row for index 145360.'
    };

    let selectedCacheSlot = null;
    if (cache.vector && cache.vector.count !== null &&
        kidx >= 1 && kidx <= cache.vector.count) {
        const begin = ptr(cache.vector.begin);
        const selected = readPointer(begin.add((kidx - 1) * 8));
        selectedCacheSlot = {
            kidx: kidx,
            pointer: ptrText(selected)
        };
    }

    send({
        status: 'PASS',
        process: moduleName,
        module_base: ptrText(module.base),
        global_slot_rva: '0x' + globalRva.toString(16),
        global_slot_address: ptrText(globalSlot),
        manager_pointer: ptrText(manager),
        thingtype: { category: category, id: thingTypeId },
        requested_kidx: kidx,
        per_thingtype_cache: cache,
        requested_cache_slot: selectedCacheSlot,
        global_resolver_id_to_spr: mapping,
        note: 'Read-only memory snapshot; no hooks and no native game functions called.'
    });
} catch (error) {
    send({ status: 'ERROR', error: String(error), note: 'No process memory was modified.' });
}
"""

def build_agent(global_rva: int, category: int, thingtype_id: int, kidx: int) -> str:
    return (
        AGENT
        .replace("__GLOBAL_RVA__", str(global_rva))
        .replace("__CATEGORY__", str(category))
        .replace("__THINGTYPE_ID__", str(thingtype_id))
        .replace("__KIDX__", str(kidx))
    )

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--process", default=DEFAULT_PROCESS)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--global-rva", type=lambda x: int(x, 0), default=DEFAULT_GLOBAL_RVA)
    parser.add_argument("--category", type=int, default=DEFAULT_CATEGORY)
    parser.add_argument("--thingtype-id", type=int, default=DEFAULT_THINGTYPE_ID)
    parser.add_argument("--kidx", type=int, default=DEFAULT_KIDX)
    parser.add_argument("--output", type=Path,
                        default=Path("Saidas/pxg_item100_kidx2_live_cache_probe_20261226.json"))
    args = parser.parse_args()

    if args.category < 0 or args.category > 3:
        parser.error("--category must be 0..3")
    if args.thingtype_id < 0 or args.kidx < 1:
        parser.error("ThingType ID must be nonnegative and KIDX must be >= 1")

    try:
        import frida
    except ImportError:
        print("Frida Python package is missing. Install with: py -m pip install frida", file=sys.stderr)
        return 2

    device = frida.get_local_device()
    if args.pid is not None:
        pid = args.pid
        process_name = args.process
    else:
        matches = [
            process for process in device.enumerate_processes()
            if process.name.casefold() == args.process.casefold()
        ]
        if not matches:
            print("Process {} not found. Open PXG and retry.".format(args.process), file=sys.stderr)
            return 2
        if len(matches) > 1:
            print("Multiple matches; choose one with --pid:", file=sys.stderr)
            for process in matches:
                print("  PID {}  {}".format(process.pid, process.name), file=sys.stderr)
            return 2
        pid = matches[0].pid
        process_name = matches[0].name

    received: list[dict[str, Any]] = []
    event = threading.Event()

    def on_message(message: dict[str, Any], _data: bytes | None) -> None:
        if message.get("type") == "send":
            payload = message.get("payload")
            if isinstance(payload, dict):
                received.append(payload)
            event.set()
        elif message.get("type") == "error":
            received.append({"status": "ERROR", "error": message.get("stack", message)})
            event.set()

    session = None
    script = None
    try:
        session = device.attach(pid)
        script = session.create_script(build_agent(
            args.global_rva, args.category, args.thingtype_id, args.kidx
        ))
        script.on("message", on_message)
        script.load()
        if not event.wait(10):
            print("Probe timed out waiting for its read-only snapshot.", file=sys.stderr)
            return 3
    except Exception as exc:
        print("Attach/probe failed: {}".format(exc), file=sys.stderr)
        return 3
    finally:
        if script is not None:
            try:
                script.unload()
            except Exception:
                pass
        if session is not None:
            try:
                session.detach()
            except Exception:
                pass

    if not received:
        print("Probe returned no data.", file=sys.stderr)
        return 3

    result = received[-1]
    result["attached_pid"] = pid
    result["attached_process_name"] = process_name
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": result.get("status"),
        "process": process_name,
        "pid": pid,
        "manager_pointer": result.get("manager_pointer"),
        "cache_hit": (result.get("per_thingtype_cache") or {}).get("found"),
        "cache_vector_count": ((result.get("per_thingtype_cache") or {}).get("vector") or {}).get("count"),
        "requested_cache_slot": result.get("requested_cache_slot"),
        "resolver_id_mapping": next(
            (row for row in result.get("global_resolver_id_to_spr", {}).get("entries", [])
             if row.get("resolver_input_id") == args.kidx),
            None
        ),
        "native_sprite_id_crosscheck": (
            result.get("global_resolver_id_to_spr", {}).get("native_sprite_id_crosscheck")
        ),
        "output": str(args.output.resolve())
    }, indent=2))
    return 0 if result.get("status") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
