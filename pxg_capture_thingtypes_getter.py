#!/usr/bin/env python3
"""Capture calls to the native PXG getThingTypes(category) getter with Frida.

This probe is read-only. It validates the target PE signature before hooking,
then records the manager pointer, category, returned vector-reference address,
the four vector headers, raw pointer arrays after validating readable bounds, and 0x100-byte samples from selected ThingType objects.
It intentionally does not assume the vector's internal memory layout.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any


DEFAULT_PROCESS = "pxgme.exe"
HOOK_RVA = 0x285070
SIGNATURE_RVA = 0x28507A
EXPECTED_SIGNATURE = bytes.fromhex(
    "0f b6 fa 80 fa 03 77 1e 0f b6 d2 48 8d 04 52 48 8d 44 c1 60"
)


def build_agent(max_events: int) -> str:
    signature_hex = EXPECTED_SIGNATURE.hex()
    return r"""
'use strict';

const MAX_EVENTS = __MAX_EVENTS__;
const HOOK_RVA = ptr('0x285070');
const SIGNATURE_RVA = ptr('0x28507a');
const EXPECTED_SIGNATURE = '__EXPECTED_SIGNATURE__';
let eventCount = 0;
let inventoryCaptured = false;

function bytesToHex(buffer) {
    if (buffer === null) return null;
    const bytes = new Uint8Array(buffer);
    let output = '';
    for (let i = 0; i < bytes.length; i++)
        output += bytes[i].toString(16).padStart(2, '0');
    return output;
}

function inspectMemory(address, length) {
    const result = {
        address: address.toString(),
        requested_length: length,
        range_base: null,
        range_size: null,
        protection: null,
        bytes_read: 0,
        hex: null,
        error: null
    };
    try {
        if (address.isNull()) {
            result.error = 'null pointer';
            return result;
        }
        const range = Process.findRangeByAddress(address);
        if (range === null) {
            result.error = 'Process.findRangeByAddress returned null';
            return result;
        }
        result.range_base = range.base.toString();
        result.range_size = range.size;
        result.protection = range.protection;
        if (range.protection.indexOf('r') === -1) {
            result.error = 'memory range is not readable';
            return result;
        }
        const available = range.base.add(range.size).sub(address).toInt32();
        const count = Math.max(0, Math.min(length, available));
        if (count === 0) {
            result.error = 'zero readable bytes in containing range';
            return result;
        }
        // Frida exposes byte-array reads on NativePointer.
        result.hex = bytesToHex(address.readByteArray(count));
        result.bytes_read = count;
        return result;
    } catch (e) {
        result.error = e.message || String(e);
        return result;
    }
}

function safeHex(address, length) {
    return inspectMemory(address, length).hex;
}

function captureVector(manager, category) {
    const header = manager.add(0x60 + category * 0x18);
    const begin = header.readPointer();
    const end = header.add(Process.pointerSize).readPointer();
    const capacity = header.add(Process.pointerSize * 2).readPointer();

    const result = {
        category: category,
        category_name: ['Item', 'Creature', 'Effect', 'Missile'][category],
        header_address: header.toString(),
        begin: begin.toString(),
        end: end.toString(),
        capacity_end: capacity.toString(),
        element_size: Process.pointerSize,
        element_count: null,
        data_bytes: null,
        elements_hex: null,
        error: null
    };

    try {
        if (end.compare(begin) < 0) {
            result.error = 'end pointer precedes begin pointer';
            return result;
        }
        if (capacity.compare(end) < 0) {
            result.error = 'capacity pointer precedes end pointer';
            return result;
        }

        const byteLength = end.sub(begin).toUInt32();
        const capacityBytes = capacity.sub(begin).toUInt32();
        result.data_bytes = byteLength;
        result.element_count = byteLength / Process.pointerSize;

        if (byteLength % Process.pointerSize !== 0) {
            result.error = 'vector byte length is not aligned to pointer size';
            return result;
        }
        if (byteLength > 0x1000000 || capacityBytes > 0x2000000) {
            result.error = 'vector exceeds the conservative capture size limit';
            return result;
        }
        if (byteLength === 0) {
            result.elements_hex = '';
            return result;
        }

        const range = Process.findRangeByAddress(begin);
        if (range === null || range.protection.indexOf('r') === -1) {
            result.error = 'vector element range is not readable';
            return result;
        }
        const dataEnd = begin.add(byteLength);
        if (range.base.add(range.size).compare(dataEnd) < 0) {
            result.error = 'vector data crosses the readable memory range';
            return result;
        }

        result.elements_hex = bytesToHex(begin.readByteArray(byteLength));

        // Capture a small set of object headers to identify the ThingType ID field.
        const sampleCandidates = [
            0, 1, 2, 3, 4, 5, 10, 50, 99, 100, 101, 102, 103,
            255, 256, 257, 1000,
            Math.floor(result.element_count * 0.25),
            Math.floor(result.element_count * 0.5),
            Math.floor(result.element_count * 0.75),
            result.element_count - 2,
            result.element_count - 1
        ];
        const sampleIndices = Array.from(new Set(sampleCandidates))
            .filter(index => Number.isInteger(index) && index >= 0 && index < result.element_count)
            .sort((a, b) => a - b);
        result.object_samples = [];
        for (const index of sampleIndices) {
            try {
                const objectPointer = begin.add(index * Process.pointerSize).readPointer();
                const memory = inspectMemory(objectPointer, 0x100);
                result.object_samples.push({
                    index: index,
                    object_pointer: objectPointer.toString(),
                    object_memory_hex: memory.hex,
                    object_memory_bytes: memory.bytes_read,
                    object_memory_error: memory.error
                });
            } catch (e) {
                result.object_samples.push({
                    index: index,
                    object_pointer: null,
                    object_memory_hex: null,
                    object_memory_bytes: 0,
                    object_memory_error: e.message || String(e)
                });
            }
        }
        return result;
    } catch (e) {
        result.error = e.message || String(e);
        return result;
    }
}

const mod = Process.findModuleByName('pxgme.exe');
if (mod === null) {
    send({kind: 'fatal', error: 'Module pxgme.exe not found'});
} else {
    const signatureAddress = mod.base.add(SIGNATURE_RVA);
    const signatureRead = inspectMemory(signatureAddress, 20);
    const actualSignature = signatureRead.hex;
    if (actualSignature !== EXPECTED_SIGNATURE) {
        send({
            kind: 'fatal',
            error: 'Native getter code signature mismatch; refusing to hook',
            module: mod.name,
            module_base: mod.base.toString(),
            module_size: mod.size,
            signature_rva: SIGNATURE_RVA.toString(),
            actual_signature: actualSignature,
            expected_signature: EXPECTED_SIGNATURE,
            read_diagnostic: signatureRead
        });
    } else {
        const target = mod.base.add(HOOK_RVA);
        send({
            kind: 'ready',
            module: mod.name,
            base: mod.base.toString(),
            size: mod.size,
            hook_rva: HOOK_RVA.toString(),
            hook_address: target.toString(),
            signature: actualSignature
        });

        Interceptor.attach(target, {
            onEnter(args) {
                eventCount++;
                if (eventCount > MAX_EVENTS) return;
                this.captureSequence = eventCount;
                this.manager = this.context.rcx;
                this.category = this.context.rdx.toUInt32() & 0xff;
            },
            onLeave(retval) {
                if (this.captureSequence === undefined) return;
                if (this.category > 3) return;

                const offset = 0x60 + this.category * 0x18;
                const expectedReturn = this.manager.add(offset);

                if (!inventoryCaptured) {
                    const vectors = [];
                    for (let category = 0; category < 4; category++)
                        vectors.push(captureVector(this.manager, category));
                    send({
                        kind: 'getthingtypes_inventory',
                        sequence: this.captureSequence,
                        thread_id: Process.getCurrentThreadId(),
                        manager_ptr: this.manager.toString(),
                        vector_header_bytes: 0x60,
                        vector_header_stride: 0x18,
                        vectors: vectors
                    });
                    inventoryCaptured = vectors.every(
                        vector => vector.error === null && vector.elements_hex !== null
                    );
                }

                send({
                    kind: 'getthingtypes_return',
                    sequence: this.captureSequence,
                    thread_id: Process.getCurrentThreadId(),
                    category: this.category,
                    category_name: ['Item', 'Creature', 'Effect', 'Missile'][this.category],
                    manager_ptr: this.manager.toString(),
                    return_ptr: retval.toString(),
                    expected_return_ptr: expectedReturn.toString(),
                    return_matches_formula: retval.equals(expectedReturn),
                    all_four_vector_members_hex: safeHex(this.manager.add(0x60), 0x60),
                    selected_vector_member_hex: safeHex(retval, 0x18)
                });
            }
        });
    }
}
""".replace("__MAX_EVENTS__", str(max_events)).replace("__EXPECTED_SIGNATURE__", signature_hex)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--process", default=DEFAULT_PROCESS)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--duration", type=int, default=300)
    parser.add_argument("--max-events", type=int, default=10000)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("Saidas/pxg_getthingtypes_runtime_capture.jsonl"),
    )
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.duration < 1 or args.max_events < 1:
        parser.error("--duration and --max-events must be positive")

    if args.self_test:
        offsets = [0x60 + category * 0x18 for category in range(4)]
        if offsets != [0x60, 0x78, 0x90, 0xA8]:
            raise SystemExit("category offset self-test failed")
        if len(EXPECTED_SIGNATURE) != 20:
            raise SystemExit("native signature length self-test failed")
        print(json.dumps({
            "status": "PASS",
            "category_offsets": ["0x{:X}".format(v) for v in offsets],
            "signature_bytes": len(EXPECTED_SIGNATURE),
        }, indent=2))
        return 0

    try:
        import frida
    except ImportError:
        print(
            "Frida Python module not found. Install with: py -m pip install frida==17.5.1",
            file=sys.stderr,
        )
        return 2

    device = frida.get_local_device()
    if args.pid is not None:
        pid = args.pid
    else:
        matches = [
            process for process in device.enumerate_processes()
            if process.name.casefold() == args.process.casefold()
        ]
        if not matches:
            print(
                "Process {} not found. Open PXG and run this command again.".format(args.process),
                file=sys.stderr,
            )
            return 2
        if len(matches) > 1:
            print("Multiple matching processes; choose one with --pid:")
            for process in matches:
                print("  PID {}  {}".format(process.pid, process.name))
            return 2
        pid = matches[0].pid

    args.output.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {"ready": 0, "fatal": 0, "getthingtypes_return": 0}
    fatal_seen = False
    session: Any = None
    script: Any = None

    with args.output.open("w", encoding="utf-8") as output_handle:
        def on_message(message: dict[str, Any], data: Any) -> None:
            nonlocal fatal_seen
            if message.get("type") == "send":
                payload = message.get("payload", {})
                kind = payload.get("kind", "event")
                counts[kind] = counts.get(kind, 0) + 1
                output_handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
                output_handle.flush()
                if kind in ("ready", "fatal"):
                    print(json.dumps(payload, ensure_ascii=False))
                elif kind == "getthingtypes_return":
                    print(
                        "Captured getThingTypes: category={} ({}) return_matches_formula={}".format(
                            payload.get("category"),
                            payload.get("category_name"),
                            payload.get("return_matches_formula"),
                        )
                    )
                if kind == "fatal":
                    fatal_seen = True
            elif message.get("type") == "error":
                output_handle.write(json.dumps({
                    "kind": "agent_error",
                    "stack": message.get("stack", str(message)),
                }) + "\n")
                output_handle.flush()
                print(message.get("stack", message), file=sys.stderr)

        try:
            session = device.attach(pid)
            script = session.create_script(build_agent(args.max_events))
            script.on("message", on_message)
            script.load()
            print("Attached to PID {} ({}).".format(pid, args.process))
            print("Open the PXG screen that initializes the animation/effect preview lists.")
            print("Capture window: {} seconds.".format(args.duration))
            print("Output: {}".format(args.output.resolve()))
            deadline = time.monotonic() + args.duration
            while time.monotonic() < deadline and not fatal_seen:
                time.sleep(0.25)
        except KeyboardInterrupt:
            print("Capture stopped by user.")
        except frida.ProcessNotFoundError:
            print("PXG process exited before capture completed.", file=sys.stderr)
            return 3
        except frida.PermissionDeniedError:
            print(
                "Access denied. Close PXG and retry with PowerShell opened as Administrator.",
                file=sys.stderr,
            )
            return 4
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

    print("Summary: {}".format(json.dumps(counts, sort_keys=True)))
    print("Log: {}".format(args.output.resolve()))
    if fatal_seen:
        return 5
    if counts.get("getthingtypes_return", 0) == 0:
        print(
            "No getter calls were observed. Run again and open the animation/effect preview screen.",
            file=sys.stderr,
        )
        return 6
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
