#!/usr/bin/env python3
"""Capture live ThingType parser calls from pxgme.exe with Frida.

This is a diagnostic probe. It does not modify process memory or game files.
The hook records the parser's entry registers and bounded memory snapshots.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

try:
    import frida
except ImportError as exc:
    raise SystemExit(
        "Frida Python module not found. Install with: py -m pip install frida==17.5.1"
    ) from exc


DEFAULT_EXE = Path(
    r"C:\Users\iago_\AppData\Local\Programs\PokeXGames\pxgme.exe"
)
HOOK_RVA = 0x28ECD0


def build_agent(max_events: int, dump_bytes: int, capture_vector_insertions: bool, max_vector_events: int, capture_frame_references: bool, capture_animation_metadata: bool) -> str:
    return r"""
'use strict';

const MAX_EVENTS = __MAX_EVENTS__;
const DUMP_BYTES = __DUMP_BYTES__;
const CAPTURE_VECTOR_INSERTIONS = __CAPTURE_VECTOR_INSERTIONS__;
const CAPTURE_FRAME_REFERENCES = __CAPTURE_FRAME_REFERENCES__;
const CAPTURE_ANIMATION_METADATA = __CAPTURE_ANIMATION_METADATA__;
const MAX_VECTOR_EVENTS = __MAX_VECTOR_EVENTS__;
const HOOK_RVA = ptr('0x28ecd0');
const VECTOR_INSERT_AFTER_STORE_RVA = ptr('0x28acf9');
let eventCount = 0;
let vectorEventCount = 0;
const lastParserByThread = Object.create(null);

function hexBytes(address, length) {
    try {
        if (address.isNull())
            return null;
        const range = Process.findRangeByAddress(address);
        if (range === null || range.protection.indexOf('r') === -1)
            return null;
        const available = range.base.add(range.size).sub(address).toInt32();
        const count = Math.max(0, Math.min(length, available));
        if (count === 0)
            return null;
        const bytes = new Uint8Array(address.readByteArray(count));
        let result = '';
        for (let i = 0; i < bytes.length; i++)
            result += bytes[i].toString(16).padStart(2, '0');
        return result;
    } catch (e) {
        return null;
    }
}

function ptrText(value) {
    try { return value.toString(); } catch (e) { return null; }
}

function safeReadU8(address, offset) {
    try { return address.add(offset).readU8(); } catch (e) { return null; }
}

function safeReadU16(address, offset) {
    try { return address.add(offset).readU16(); } catch (e) { return null; }
}

function safeReadU32(address, offset) {
    try { return address.add(offset).readU32(); } catch (e) { return null; }
}

function safeReadPointer(address, offset) {
    try { return address.add(offset).readPointer(); } catch (e) { return null; }
}

function inspectFrameReferences(objectPointer) {
    const result = {
        vector_begin: null,
        vector_end: null,
        vector_capacity_end: null,
        vector_byte_length: null,
        record_count: null,
        expected_reference_count: null,
        pattern_x: safeReadU8(objectPointer, 0x70),
        pattern_y: safeReadU8(objectPointer, 0x74),
        pattern_z: safeReadU8(objectPointer, 0x78),
        layers: safeReadU8(objectPointer, 0x7c),
        animation_phases: safeReadU8(objectPointer, 0x80),
        record_count_matches_pattern_product: null,
        records_truncated: false,
        records: [],
        error: null
    };
    try {
        const begin = safeReadPointer(objectPointer, 0xb0);
        const end = safeReadPointer(objectPointer, 0xb8);
        const capacityEnd = safeReadPointer(objectPointer, 0xc0);
        result.vector_begin = begin === null ? null : begin.toString();
        result.vector_end = end === null ? null : end.toString();
        result.vector_capacity_end = capacityEnd === null ? null : capacityEnd.toString();
        const counts = [
            result.pattern_x, result.pattern_y, result.pattern_z,
            result.layers, result.animation_phases
        ];
        if (counts.every(value => value !== null)) {
            result.expected_reference_count = counts.reduce((value, item) => value * item, 1);
        }
        if (begin === null || end === null || begin.isNull() || end.isNull()) {
            if (begin !== null && end !== null && begin.isNull() && end.isNull()) {
                result.vector_byte_length = 0;
                result.record_count = 0;
                result.record_count_matches_pattern_product =
                    result.expected_reference_count === 0;
            } else {
                result.error = 'null or unreadable frame-reference vector';
            }
            return result;
        }
        const byteLength = end.sub(begin).toInt32();
        result.vector_byte_length = byteLength;
        if (byteLength < 0 || byteLength % 12 !== 0) {
            result.error = 'invalid frame-reference vector byte length';
            return result;
        }
        const total = byteLength / 12;
        result.record_count = total;
        if (result.expected_reference_count !== null) {
            result.record_count_matches_pattern_product =
                result.expected_reference_count === total;
        }
        const limit = Math.min(total, 4096);
        result.records_truncated = total > limit;
        for (let i = 0; i < limit; i++) {
            const record = begin.add(i * 12);
            result.records.push({
                kidx: record.readU32(),
                a: record.add(4).readU32(),
                b: record.add(8).readU32()
            });
        }
        return result;
    } catch (e) {
        result.error = e.message || String(e);
        return result;
    }
}

function inspectThingAnimationTypesNode(node, nodeIndex) {
    const item = {
        node_index: nodeIndex,
        node_pointer: ptrText(node),
        node_vtable: ptrText(safeReadPointer(node, 0)),
        vector_begin: null,
        vector_end: null,
        vector_capacity_end: null,
        vector_byte_length: null,
        vector_count: null,
        vector_values: [],
        vector_values_truncated: false,
        trailing_u16: safeReadU32(node, 0x20),
        flag_raw: safeReadU8(node, 0x24),
        next_pointer: null,
        error: null
    };
    try {
        const begin = safeReadPointer(node, 8);
        const end = safeReadPointer(node, 0x10);
        const capacityEnd = safeReadPointer(node, 0x18);
        item.vector_begin = begin === null ? null : ptrText(begin);
        item.vector_end = end === null ? null : ptrText(end);
        item.vector_capacity_end = capacityEnd === null ? null : ptrText(capacityEnd);
        if (begin !== null && end !== null && begin.isNull() && end.isNull()) {
            item.vector_byte_length = 0;
            item.vector_count = 0;
        } else if (begin === null || end === null || begin.isNull() || end.isNull()) {
            item.error = 'null or unreadable ThingAnimationTypes vector';
        } else {
            const byteLength = end.sub(begin).toInt32();
            item.vector_byte_length = byteLength;
            if (byteLength < 0 || byteLength % 4 !== 0) {
                item.error = 'invalid ThingAnimationTypes vector byte length';
            } else {
                const total = byteLength / 4;
                item.vector_count = total;
                const limit = Math.min(total, 4096);
                item.vector_values_truncated = total > limit;
                for (let i = 0; i < limit; i++)
                    item.vector_values.push(begin.add(i * 4).readU32());
            }
        }
        item.next_pointer = ptrText(safeReadPointer(node, 0x28));
    } catch (e) {
        item.error = e.message || String(e);
    }
    return item;
}

function inspectAnimationMetadata(objectPointer) {
    const result = {
        animation_node_present: false,
        animation_node_pointer: null,
        animation_node_vtable: null,
        animation_mode_u8: null,
        animation_bool_raw: null,
        animation_delay_u16: null,
        thing_animation_types_node_present: false,
        thing_animation_types_node_pointer: null,
        thing_animation_types_node_vtable: null,
        thing_animation_types_vector_begin: null,
        thing_animation_types_vector_end: null,
        thing_animation_types_vector_capacity_end: null,
        thing_animation_types_vector_byte_length: null,
        thing_animation_types_count: null,
        thing_animation_types_values: [],
        thing_animation_types_values_truncated: false,
        thing_animation_types_trailing_u16: null,
        thing_animation_types_flag_raw: null,
        thing_animation_types_nodes: [],
        thing_animation_types_node_count: 0,
        thing_animation_types_nodes_truncated: false,
        error: null
    };
    try {
        const animationNode = safeReadPointer(objectPointer, 0x520);
        if (animationNode !== null && !animationNode.isNull()) {
            result.animation_node_present = true;
            result.animation_node_pointer = ptrText(animationNode);
            result.animation_node_vtable = ptrText(safeReadPointer(animationNode, 0));
            result.animation_mode_u8 = safeReadU32(animationNode, 8);
            result.animation_bool_raw = safeReadU8(animationNode, 0x0c);
            result.animation_delay_u16 = safeReadU16(animationNode, 0x0e);
        }

        let typesNode = safeReadPointer(objectPointer, 0x3a8);
        const visited = new Set();
        while (typesNode !== null && !typesNode.isNull()
            && result.thing_animation_types_nodes.length < 64) {
            const pointerText = ptrText(typesNode);
            if (visited.has(pointerText)) {
                result.error = 'cycle in ThingAnimationTypes linked list';
                break;
            }
            visited.add(pointerText);
            const nodeInfo = inspectThingAnimationTypesNode(
                typesNode, result.thing_animation_types_nodes.length
            );
            result.thing_animation_types_nodes.push(nodeInfo);
            typesNode = safeReadPointer(typesNode, 0x28);
        }
        result.thing_animation_types_node_count =
            result.thing_animation_types_nodes.length;
        result.thing_animation_types_nodes_truncated =
            typesNode !== null && !typesNode.isNull();

        if (result.thing_animation_types_nodes.length > 0) {
            const head = result.thing_animation_types_nodes[0];
            result.thing_animation_types_node_present = true;
            result.thing_animation_types_node_pointer = head.node_pointer;
            result.thing_animation_types_node_vtable = head.node_vtable;
            result.thing_animation_types_vector_begin = head.vector_begin;
            result.thing_animation_types_vector_end = head.vector_end;
            result.thing_animation_types_vector_capacity_end = head.vector_capacity_end;
            result.thing_animation_types_vector_byte_length = head.vector_byte_length;
            result.thing_animation_types_count = head.vector_count;
            result.thing_animation_types_values = head.vector_values;
            result.thing_animation_types_values_truncated = head.vector_values_truncated;
            result.thing_animation_types_trailing_u16 = head.trailing_u16;
            result.thing_animation_types_flag_raw = head.flag_raw;
            const nodeError = result.thing_animation_types_nodes.find(x => x.error);
            if (nodeError && result.error === null)
                result.error = nodeError.error;
        }
    } catch (e) {
        result.error = e.message || String(e);
    }
    return result;
}

function inspectInputMessage(wrapper, dumpBytes) {
    const result = {
        wrapper_ptr: ptrText(wrapper),
        input_message_ptr: null,
        mode_flag: null,
        cursor: null,
        buffer_length: null,
        data_ptr: null,
        current_data_ptr: null,
        remaining_bytes: null,
        alternate_reader_ptr: null,
        input_message_header_hex: null,
        bytes_at_cursor_hex: null,
        candidate_bytes_at_data_ptr_cursor_hex: null,
        candidate_data_ptr_cursor: null,
        error: null
    };
    try {
        if (wrapper.isNull()) {
            result.error = 'null InputMessage wrapper';
            return result;
        }
        const inputMessage = wrapper.readPointer();
        if (inputMessage.isNull()) {
            result.error = 'wrapper contains null InputMessage pointer';
            return result;
        }
        result.input_message_ptr = inputMessage.toString();
        result.mode_flag = safeReadU8(inputMessage, 0x4d);
        result.cursor = safeReadU32(inputMessage, 0x48);
        result.buffer_length = safeReadU32(inputMessage, 0x50);
        const dataPointer = safeReadPointer(inputMessage, 0x58);
        const alternateReader = safeReadPointer(inputMessage, 0x40);
        result.data_ptr = dataPointer === null ? null : dataPointer.toString();
        result.alternate_reader_ptr = alternateReader === null ? null : alternateReader.toString();
        result.input_message_header_hex = hexBytes(inputMessage, 0x60);

        if (result.cursor !== null && result.buffer_length !== null &&
            result.buffer_length >= result.cursor) {
            result.remaining_bytes = result.buffer_length - result.cursor;
        }
        if (dataPointer !== null && !dataPointer.isNull() &&
            result.remaining_bytes !== null) {
            const current = dataPointer.add(result.cursor);
            result.candidate_data_ptr_cursor = current.toString();
            const count = Math.min(dumpBytes, result.remaining_bytes);
            if (count > 0) {
                const candidateHex = hexBytes(current, count);
                result.candidate_bytes_at_data_ptr_cursor_hex = candidateHex;
                if (result.mode_flag === 0) {
                    result.current_data_ptr = current.toString();
                    result.bytes_at_cursor_hex = candidateHex;
                }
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
    const target = mod.base.add(HOOK_RVA);
    send({
        kind: 'ready',
        module: mod.name,
        base: mod.base.toString(),
        size: mod.size,
        hook_rva: HOOK_RVA.toString(),
        hook_address: target.toString()
    });

    Interceptor.attach(target, {
        onEnter(args) {
            eventCount++;
            if (eventCount > MAX_EVENTS)
                return;

            const c = this.context;
            const rcx = c.rcx;
            const rdx = c.rdx;
            const r8 = c.r8;
            const r9 = c.r9;
            const rsp = c.rsp;
            const inputBefore = inspectInputMessage(r9, Math.min(DUMP_BYTES, 0x100));

            this.captureSequence = eventCount;
            this.thingTypePointer = rcx;
            this.thingTypeId = rdx.toUInt32();
            this.thingTypeCategory = r8.toUInt32() & 0xff;
            this.inputMessageWrapper = r9;
            this.inputBefore = inputBefore;

            send({
                kind: 'thingtype_parser_enter',
                hook_timestamp_ms: Date.now(),
                sequence: eventCount,
                thread_id: Process.getCurrentThreadId(),
                pc: ptrText(c.rip),
                return_address: ptrText(this.returnAddress),
                rsp: ptrText(rsp),
                parser_arguments: {
                    thingtype_pointer: ptrText(rcx),
                    thingtype_id: this.thingTypeId,
                    category_enum: this.thingTypeCategory,
                    input_message_wrapper: ptrText(r9),
                    input_message_pointer: inputBefore.input_message_ptr
                },
                input_message_before: inputBefore,
                args: {
                    rcx: ptrText(rcx),
                    rdx: ptrText(rdx),
                    r8: ptrText(r8),
                    r9: ptrText(r9)
                },
                memory: {
                    rcx: hexBytes(rcx, DUMP_BYTES),
                    rdx: hexBytes(rdx, DUMP_BYTES),
                    r8: hexBytes(r8, Math.min(DUMP_BYTES, 0x40)),
                    r9: hexBytes(r9, Math.min(DUMP_BYTES, 0x40)),
                    stack_args: hexBytes(rsp.add(0x28), 0x60)
                }
            });
        },
        onLeave(retval) {
            if (this.captureSequence === undefined) return;
            let categoryField = null;
            let idField = null;
            let frameWidth = null;
            let frameHeight = null;
            let frameDimensionsHex = null;
            let objectMemoryAfter = null;
            try {
                categoryField = this.thingTypePointer.add(0x1c).readU8();
                idField = this.thingTypePointer.add(0x20).readU32();
                frameWidth = this.thingTypePointer.add(0x4c).readU32();
                frameHeight = this.thingTypePointer.add(0x50).readU32();
                frameDimensionsHex = hexBytes(this.thingTypePointer.add(0x4c), 8);
                objectMemoryAfter = hexBytes(this.thingTypePointer, 0x58);
            } catch (e) {
                objectMemoryAfter = null;
            }
            const inputAfter = inspectInputMessage(
                this.inputMessageWrapper, Math.min(DUMP_BYTES, 0x100)
            );
            const returnAddress = this.returnAddress;
            if (returnAddress.equals(mod.base.add(ptr('0x28ace1')))) {
                const threadId = Process.getCurrentThreadId();
                const c = this.context;
                lastParserByThread[threadId] = {
                    sequence: this.captureSequence,
                    thingtype_pointer: ptrText(this.thingTypePointer),
                    thingtype_id: this.thingTypeId,
                    category: this.thingTypeCategory,
                    object_pointer: ptrText(c.rsi),
                    vector_header: ptrText(c.rbp),
                    vector_index: c.r12.toUInt32(),
                    return_address: ptrText(returnAddress)
                };
            }
            send({
                kind: 'thingtype_parser_leave',
                hook_timestamp_ms: Date.now(),
                sequence: this.captureSequence,
                thread_id: Process.getCurrentThreadId(),
                thingtype_pointer: ptrText(this.thingTypePointer),
                thingtype_id_argument: this.thingTypeId,
                category_argument: this.thingTypeCategory,
                category_field_after: categoryField,
                id_field_after: idField,
                frame_width_u8: frameWidth,
                frame_height_u8: frameHeight,
                frame_dimensions_hex: frameDimensionsHex,
                frame_reference_vector: CAPTURE_FRAME_REFERENCES
                    ? inspectFrameReferences(this.thingTypePointer) : null,
                animation_metadata: CAPTURE_ANIMATION_METADATA
                    ? inspectAnimationMetadata(this.thingTypePointer) : null,
                category_matches_argument: categoryField === this.thingTypeCategory,
                id_matches_argument: idField === this.thingTypeId,
                object_memory_after_hex: objectMemoryAfter,
                return_value: ptrText(retval),
                input_message_before: this.inputBefore,
                input_message_after: inputAfter
            });
        }
    });

    if (CAPTURE_VECTOR_INSERTIONS) {
        Interceptor.attach(mod.base.add(VECTOR_INSERT_AFTER_STORE_RVA), {
            onEnter() {
                vectorEventCount++;
                if (vectorEventCount > MAX_VECTOR_EVENTS)
                    return;

                const c = this.context;
                const threadId = Process.getCurrentThreadId();
                const slot = c.r12;
                const vectorHeader = c.rbp;
                const objectPointer = c.rsi;
                const thingtypeId = c.rdi.toUInt32();
                const category = c.r14.toUInt32();
                let vectorBegin = null;
                let vectorEnd = null;
                let vectorCapacityEnd = null;
                let storedPointer = null;
                let frameWidth = null;
                let frameHeight = null;
                let frameDimensionsHex = null;
                let expectedSlot = null;
                let slotMatchesIndex = false;
                let storedPointerMatches = false;
                let readError = null;
                try {
                    vectorBegin = vectorHeader.readPointer();
                    vectorEnd = vectorHeader.add(8).readPointer();
                    vectorCapacityEnd = vectorHeader.add(16).readPointer();
                    storedPointer = slot.readPointer();
                    frameWidth = objectPointer.add(0x4c).readU32();
                    frameHeight = objectPointer.add(0x50).readU32();
                    frameDimensionsHex = hexBytes(objectPointer.add(0x4c), 8);
                    expectedSlot = vectorBegin.add(thingtypeId * Process.pointerSize);
                    slotMatchesIndex = slot.equals(expectedSlot);
                    storedPointerMatches = storedPointer.equals(objectPointer);
                } catch (e) {
                    readError = e.message || String(e);
                }

                const previous = lastParserByThread[threadId] || null;
                send({
                    kind: 'thingtype_vector_insert',
                    hook_timestamp_ms: Date.now(),
                    sequence: vectorEventCount,
                    thread_id: threadId,
                    parser_sequence: previous === null ? null : previous.sequence,
                    parser_return_address: previous === null ? null : previous.return_address,
                    thingtype_pointer: ptrText(objectPointer),
                    thingtype_id: thingtypeId,
                    category_enum: category,
                    vector_header: ptrText(vectorHeader),
                    vector_begin: ptrText(vectorBegin),
                    vector_end: ptrText(vectorEnd),
                    vector_capacity_end: ptrText(vectorCapacityEnd),
                    vector_index: thingtypeId,
                    slot_pointer: ptrText(slot),
                    expected_slot_pointer: ptrText(expectedSlot),
                    stored_pointer: ptrText(storedPointer),
                    frame_width_u8: frameWidth,
                    frame_height_u8: frameHeight,
                    frame_dimensions_hex: frameDimensionsHex,
                    slot_matches_category_id: slotMatchesIndex,
                    stored_pointer_matches_parser_object: storedPointerMatches,
                    previous_parser_event: previous,
                    read_error: readError
                });
                delete lastParserByThread[threadId];
            }
        });
    }
}
""".replace("__MAX_EVENTS__", str(max_events)).replace(
        "__DUMP_BYTES__", str(dump_bytes)
    ).replace(
        "__CAPTURE_VECTOR_INSERTIONS__", "true" if capture_vector_insertions else "false"
    ).replace(
        "__MAX_VECTOR_EVENTS__", str(max_vector_events)
    ).replace(
        "__CAPTURE_FRAME_REFERENCES__", "true" if capture_frame_references else "false"
    ).replace(
        "__CAPTURE_ANIMATION_METADATA__", "true" if capture_animation_metadata else "false"
    )



def cleanup_frida(script: Any, session: Any, timeout: float = 5.0) -> bool:
    """Run Frida cleanup off-thread so a stuck detach cannot hide the saved log."""
    if script is None and session is None:
        return True

    def worker() -> None:
        if script is not None:
            try:
                script.unload()
            except BaseException:
                pass
        if session is not None:
            try:
                session.detach()
            except BaseException:
                pass

    cleanup_thread = threading.Thread(
        target=worker, name="frida-cleanup", daemon=True
    )
    cleanup_thread.start()
    try:
        cleanup_thread.join(timeout)
    except KeyboardInterrupt:
        print("Cleanup wait interrupted; capture log has already been written.")
        return False
    if cleanup_thread.is_alive():
        print(
            "Warning: Frida cleanup is still blocked after {:.1f}s; "
            "the capture log remains saved.".format(timeout),
            file=sys.stderr,
        )
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=DEFAULT_EXE)
    parser.add_argument("--process", default="pxgme.exe")
    parser.add_argument("--pid", type=int)
    parser.add_argument("--spawn", action="store_true",
                        help="start pxgme.exe under Frida before its initialization")
    parser.add_argument("--duration", type=int, default=180)
    parser.add_argument("--max-events", type=int, default=2000)
    parser.add_argument("--dump-bytes", type=lambda x: int(x, 0), default=0x80)
    parser.add_argument("--capture-vector-insertions", action="store_true",
                        help="also capture the verified post-store hook at RVA 0x28ACF9")
    parser.add_argument("--capture-frame-references", action="store_true",
                        help="capture each parsed ThingType's native 12-byte KIDX/A/B vector")
    parser.add_argument("--capture-animation-metadata", action="store_true",
                        help="capture native Animation and ThingAnimationTypes nodes")
    parser.add_argument("--max-vector-events", type=int, default=10000)
    parser.add_argument("--output", type=Path,
                        default=Path("Saidas/pxg_thingtype_runtime_capture.jsonl"))
    parser.add_argument("--login-marker-file", type=Path,
                        help="write a manual login-visible marker when this file appears")
    args = parser.parse_args()

    if args.duration < 1 or args.max_events < 1 or args.max_vector_events < 1:
        parser.error("--duration, --max-events and --max-vector-events must be positive")
    if args.dump_bytes < 0x20 or args.dump_bytes > 0x400:
        parser.error("--dump-bytes must be between 0x20 and 0x400")

    device = frida.get_local_device()
    spawned_pid = None

    if args.spawn:
        exe = args.exe.expanduser().resolve()
        if not exe.is_file():
            print("Executable not found: {}".format(exe), file=sys.stderr)
            return 2
        spawned_pid = device.spawn([str(exe)], cwd=str(exe.parent))
        pid = spawned_pid
        print("Process started suspended: PID {}".format(pid))
    elif args.pid is not None:
        pid = args.pid
    else:
        matches = [
            p for p in device.enumerate_processes()
            if p.name.casefold() == args.process.casefold()
        ]
        if not matches:
            print("Process {} not found. Open PXG or use --spawn.".format(
                args.process
            ), file=sys.stderr)
            return 2
        if len(matches) > 1:
            print("More than one matching process; choose --pid:")
            for item in matches:
                print("  PID {}  {}".format(item.pid, item.name))
            return 2
        pid = matches[0].pid

    args.output.parent.mkdir(parents=True, exist_ok=True)
    session = None
    script = None
    capture_started = None
    stop_reason = "setup_failed"
    counts = {"thingtype_parser_enter": 0, "thingtype_parser_leave": 0,
              "thingtype_vector_insert": 0, "fatal": 0, "ready": 0}

    def on_message(message, data):
        if message.get("type") == "send":
            payload = message.get("payload", {})
            kind = payload.get("kind", "event")
            if capture_started is not None:
                payload["host_receive_elapsed_seconds"] = round(
                    time.monotonic() - capture_started, 6
                )
            counts[kind] = counts.get(kind, 0) + 1
            with args.output.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
            if kind in ("ready", "fatal"):
                print(json.dumps(payload, ensure_ascii=False))
            elif kind == "thingtype_parser_enter":
                seq = payload.get("sequence", 0)
                if seq <= 5 or seq % 25 == 0:
                    print("Captured parser call #{}".format(seq))
            elif kind == "thingtype_vector_insert":
                seq = payload.get("sequence", 0)
                if seq <= 5 or seq % 1000 == 0:
                    print("Captured vector insertion #{}".format(seq))
        elif message.get("type") == "error":
            counts["agent_error"] = counts.get("agent_error", 0) + 1
            print(message.get("stack", message), file=sys.stderr)

    try:
        session = device.attach(pid)
        script = session.create_script(build_agent(
            args.max_events, args.dump_bytes,
            args.capture_vector_insertions, args.max_vector_events,
            args.capture_frame_references, args.capture_animation_metadata
        ))
        script.on("message", on_message)
        capture_started = time.monotonic()
        script.load()
        if spawned_pid is not None:
            device.resume(spawned_pid)
            print("Process resumed; capturing startup parser calls.")
        else:
            print("Attached to PID {}; capture active.".format(pid))
        print("Output: {}".format(args.output.resolve()))
        print("Capture window: {} seconds.".format(args.duration))
        deadline = capture_started + args.duration
        login_marker_seen = False
        while time.monotonic() < deadline:
            if (args.login_marker_file is not None and not login_marker_seen
                    and args.login_marker_file.exists()):
                marker = {
                    "kind": "manual_marker",
                    "marker": "login_screen_visible",
                    "timestamp_ms": int(time.time() * 1000),
                    "host_receive_elapsed_seconds": round(
                        time.monotonic() - capture_started, 6
                    ),
                    "marker_file": str(args.login_marker_file)
                }
                with args.output.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(marker, ensure_ascii=False) + "\n")
                print("Login screen marker recorded at {:.3f}s.".format(
                    marker["host_receive_elapsed_seconds"]
                ))
                login_marker_seen = True
            time.sleep(0.25)
        stop_reason = "duration_elapsed"
    except KeyboardInterrupt:
        stop_reason = "keyboard_interrupt"
        print("Capture stopped by user.")
    except frida.ProcessNotFoundError:
        stop_reason = "process_not_found"
        print("Process exited before capture could attach.", file=sys.stderr)
        return 3
    finally:
        capture_finished = time.monotonic()
        cleanup_start = {
            "kind": "cleanup_start",
            "stop_reason": stop_reason,
            "capture_elapsed_seconds": (
                round(capture_finished - capture_started, 6)
                if capture_started is not None else None
            ),
            "counts_at_cleanup_start": dict(counts)
        }
        with args.output.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(cleanup_start, ensure_ascii=False) + "\n")
        cleanup_completed = cleanup_frida(script, session)
        cleanup_finished = time.monotonic()
        capture_end = {
            "kind": "capture_end",
            "stop_reason": stop_reason,
            "requested_duration_seconds": args.duration,
            "capture_elapsed_seconds": (
                round(capture_finished - capture_started, 3)
                if capture_started is not None else None
            ),
            "cleanup_elapsed_seconds": round(cleanup_finished - capture_finished, 3),
            "counts": dict(counts),
            "cleanup_requested": session is not None,
            "cleanup_completion_confirmed": cleanup_completed
        }
        with args.output.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(capture_end, ensure_ascii=False) + "\n")

    print("Summary: {}".format(json.dumps(counts, sort_keys=True)))
    print("Stop reason: {}".format(stop_reason))
    print("Log: {}".format(args.output.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
