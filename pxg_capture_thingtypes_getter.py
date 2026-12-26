#!/usr/bin/env python3
"""Capture calls to the native PXG getThingTypes(category) getter with Frida.

This probe is read-only. It validates the target PE signature before hooking,
then records the manager pointer, category, returned vector-reference address,
the four vector headers, raw pointer arrays after validating readable bounds, and 0x100-byte samples from selected ThingType objects.
It intentionally does not assume the vector's internal memory layout.
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


def open_capture_output(path: Path):
    if path.suffix.lower() == ".gz":
        return gzip.open(path, "wt", encoding="utf-8")
    return path.open("w", encoding="utf-8")


DEFAULT_PROCESS = "pxgme.exe"
HOOK_RVA = 0x285070
SIGNATURE_RVA = 0x28507A
EXPECTED_SIGNATURE = bytes.fromhex(
    "0f b6 fa 80 fa 03 77 1e 0f b6 d2 48 8d 04 52 48 8d 44 c1 60"
)
CONSUMER_RVA = 0x28DC40
RESOLVER_RVA = 0x29D2F0
FALLBACK_RVA = 0x29C9F0
FALLBACK_SEEK_RVA = 0x46FEE0
EXPECTED_FALLBACK_SIGNATURE = bytes.fromhex(
    "41 57 41 56 41 55 41 54 55 57 56 53 48 81 ec 88 02 00 00"
)
EXPECTED_FALLBACK_SEEK_SIGNATURE = bytes.fromhex(
    "56 53 48 83 ec 48 80 79 4d 00 48 89 cb 74 11 39 51 50 72 40"
)
EXPECTED_CONSUMER_SIGNATURE = bytes.fromhex(
    "41 57 41 56 41 55 41 54 55 57 56 53 48 81 ec 68 02 00 00"
)
EXPECTED_RESOLVER_SIGNATURE = bytes.fromhex(
    "41 57 41 56 41 55 41 54 55 57 56 53 48 81 ec 78 02 00 00"
)
EXPECTED_UIITEM_RENDERER_SIGNATURE = bytes.fromhex(
    "41 57 41 56 41 55 41 54 55 57 56 53 48 81 ec f8 02 00 00"
)
EXPECTED_UIITEM_RESOLVER_CALLSITE_1_SIGNATURE = bytes.fromhex(
    "e8 93 a1 00 00"
)
EXPECTED_UIITEM_RESOLVER_CALLSITE_2_SIGNATURE = bytes.fromhex(
    "e8 9f 9c 00 00"
)


def build_agent(
    max_events: int,
    capture_frame_references: bool = False,
    max_frame_objects: int = 100000,
    frame_batch_size: int = 512,
    max_frame_references_per_object: int = 4096,
    max_frame_reference_records: int = 2000000,
    capture_kidx_resolver: bool = False,
    resolver_observation_seconds: int = 15,
    max_resolver_contexts: int = 50000,
    frame_reference_kidx_filter: bool = False,
) -> str:
    signature_hex = EXPECTED_SIGNATURE.hex()
    consumer_signature_hex = EXPECTED_CONSUMER_SIGNATURE.hex()
    resolver_signature_hex = EXPECTED_RESOLVER_SIGNATURE.hex()
    uiitem_renderer_signature_hex = EXPECTED_UIITEM_RENDERER_SIGNATURE.hex()
    uiitem_resolver_callsite_1_hex = EXPECTED_UIITEM_RESOLVER_CALLSITE_1_SIGNATURE.hex()
    uiitem_resolver_callsite_2_hex = EXPECTED_UIITEM_RESOLVER_CALLSITE_2_SIGNATURE.hex()
    return r"""
'use strict';

const MAX_EVENTS = __MAX_EVENTS__;
const CAPTURE_FRAME_REFERENCES = __CAPTURE_FRAME_REFERENCES__;
const MAX_FRAME_OBJECTS = __MAX_FRAME_OBJECTS__;
const FRAME_BATCH_SIZE = __FRAME_BATCH_SIZE__;
const MAX_FRAME_REFERENCES_PER_OBJECT = __MAX_FRAME_REFERENCES_PER_OBJECT__;
const MAX_FRAME_REFERENCE_RECORDS = __MAX_FRAME_REFERENCE_RECORDS__;
const FRAME_REFERENCE_KIDX_FILTER_ENABLED = __FRAME_REFERENCE_KIDX_FILTER_ENABLED__;
const FRAME_REFERENCE_KIDX_FILTER = {2: true, 11515: true, 25302: true, 35615: true, 45549: true, 58042: true, 68357: true, 84406: true, 99160: true, 110940: true, 120524: true, 130277: true, 139864: true, 143277: true, 146035: true, 148507: true, 150045: true, 151978: true, 153534: true, 156033: true, 158698: true, 162290: true, 168705: true, 174036: true, 177877: true, 183841: true, 188879: true, 195849: true, 205999: true, 217009: true, 218286: true, 228897: true, 236749: true, 239433: true, 241146: true, 244552: true, 247927: true, 252216: true, 258515: true, 265798: true, 270648: true, 275431: true, 286150: true, 291482: true, 292236: true};
const CAPTURE_KIDX_RESOLVER = __CAPTURE_KIDX_RESOLVER__;
const RESOLVER_OBSERVATION_MS = __RESOLVER_OBSERVATION_MS__;
const MAX_RESOLVER_CONTEXTS = __MAX_RESOLVER_CONTEXTS__;
const OBJECT_MEMORY_SIZE = 0xc8;
const HOOK_RVA = ptr('0x285070');
const CONSUMER_RVA = ptr('0x28dc40');
const RESOLVER_RVA = ptr('0x29d2f0');
const FALLBACK_RVA = ptr('0x29c9f0');
const FALLBACK_SEEK_RVA = ptr('0x46fee0');
const EXPECTED_FALLBACK_SIGNATURE = '__EXPECTED_FALLBACK_SIGNATURE__';
const EXPECTED_FALLBACK_SEEK_SIGNATURE = '__EXPECTED_FALLBACK_SEEK_SIGNATURE__';
const EXPECTED_CONSUMER_SIGNATURE = '__EXPECTED_CONSUMER_SIGNATURE__';
const EXPECTED_RESOLVER_SIGNATURE = '__EXPECTED_RESOLVER_SIGNATURE__';
const UIITEM_RENDERER_RVA = 0x292540;
const UIITEM_RESOLVER_CALLSITE_1_RVA = 0x293158;
const UIITEM_RESOLVER_CALLSITE_2_RVA = 0x29364c;
const EXPECTED_UIITEM_RENDERER_SIGNATURE = '__EXPECTED_UIITEM_RENDERER_SIGNATURE__';
const EXPECTED_UIITEM_RESOLVER_CALLSITE_1_SIGNATURE = '__EXPECTED_UIITEM_RESOLVER_CALLSITE_1_SIGNATURE__';
const EXPECTED_UIITEM_RESOLVER_CALLSITE_2_SIGNATURE = '__EXPECTED_UIITEM_RESOLVER_CALLSITE_2_SIGNATURE__';
const SIGNATURE_RVA = ptr('0x28507a');
const EXPECTED_SIGNATURE = '__EXPECTED_SIGNATURE__';
let eventCount = 0;
let inventoryCaptured = false;
let item383Captured = false;
let frameSnapshotScheduled = false;
let resolverSummaryScheduled = false;
let resolverHookInstalled = false;
let resolverTotalCalls = 0;
let resolverLowCalls = 0;
let resolverHighCalls = 0;
let resolverUncontextualizedCalls = 0;
let resolverOmittedUniqueKidx = 0;
let resolverOmittedUniqueContexts = 0;
const resolverSeenKidx = Object.create(null);
const resolverSeenContexts = Object.create(null);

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


function safeReadU8(objectPointer, offset) {
    try { return objectPointer.add(offset).readU8(); }
    catch (e) { return null; }
}

function safeReadPointer(objectPointer, offset) {
    try {
        const value = objectPointer.add(offset).readPointer();
        return value.isNull() ? null : value;
    } catch (e) { return null; }
}

function inspectFrameReferenceObject(objectPointer, slots, remainingBudget) {
    const result = {
        object_pointer: objectPointer.toString(),
        slots: slots,
        object_memory_size: 0,
        object_memory_hex: null,
        object_memory_error: null,
        frame_width_u8: safeReadU8(objectPointer, 0x4c),
        frame_height_u8: safeReadU8(objectPointer, 0x50),
        layers: safeReadU8(objectPointer, 0x70),
        pattern_x: safeReadU8(objectPointer, 0x74),
        pattern_y: safeReadU8(objectPointer, 0x78),
        pattern_z: safeReadU8(objectPointer, 0x7c),
        animation_phases: safeReadU8(objectPointer, 0x80),
        vector_begin: null,
        vector_end: null,
        vector_capacity_end: null,
        frame_ref_count: null,
        frame_ref_count_matches_pattern_product: false,
        frame_ref_vector_truncated: false,
        frame_ref_records: [],
        frame_ref_vector_error: null
    };

    const objectMemory = inspectMemory(objectPointer, OBJECT_MEMORY_SIZE);
    result.object_memory_size = objectMemory.bytes_read;
    result.object_memory_hex = objectMemory.hex;
    result.object_memory_error = objectMemory.error;

    try {
        const begin = safeReadPointer(objectPointer, 0xb0);
        const end = safeReadPointer(objectPointer, 0xb8);
        const capacity = safeReadPointer(objectPointer, 0xc0);
        result.vector_begin = begin ? begin.toString() : null;
        result.vector_end = end ? end.toString() : null;
        result.vector_capacity_end = capacity ? capacity.toString() : null;

        if (begin === null && end === null && capacity === null) {
            result.frame_ref_count = 0;
            const fields = [
                result.layers, result.pattern_x, result.pattern_y,
                result.pattern_z, result.animation_phases
            ];
            result.frame_ref_count_matches_pattern_product =
                fields.every(value => Number.isInteger(value)) &&
                fields.reduce((value, field) => value * field, 1) === 0;
            return result;
        }
        if (begin === null || end === null || capacity === null) {
            result.frame_ref_vector_error = 'partial null vector header';
            return result;
        }
        if (end.compare(begin) < 0 || capacity.compare(end) < 0) {
            result.frame_ref_vector_error = 'invalid begin/end/capacity ordering';
            return result;
        }

        const byteLength = end.sub(begin).toInt32();
        if (byteLength % 12 !== 0) {
            result.frame_ref_vector_error = 'frame reference byte length is not divisible by 12';
            return result;
        }
        const count = byteLength / 12;
        result.frame_ref_count = count;
        const fields = [
            result.layers, result.pattern_x, result.pattern_y,
            result.pattern_z, result.animation_phases
        ];
        const productValid = fields.every(value => Number.isInteger(value));
        const product = productValid
            ? fields.reduce((value, field) => value * field, 1)
            : null;
        result.frame_ref_count_matches_pattern_product =
            productValid && count === product;

        const captureCount = Math.min(count, MAX_FRAME_REFERENCES_PER_OBJECT, Math.max(0, remainingBudget));
        result.frame_ref_vector_truncated = count > captureCount;
        if (captureCount === 0) return result;

        const range = Process.findRangeByAddress(begin);
        if (range === null || range.protection.indexOf('r') === -1) {
            result.frame_ref_vector_error = 'frame reference vector is not readable';
            return result;
        }
        const dataEnd = begin.add(captureCount * 12);
        if (range.base.add(range.size).compare(dataEnd) < 0) {
            result.frame_ref_vector_error = 'frame reference data crosses readable memory range';
            return result;
        }

        const records = [];
        for (let index = 0; index < captureCount; index++) {
            const record = begin.add(index * 12);
            records.push({
                kidx: record.readU32(),
                a: record.add(4).readU32(),
                b: record.add(8).readU32()
            });
        }
        result.frame_ref_records = records;
        return result;
    } catch (e) {
        result.frame_ref_vector_error = e.message || String(e);
        return result;
    }
}

function scheduleFrameReferenceSnapshot(manager, vectors) {
    if (!CAPTURE_FRAME_REFERENCES || frameSnapshotScheduled) return;
    frameSnapshotScheduled = true;

    const byPointer = Object.create(null);
    let slotCount = 0;
    for (let category = 0; category < 4; category++) {
        const vector = vectors[category];
        if (vector.error !== null || !Number.isInteger(vector.element_count)) continue;
        const header = manager.add(0x60 + category * 0x18);
        const begin = header.readPointer();
        for (let index = 0; index < vector.element_count; index++) {
            const objectPointer = begin.add(index * Process.pointerSize).readPointer();
            if (objectPointer.isNull()) continue;
            const key = objectPointer.toString();
            if (byPointer[key] === undefined) {
                byPointer[key] = { object_pointer: objectPointer, slots: [] };
            }
            byPointer[key].slots.push({
                category: category,
                category_name: ['Item', 'Creature', 'Effect', 'Missile'][category],
                thingtype_id: index
            });
            slotCount++;
        }
    }

    const objects = Object.keys(byPointer).map(key => byPointer[key]);
    const selected = objects.slice(0, MAX_FRAME_OBJECTS);
    const batchCount = Math.ceil(selected.length / FRAME_BATCH_SIZE);
    send({
        kind: 'thingtype_frame_reference_snapshot_started',
        slot_count: slotCount,
        unique_object_count: objects.length,
        selected_object_count: selected.length,
        omitted_object_count: Math.max(0, objects.length - selected.length),
        batch_count: batchCount,
        max_references_per_object: MAX_FRAME_REFERENCES_PER_OBJECT
    });

    let cursor = 0;
    let batchIndex = 0;
    let readErrorCount = 0;
    let truncatedVectorCount = 0;
    let objectMemoryErrorCount = 0;
    let totalReferenceRecordsCaptured = 0;
    let totalReferenceRecordsOmitted = 0;
    let matchedObjectCount = 0;
    let filteredObjectCount = 0;
    let remainingReferenceBudget = MAX_FRAME_REFERENCE_RECORDS;

    function sendNextBatch() {
        const current = selected.slice(cursor, cursor + FRAME_BATCH_SIZE);
        const rows = current.map(item => {
            const row = inspectFrameReferenceObject(
                item.object_pointer, item.slots, remainingReferenceBudget
            );
            if (row.frame_ref_vector_error !== null) readErrorCount++;
            if (row.frame_ref_vector_truncated) truncatedVectorCount++;
            if (row.object_memory_error !== null || row.object_memory_hex === null ||
                row.object_memory_hex.length !== OBJECT_MEMORY_SIZE * 2) {
                objectMemoryErrorCount++;
            }
            const captured = row.frame_ref_records.length;
            totalReferenceRecordsCaptured += captured;
            remainingReferenceBudget -= captured;
            if (Number.isInteger(row.frame_ref_count))
                totalReferenceRecordsOmitted += Math.max(0, row.frame_ref_count - captured);
            if (FRAME_REFERENCE_KIDX_FILTER_ENABLED) {
                const matches = row.frame_ref_records.some(reference =>
                    FRAME_REFERENCE_KIDX_FILTER[reference.kidx] === true
                );
                if (!matches) {
                    filteredObjectCount++;
                    return null;
                }
                matchedObjectCount++;
            }
            return row;
        }).filter(row => row !== null);
        if (rows.length > 0) send({
            kind: 'thingtype_frame_reference_batch',
            batch_index: batchIndex,
            batch_count: batchCount,
            scanned_object_count: current.length,
            matched_object_count: rows.length,
            objects: rows
        });
        cursor += current.length;
        batchIndex++;
        if (batchIndex % 10 === 0 || cursor >= selected.length) {
            send({
                kind: 'thingtype_frame_reference_scan_progress',
                batches_completed: batchIndex,
                batch_count: batchCount,
                objects_scanned: cursor,
                objects_total: selected.length,
                matched_objects: matchedObjectCount,
                filtered_objects: filteredObjectCount,
                references_captured: totalReferenceRecordsCaptured,
                references_omitted: totalReferenceRecordsOmitted,
                read_errors: readErrorCount,
                truncated_vectors: truncatedVectorCount,
                object_memory_errors: objectMemoryErrorCount,
                remaining_reference_budget: remainingReferenceBudget
            });
        }
        if (cursor < selected.length) {
            setTimeout(sendNextBatch, 0);
        } else {
            send({
                kind: 'thingtype_frame_reference_snapshot_complete',
                slot_count: slotCount,
                unique_object_count: objects.length,
                captured_object_count: selected.length,
                matched_object_count: FRAME_REFERENCE_KIDX_FILTER_ENABLED ? matchedObjectCount : selected.length,
                filtered_object_count: filteredObjectCount,
                kidx_filter_enabled: FRAME_REFERENCE_KIDX_FILTER_ENABLED,
                omitted_object_count: Math.max(0, objects.length - selected.length),
                batch_count: batchCount,
                read_error_count: readErrorCount,
                truncated_vector_count: truncatedVectorCount,
                object_memory_error_count: objectMemoryErrorCount,
                object_memory_size: OBJECT_MEMORY_SIZE,
                total_reference_records_captured: totalReferenceRecordsCaptured,
                total_reference_records_omitted: totalReferenceRecordsOmitted,
                remaining_reference_budget: remainingReferenceBudget
            });
            emitKidxResolverSummary();
        }
    }

    if (selected.length === 0) {
        send({
            kind: 'thingtype_frame_reference_snapshot_complete',
            slot_count: slotCount,
            unique_object_count: 0,
            captured_object_count: 0,
            omitted_object_count: 0,
            batch_count: 0,
            read_error_count: 0,
            truncated_vector_count: 0,
            object_memory_error_count: 0,
            object_memory_size: OBJECT_MEMORY_SIZE,
            total_reference_records_captured: 0,
            total_reference_records_omitted: 0,
            remaining_reference_budget: MAX_FRAME_REFERENCE_RECORDS
        });
        emitKidxResolverSummary();
    } else {
        setTimeout(sendNextBatch, 0);
    }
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



function captureTargetItem383(manager) {
    if (item383Captured) return;
    item383Captured = true;
    const result = {
        kind: 'item383_frame_reference_snapshot',
        category: 0,
        thingtype_id: 383,
        manager_ptr: manager.toString(),
        vector_header: null,
        vector_count: null,
        vector_slot: 383,
        thingtype_pointer: null,
        observed_category: null,
        observed_thingtype_id: null,
        identity_valid: false,
        frame_ref_count: null,
        frame_ref_records: [],
        error: null
    };
    try {
        const header = manager.add(0x60);
        const begin = header.readPointer();
        const end = header.add(Process.pointerSize).readPointer();
        const capacity = header.add(Process.pointerSize * 2).readPointer();
        result.vector_header = {
            address: header.toString(),
            begin: begin.toString(),
            end: end.toString(),
            capacity_end: capacity.toString()
        };
        if (begin.isNull() || end.isNull() || capacity.isNull() ||
            end.compare(begin) < 0 || capacity.compare(end) < 0) {
            result.error = 'invalid Item vector header';
            send(result);
            return;
        }
        const byteLength = end.sub(begin).toInt32();
        if (byteLength % Process.pointerSize !== 0) {
            result.error = 'Item vector byte length is not pointer-aligned';
            send(result);
            return;
        }
        const count = byteLength / Process.pointerSize;
        result.vector_count = count;
        if (count <= 383) {
            result.error = 'Item vector does not contain slot 383';
            send(result);
            return;
        }
        const slotAddress = begin.add(383 * Process.pointerSize);
        const range = Process.findRangeByAddress(slotAddress);
        if (range === null || range.protection.indexOf('r') === -1 ||
            range.base.add(range.size).compare(slotAddress.add(Process.pointerSize)) < 0) {
            result.error = 'Item vector slot 383 is not readable';
            send(result);
            return;
        }
        const objectPointer = slotAddress.readPointer();
        if (objectPointer.isNull()) {
            result.error = 'Item vector slot 383 is null';
            send(result);
            return;
        }
        result.thingtype_pointer = objectPointer.toString();
        result.observed_category = objectPointer.add(0x1c).readU8();
        result.observed_thingtype_id = objectPointer.add(0x20).readU32();
        result.identity_valid =
            result.observed_category === 0 && result.observed_thingtype_id === 383;
        const frameData = inspectFrameReferenceObject(
            objectPointer,
            [{ category: 0, category_name: 'Item', thingtype_id: 383 }],
            18
        );
        result.frame_ref_count = frameData.frame_ref_count;
        result.frame_ref_records = frameData.frame_ref_records;
        result.frame_ref_vector_error = frameData.frame_ref_vector_error;
        result.frame_ref_count_matches_pattern_product =
            frameData.frame_ref_count_matches_pattern_product;
        result.layers = frameData.layers;
        result.pattern_x = frameData.pattern_x;
        result.pattern_y = frameData.pattern_y;
        result.pattern_z = frameData.pattern_z;
        result.animation_phases = frameData.animation_phases;
        result.object_memory_hex = frameData.object_memory_hex;
        result.object_memory_error = frameData.object_memory_error;
        if (!result.identity_valid)
            result.error = 'slot 383 object identity does not match Item/383';
        send(result);
    } catch (e) {
        result.error = e.message || String(e);
        send(result);
    }
}

function inspectResolverContext(thingTypePointer, recordPointer, kidx) {
    const result = {
        context_valid: false,
        thingtype_pointer: null,
        thingtype_category: null,
        thingtype_id: null,
        record_pointer: null,
        reference_index: null,
        record_kidx: null,
        a: null,
        b: null,
        kidx_argument_matches_record: false
    };
    try {
        if (thingTypePointer === undefined || recordPointer === undefined ||
            thingTypePointer.isNull() || recordPointer.isNull()) return result;
        result.thingtype_pointer = thingTypePointer.toString();
        result.thingtype_category = thingTypePointer.add(0x1c).readU8();
        result.thingtype_id = thingTypePointer.add(0x20).readU32();
        result.record_pointer = recordPointer.toString();
        const vectorBegin = thingTypePointer.add(0xb0).readPointer();
        const vectorEnd = thingTypePointer.add(0xb8).readPointer();
        if (vectorBegin.isNull() || vectorEnd.isNull()) return result;
        const vectorBytes = vectorEnd.sub(vectorBegin).toInt32();
        const byteOffset = recordPointer.sub(vectorBegin).toInt32();
        if (vectorBytes < 0 || byteOffset < 0 || byteOffset % 12 !== 0 ||
            byteOffset + 12 > vectorBytes) return result;

        const recordKidx = recordPointer.readU32();
        result.record_kidx = recordKidx;
        result.a = recordPointer.add(4).readU32();
        result.b = recordPointer.add(8).readU32();
        result.reference_index = byteOffset / 12;
        result.kidx_argument_matches_record = recordKidx === kidx;
        result.context_valid = result.kidx_argument_matches_record;
        return result;
    } catch (e) {
        result.context_error = e.message || String(e);
        return result;
    }
}

function inspectResolverImage(imagePointer) {
    const result = {
        image_pointer: imagePointer.isNull() ? null : imagePointer.toString(),
        image_pointer_nonnull: !imagePointer.isNull(),
        image_width: null,
        image_height: null,
        pixel_count: null,
        pixel_count_matches_dimensions: false,
        image_vector_valid: false,
        image_resolved: false,
        first_pixel_u32: null,
        image_vector_error: null
    };
    if (imagePointer.isNull()) return result;

    try {
        const vectorBegin = imagePointer.add(0x18).readPointer();
        const vectorEnd = imagePointer.add(0x20).readPointer();
        const vectorCapacity = imagePointer.add(0x28).readPointer();
        const width = imagePointer.add(0x30).readU32();
        const height = imagePointer.add(0x34).readU32();
        result.image_width = width;
        result.image_height = height;

        if (vectorBegin.isNull() && vectorEnd.isNull() && vectorCapacity.isNull()) {
            result.image_vector_valid = true;
            result.pixel_count = 0;
            return result;
        }
        if (vectorBegin.isNull() || vectorEnd.isNull() || vectorCapacity.isNull()) {
            result.image_vector_error = 'partial null pixel-vector header';
            return result;
        }
        if (vectorEnd.compare(vectorBegin) < 0 ||
            vectorCapacity.compare(vectorEnd) < 0) {
            result.image_vector_error = 'invalid pixel-vector begin/end/capacity ordering';
            return result;
        }

        const byteLength = vectorEnd.sub(vectorBegin).toInt32();
        if (byteLength < 0 || byteLength % 4 !== 0) {
            result.image_vector_error = 'pixel-vector byte length is not divisible by four';
            return result;
        }
        const pixelCount = byteLength / 4;
        result.pixel_count = pixelCount;
        result.pixel_count_matches_dimensions =
            width > 0 && height > 0 && pixelCount === width * height;

        if (pixelCount > 0) {
            const range = Process.findRangeByAddress(vectorBegin);
            if (range === null || range.protection.indexOf('r') === -1) {
                result.image_vector_error = 'pixel buffer is not readable';
                return result;
            }
            const dataEnd = vectorBegin.add(byteLength);
            if (range.base.add(range.size).compare(dataEnd) < 0) {
                result.image_vector_error = 'pixel buffer crosses readable memory range';
                return result;
            }
            result.first_pixel_u32 = vectorBegin.readU32();
        }
        result.image_vector_valid = true;
        result.image_resolved = pixelCount > 0 && width > 0 && height > 0 && result.pixel_count_matches_dimensions;
        return result;
    } catch (e) {
        result.image_vector_error = e.message || String(e);
        return result;
    }
}

function emitKidxResolverSummary() {
    if (!CAPTURE_KIDX_RESOLVER || resolverSummaryScheduled) return;
    resolverSummaryScheduled = true;
    setTimeout(function () {
        let uniqueLow = 0;
        let uniqueHigh = 0;
        let lowResolved = 0;
        let lowUnresolved = 0;
        let highResolved = 0;
        let highUnresolved = 0;
        for (const key of Object.keys(resolverSeenKidx)) {
            const row = resolverSeenKidx[key];
            if (row.kidx < 2967) {
                uniqueLow++;
                if (row.image_resolved) lowResolved++;
                else lowUnresolved++;
            } else {
                uniqueHigh++;
                if (row.image_resolved) highResolved++;
                else highUnresolved++;
            }
        }
        send({
            kind: 'kidx_image_resolver_snapshot_complete',
            total_calls: resolverTotalCalls,
            unique_kidx_count: uniqueLow + uniqueHigh,
            unique_low_kidx: uniqueLow,
            unique_high_kidx: uniqueHigh,
            low_kidx_calls: resolverLowCalls,
            high_kidx_calls: resolverHighCalls,
            low_kidx_resolved: lowResolved,
            low_kidx_unresolved: lowUnresolved,
            high_kidx_resolved: highResolved,
            high_kidx_unresolved: highUnresolved,
            uncontextualized_calls: resolverUncontextualizedCalls,
            omitted_unique_kidx: resolverOmittedUniqueKidx,
            unique_context_count: Object.keys(resolverSeenContexts).length,
            omitted_unique_contexts: resolverOmittedUniqueContexts,
            uiitem_renderer_resolver_callsite_count: uiitemResolverCallsiteCount,
            uiitem_renderer_context_matched_count: uiitemResolverContextMatchedCount
        });
    }, RESOLVER_OBSERVATION_MS);
}

function inspectKidxIndexEntry(nodePointer, kidx) {
    const result = {
        node_pointer: nodePointer.isNull() ? null : nodePointer.toString(),
        kidx_table_index: kidx > 0 ? kidx - 1 : null,
        kidx_table_begin: null, kidx_table_end: null, kidx_table_count: null,
        row_pointer: null, reader_index: null, reader_offset: null,
        reader_vector_begin: null, reader_vector_end: null,
        reader_vector_count: null, reader_pointer: null, error: null
    };
    try {
        if (nodePointer.isNull()) { result.error = 'null cache node'; return result; }
        if (kidx === 0) { result.error = 'KIDX zero has no KIDX-1 table entry'; return result; }
        const tableBegin = safeReadPointer(nodePointer, 0x10);
        const tableEnd = safeReadPointer(nodePointer, 0x18);
        const readersBegin = safeReadPointer(nodePointer, 0x28);
        const readersEnd = safeReadPointer(nodePointer, 0x30);
        if (tableBegin === null || tableEnd === null || readersBegin === null || readersEnd === null) {
            result.error = 'one or more index-table vector pointers are null'; return result;
        }
        result.kidx_table_begin = tableBegin.toString();
        result.kidx_table_end = tableEnd.toString();
        result.reader_vector_begin = readersBegin.toString();
        result.reader_vector_end = readersEnd.toString();
        if (tableEnd.compare(tableBegin) < 0 || readersEnd.compare(readersBegin) < 0) {
            result.error = 'vector end precedes begin'; return result;
        }
        const tableBytes = tableEnd.sub(tableBegin).toInt32();
        const readerBytes = readersEnd.sub(readersBegin).toInt32();
        if (tableBytes < 0 || tableBytes % 8 !== 0 ||
            readerBytes < 0 || readerBytes % Process.pointerSize !== 0) {
            result.error = 'index-table or reader-vector size is misaligned'; return result;
        }
        const tableCount = tableBytes / 8;
        const readerCount = readerBytes / Process.pointerSize;
        result.kidx_table_count = tableCount;
        result.reader_vector_count = readerCount;
        const tableIndex = kidx - 1;
        if (tableIndex >= tableCount) { result.error = 'KIDX-1 is outside the index table'; return result; }
        const row = tableBegin.add(tableIndex * 8);
        if (inspectMemory(row, 8).bytes_read !== 8) {
            result.error = 'KIDX table row is not fully readable'; return result;
        }
        const readerIndex = row.readU32();
        const readerOffset = row.add(4).readU32();
        result.row_pointer = row.toString();
        result.reader_index = readerIndex;
        result.reader_offset = readerOffset;
        if (readerIndex >= readerCount) { result.error = 'reader index is outside the reader vector'; return result; }
        const readerSlot = readersBegin.add(readerIndex * Process.pointerSize);
        if (inspectMemory(readerSlot, Process.pointerSize).bytes_read !== Process.pointerSize) {
            result.error = 'reader pointer slot is not fully readable'; return result;
        }
        const readerPointer = readerSlot.readPointer();
        result.reader_pointer = readerPointer.isNull() ? null : readerPointer.toString();
        return result;
    } catch (e) { result.error = e.message || String(e); return result; }
}

function attachKidxResolverHook(module) {
    if (!CAPTURE_KIDX_RESOLVER) return true;
    // The consumer keeps the ThingType in R14 and the selected 12-byte
    // reference record in R15. Capture those registers at both known callsites
    // so unrelated callers of the shared resolver cannot pollute the context.
    const pendingConsumerContextByThread = Object.create(null);
    const pendingUIItemResolverContextByThread = Object.create(null);
    let uiitemResolverCallsiteCount = 0;
    let uiitemResolverContextMatchedCount = 0;

    // Preflight every native resolver/reader entry before installing ANY
    // resolver-related Interceptor. A prior inline hook can replace an entry
    // with JMP; never attach to that trampoline or follow an unknown target.
    const consumerAddress = module.base.add(CONSUMER_RVA);
    const resolverAddress = module.base.add(RESOLVER_RVA);
    const fallbackAddress = module.base.add(FALLBACK_RVA);
    const fallbackSeekAddress = module.base.add(FALLBACK_SEEK_RVA);
    const consumerSignature = inspectMemory(consumerAddress, 19);
    const resolverSignature = inspectMemory(resolverAddress, 19);
    const fallbackSignature = inspectMemory(fallbackAddress, 19);
    const fallbackSeekSignature = inspectMemory(fallbackSeekAddress, 20);
    if (consumerSignature.hex !== EXPECTED_CONSUMER_SIGNATURE ||
        resolverSignature.hex !== EXPECTED_RESOLVER_SIGNATURE ||
        fallbackSignature.hex !== EXPECTED_FALLBACK_SIGNATURE ||
        fallbackSeekSignature.hex !== EXPECTED_FALLBACK_SEEK_SIGNATURE) {
        const startsWithNearJump = value => value !== null && value.startsWith('e9');
        send({
            kind: 'fatal',
            error: 'Native KIDX resolver/consumer signature mismatch; refusing all resolver hooks',
            likely_preexisting_inline_detour: [
                startsWithNearJump(consumerSignature.hex),
                startsWithNearJump(resolverSignature.hex),
                startsWithNearJump(fallbackSignature.hex),
                startsWithNearJump(fallbackSeekSignature.hex)
            ].some(value => value),
            consumer_rva: CONSUMER_RVA.toString(),
            resolver_rva: RESOLVER_RVA.toString(),
            consumer_actual: consumerSignature.hex,
            consumer_expected: EXPECTED_CONSUMER_SIGNATURE,
            consumer_starts_with_near_jump: startsWithNearJump(consumerSignature.hex),
            resolver_actual: resolverSignature.hex,
            resolver_expected: EXPECTED_RESOLVER_SIGNATURE,
            resolver_starts_with_near_jump: startsWithNearJump(resolverSignature.hex),
            consumer_read: consumerSignature,
            resolver_read: resolverSignature,
            fallback_rva: FALLBACK_RVA.toString(),
            fallback_expected: EXPECTED_FALLBACK_SIGNATURE,
            fallback_actual: fallbackSignature.hex,
            fallback_starts_with_near_jump: startsWithNearJump(fallbackSignature.hex),
            fallback_read: fallbackSignature,
            fallback_seek_rva: FALLBACK_SEEK_RVA.toString(),
            fallback_seek_expected: EXPECTED_FALLBACK_SEEK_SIGNATURE,
            fallback_seek_actual: fallbackSeekSignature.hex,
            fallback_seek_starts_with_near_jump: startsWithNearJump(fallbackSeekSignature.hex),
            fallback_seek_read: fallbackSeekSignature
        });
        return false;
    }

    const uiitemRendererSignature = inspectMemory(
        module.base.add(UIITEM_RENDERER_RVA), 19
    );
    const uiitemCallsite1Signature = inspectMemory(
        module.base.add(UIITEM_RESOLVER_CALLSITE_1_RVA), 5
    );
    const uiitemCallsite2Signature = inspectMemory(
        module.base.add(UIITEM_RESOLVER_CALLSITE_2_RVA), 5
    );
    const uiitemCallsiteSignaturesMatch =
        uiitemRendererSignature.hex === EXPECTED_UIITEM_RENDERER_SIGNATURE &&
        uiitemCallsite1Signature.hex === EXPECTED_UIITEM_RESOLVER_CALLSITE_1_SIGNATURE &&
        uiitemCallsite2Signature.hex === EXPECTED_UIITEM_RESOLVER_CALLSITE_2_SIGNATURE;
    if (!uiitemCallsiteSignaturesMatch) {
        send({
            kind: 'warning',
            warning: 'UIItem ThingType-renderer signature mismatch; UIItem-specific resolver hooks skipped while legacy resolver capture remains enabled',
            renderer_rva: '0x' + UIITEM_RENDERER_RVA.toString(16).toUpperCase(),
            renderer_actual: uiitemRendererSignature.hex,
            renderer_expected: EXPECTED_UIITEM_RENDERER_SIGNATURE,
            callsite_1_rva: '0x' + UIITEM_RESOLVER_CALLSITE_1_RVA.toString(16).toUpperCase(),
            callsite_1_actual: uiitemCallsite1Signature.hex,
            callsite_1_expected: EXPECTED_UIITEM_RESOLVER_CALLSITE_1_SIGNATURE,
            callsite_2_rva: '0x' + UIITEM_RESOLVER_CALLSITE_2_RVA.toString(16).toUpperCase(),
            callsite_2_actual: uiitemCallsite2Signature.hex,
            callsite_2_expected: EXPECTED_UIITEM_RESOLVER_CALLSITE_2_SIGNATURE
        });
    } else {
        const uiitemResolverCallsites = [
            { rva: UIITEM_RESOLVER_CALLSITE_1_RVA, frameRegister: 'rbp' },
            { rva: UIITEM_RESOLVER_CALLSITE_2_RVA, frameRegister: 'rdi' }
        ];
        for (const callsite of uiitemResolverCallsites) {
            Interceptor.attach(module.base.add(callsite.rva), {
                onEnter(args) {
                    const threadId = Process.getCurrentThreadId();
                    try {
                        const thingTypePointer = this.context.rbx;
                        const framePointer = callsite.frameRegister === 'rbp'
                            ? this.context.rbp : this.context.rdi;
                        const kidx = this.context.r8.toUInt32();
                        const stack = this.context.rsp;
                        const passedThingTypeId = stack.add(0x20).readU32();
                        const passedCategory = stack.add(0x28).readU32();
                        const contextData = inspectResolverContext(
                            thingTypePointer, framePointer, kidx
                        );
                        contextData.context_source = 'uiitem_thingtype_renderer_callsite';
                        contextData.callsite_rva = '0x' + callsite.rva.toString(16).toUpperCase();
                        contextData.frame_register = callsite.frameRegister;
                        contextData.resolver_argument_thingtype_id = passedThingTypeId;
                        contextData.resolver_argument_category = passedCategory;
                        contextData.resolver_arguments_match_object =
                            contextData.thingtype_id === passedThingTypeId &&
                            contextData.thingtype_category === passedCategory;
                        contextData.context_valid =
                            contextData.context_valid &&
                            contextData.resolver_arguments_match_object;
                        pendingUIItemResolverContextByThread[threadId] = contextData;
                        uiitemResolverCallsiteCount++;
                    } catch (e) {
                        pendingUIItemResolverContextByThread[threadId] = {
                            context_valid: false,
                            context_source: 'uiitem_thingtype_renderer_callsite_error',
                            callsite_rva: '0x' + callsite.rva.toString(16).toUpperCase(),
                            context_error: e.message || String(e)
                        };
                    }
                }
            });
        }
    }

    for (const callsiteRva of [0x28dd61, 0x28dfb5]) {
        Interceptor.attach(module.base.add(callsiteRva), {
            onEnter(args) {
                try {
                    const kidx = this.context.r8.toUInt32();
                    // The first resolver call uses R15 as the selected
                    // frame record; the second uses R13. Do not reuse R15
                    // for both call sites or Item contexts can be misattributed.
                    const firstResolverCall = callsiteRva === 0x28dd61;
                    const frameRegister = firstResolverCall ? 'r15' : 'r13';
                    const framePointer = firstResolverCall
                        ? this.context.r15 : this.context.r13;
                    const contextData = inspectResolverContext(
                        this.context.r14, framePointer, kidx
                    );
                    pendingConsumerContextByThread[Process.getCurrentThreadId()] = {
                        ...contextData,
                        context_source: 'consumer_callsite',
                        callsite_rva: '0x' + callsiteRva.toString(16).toUpperCase(),
                        frame_register: frameRegister,
                        callsite_kidx: kidx
                    };
                } catch (e) {
                    pendingConsumerContextByThread[Process.getCurrentThreadId()] = {
                        context_valid: false,
                        context_source: 'consumer_callsite_error',
                        callsite_rva: '0x' + callsiteRva.toString(16).toUpperCase(),
                        context_error: e.message || String(e)
                    };
                }
            }
        });
    }
    const pendingKidxFallbackByThread = Object.create(null);
    Interceptor.attach(fallbackAddress, {
        onEnter(args) {
            const threadId = Process.getCurrentThreadId();
            const kidx = args[2].toUInt32();
            const stack = this.context.rsp;
            const info = {
                kind: 'kidx_fallback_lookup_enter',
                thread_id: threadId,
                kidx: kidx,
                thingtype_id: null,
                thingtype_category: null,
                output_slot_pointer: null,
                entry_metadata: null,
                ...inspectKidxIndexEntry(args[1], kidx),
                seek_observed: false
            };
            try { info.thingtype_id = stack.add(0x28).readU32(); } catch (e) {}
            try { info.thingtype_category = stack.add(0x30).readU32(); } catch (e) {}
            try {
                const outputSlot = stack.add(0x38).readPointer();
                info.output_slot_pointer = outputSlot.isNull() ? null : outputSlot.toString();
            } catch (e) {}
            try { info.entry_metadata = stack.add(0x40).readU32(); } catch (e) {}
            pendingKidxFallbackByThread[threadId] = info;
            this.captureInfo = info;
            send(info);
        },
        onLeave(retval) {
            const info = this.captureInfo;
            if (info === undefined) return;
            info.fallback_return_pointer = retval.toString();
            if (!info.seek_observed) send({...info, kind: 'kidx_fallback_lookup_without_seek'});
            const threadId = Process.getCurrentThreadId();
            if (pendingKidxFallbackByThread[threadId] === info)
                delete pendingKidxFallbackByThread[threadId];
        }
    });

    Interceptor.attach(fallbackSeekAddress, {
        onEnter(args) {
            let returnRva = null;
            try { returnRva = this.returnAddress.sub(module.base).toUInt32(); } catch (e) {}
            if (returnRva !== 0x29cf93) return;
            const threadId = Process.getCurrentThreadId();
            const info = pendingKidxFallbackByThread[threadId];
            if (info === undefined) return;
            info.seek_observed = true;
            const actualReader = args[0];
            const actualOffset = args[1].toUInt32();
            send({
                kind: 'kidx_fallback_seek',
                thread_id: threadId,
                kidx: info.kidx,
                thingtype_id: info.thingtype_id,
                thingtype_category: info.thingtype_category,
                cache_node_pointer: info.node_pointer,
                kidx_table_index: info.kidx_table_index,
                kidx_table_count: info.kidx_table_count,
                row_pointer: info.row_pointer,
                reader_index: info.reader_index,
                reader_offset: info.reader_offset,
                reader_pointer_from_table: info.reader_pointer,
                reader_pointer_actual: actualReader.toString(),
                seek_offset_actual: actualOffset,
                reader_pointer_matches_table:
                    info.reader_pointer !== null && info.reader_pointer === actualReader.toString(),
                seek_offset_matches_table:
                    Number.isInteger(info.reader_offset) && info.reader_offset === actualOffset,
                seek_callsite_rva: '0x29CF8E',
                seek_return_rva: '0x29CF93',
                index_entry_error: info.error
            });
        }
    });

    Interceptor.attach(resolverAddress, {
        onEnter(args) {
            this.kidx = args[2].toUInt32();
            this.outputPointerSlot = args[0];
            const threadId = Process.getCurrentThreadId();
            const uiitemContext = pendingUIItemResolverContextByThread[threadId];
            delete pendingUIItemResolverContextByThread[threadId];
            const consumerContext = pendingConsumerContextByThread[threadId];
            delete pendingConsumerContextByThread[threadId];
            if (uiitemContext !== undefined &&
                uiitemContext.record_kidx === this.kidx) {
                this.contextData = uiitemContext;
                uiitemResolverContextMatchedCount++;
            } else if (consumerContext !== undefined &&
                consumerContext.callsite_kidx === this.kidx) {
                this.contextData = consumerContext;
            } else {
                this.contextData = {
                    ...inspectResolverContext(
                        this.context.r14, this.context.r15, this.kidx
                    ),
                    context_source: 'resolver_entry'
                };
            }
        },
        onLeave() {
            if (this.kidx === 0) return;
            resolverTotalCalls++;
            if (this.kidx < 2967) resolverLowCalls++;
            else resolverHighCalls++;
            if (!this.contextData.context_valid) resolverUncontextualizedCalls++;

            const key = String(this.kidx);
            let imagePointer = ptr(0);
            let outputReadError = null;
            try {
                imagePointer = this.outputPointerSlot.readPointer();
            } catch (e) {
                outputReadError = e.message || String(e);
            }
            const imageInfo = inspectResolverImage(imagePointer);
            if (this.contextData.context_valid) {
                const contextKey = [
                    this.kidx,
                    this.contextData.thingtype_pointer,
                    this.contextData.reference_index
                ].join('|');
                const previousContext = resolverSeenContexts[contextKey];
                if (previousContext === undefined) {
                    if (Object.keys(resolverSeenContexts).length < MAX_RESOLVER_CONTEXTS) {
                        const contextResult = {
                            kind: 'kidx_image_resolver_context_result',
                            kidx: this.kidx,
                            low_high_namespace: this.kidx < 2967 ? 'low' : 'high',
                            calls: 1,
                            thread_id: Process.getCurrentThreadId(),
                            output_pointer_read_error: outputReadError,
                            ...this.contextData,
                            ...imageInfo
                        };
                        resolverSeenContexts[contextKey] = contextResult;
                        send(contextResult);
                    } else {
                        resolverOmittedUniqueContexts++;
                    }
                } else {
                    previousContext.calls++;
                    if (!previousContext.image_resolved && imageInfo.image_resolved) {
                        Object.assign(previousContext, imageInfo);
                        previousContext.output_pointer_read_error = outputReadError;
                        send({
                            kind: 'kidx_image_resolver_context_image_update',
                            kidx: this.kidx,
                            thingtype_pointer: this.contextData.thingtype_pointer,
                            thingtype_category: this.contextData.thingtype_category,
                            thingtype_id: this.contextData.thingtype_id,
                            reference_index: this.contextData.reference_index,
                            ...imageInfo
                        });
                    }
                }
            }
            const previous = resolverSeenKidx[key];
            if (previous !== undefined) {
                previous.calls++;
                if (!previous.context_valid && this.contextData.context_valid) {
                    Object.assign(previous, this.contextData);
                    send({
                        kind: 'kidx_image_resolver_context_update',
                        kidx: this.kidx,
                        ...this.contextData
                    });
                }
                if (!previous.image_resolved && imageInfo.image_resolved) {
                    Object.assign(previous, imageInfo);
                    previous.output_pointer_read_error = outputReadError;
                    send({
                        kind: 'kidx_image_resolver_image_update',
                        kidx: this.kidx,
                        output_pointer_read_error: outputReadError,
                        ...imageInfo
                    });
                }
                return;
            }
            if (Object.keys(resolverSeenKidx).length >= MAX_RESOLVER_CONTEXTS) {
                resolverOmittedUniqueKidx++;
                return;
            }
            const result = {
                kind: 'kidx_image_resolver_result',
                kidx: this.kidx,
                low_high_namespace: this.kidx < 2967 ? 'low' : 'high',
                calls: 1,
                thread_id: Process.getCurrentThreadId(),
                output_pointer_read_error: outputReadError,
                ...this.contextData,
                ...imageInfo
            };
            resolverSeenKidx[key] = result;
            send(result);
        }
    });
    resolverHookInstalled = true;
    return true;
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
        const resolverReady = attachKidxResolverHook(mod);
        if (resolverReady) {
            const target = mod.base.add(HOOK_RVA);
            send({
                kind: 'ready',
                module: mod.name,
                base: mod.base.toString(),
                size: mod.size,
                hook_rva: HOOK_RVA.toString(),
                hook_address: target.toString(),
                signature: actualSignature,
                resolver_hook_installed: resolverHookInstalled,
                resolver_rva: CAPTURE_KIDX_RESOLVER ? RESOLVER_RVA.toString() : null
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
                    captureTargetItem383(this.manager);
                    if (inventoryCaptured && CAPTURE_FRAME_REFERENCES)
                        scheduleFrameReferenceSnapshot(this.manager, vectors);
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
}
""".replace("__MAX_EVENTS__", str(max_events)) \
    .replace("__CAPTURE_FRAME_REFERENCES__", "true" if capture_frame_references else "false") \
    .replace("__MAX_FRAME_OBJECTS__", str(max_frame_objects)) \
    .replace("__FRAME_BATCH_SIZE__", str(frame_batch_size)) \
    .replace("__MAX_FRAME_REFERENCES_PER_OBJECT__", str(max_frame_references_per_object)) \
    .replace("__MAX_FRAME_REFERENCE_RECORDS__", str(max_frame_reference_records)) \
    .replace("__FRAME_REFERENCE_KIDX_FILTER_ENABLED__", "true" if frame_reference_kidx_filter else "false") \
    .replace("__CAPTURE_KIDX_RESOLVER__", "true" if capture_kidx_resolver else "false") \
    .replace("__RESOLVER_OBSERVATION_MS__", str(resolver_observation_seconds * 1000)) \
    .replace("__MAX_RESOLVER_CONTEXTS__", str(max_resolver_contexts)) \
    .replace("__EXPECTED_CONSUMER_SIGNATURE__", consumer_signature_hex) \
    .replace("__EXPECTED_RESOLVER_SIGNATURE__", resolver_signature_hex) \
    .replace("__EXPECTED_UIITEM_RENDERER_SIGNATURE__", uiitem_renderer_signature_hex) \
    .replace("__EXPECTED_UIITEM_RESOLVER_CALLSITE_1_SIGNATURE__", uiitem_resolver_callsite_1_hex) \
    .replace("__EXPECTED_UIITEM_RESOLVER_CALLSITE_2_SIGNATURE__", uiitem_resolver_callsite_2_hex) \
    .replace("__EXPECTED_FALLBACK_SIGNATURE__", EXPECTED_FALLBACK_SIGNATURE.hex()) \
    .replace("__EXPECTED_FALLBACK_SEEK_SIGNATURE__", EXPECTED_FALLBACK_SEEK_SIGNATURE.hex()) \
    .replace("__EXPECTED_SIGNATURE__", signature_hex)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--process", default=DEFAULT_PROCESS)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--duration", type=int, default=300)
    parser.add_argument("--max-events", type=int, default=10000)
    parser.add_argument("--capture-frame-references", action="store_true")
    parser.add_argument("--max-frame-reference-objects", type=int, default=100000)
    parser.add_argument("--frame-batch-size", type=int, default=512)
    parser.add_argument("--max-frame-references-per-object", type=int, default=4096)
    parser.add_argument("--max-frame-reference-records", type=int, default=2000000)
    parser.add_argument("--frame-reference-kidx-filter", action="store_true", help="Emit only ThingTypes referencing one of the 45 offset-4 KIDX keys")
    parser.add_argument("--capture-kidx-resolver", action="store_true")
    parser.add_argument("--resolver-observation-seconds", type=int, default=15)
    parser.add_argument("--max-resolver-contexts", type=int, default=50000)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("Saidas/pxg_getthingtypes_runtime_capture.jsonl"),
    )
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.duration < 1 or args.max_events < 1:
        parser.error("--duration and --max-events must be positive")
    if min(args.max_frame_reference_objects, args.frame_batch_size,
           args.max_frame_references_per_object, args.max_frame_reference_records,
           args.max_resolver_contexts, args.resolver_observation_seconds) < 1:
        parser.error("capture limits and resolver observation seconds must be positive")
    if args.capture_kidx_resolver and args.duration <= args.resolver_observation_seconds:
        parser.error("--duration must exceed --resolver-observation-seconds")

    if args.self_test:
        offsets = [0x60 + category * 0x18 for category in range(4)]
        if offsets != [0x60, 0x78, 0x90, 0xA8]:
            raise SystemExit("category offset self-test failed")
        if len(EXPECTED_SIGNATURE) != 20:
            raise SystemExit("native signature length self-test failed")
        if len(EXPECTED_CONSUMER_SIGNATURE) != 19 or len(EXPECTED_RESOLVER_SIGNATURE) != 19:
            raise SystemExit("native resolver signature length self-test failed")
        if len(EXPECTED_FALLBACK_SIGNATURE) != 19 or len(EXPECTED_FALLBACK_SEEK_SIGNATURE) != 20:
            raise SystemExit("native fallback signature length self-test failed")
        if len(EXPECTED_UIITEM_RENDERER_SIGNATURE) != 19:
            raise SystemExit("UIItem renderer signature length self-test failed")
        if len(EXPECTED_UIITEM_RESOLVER_CALLSITE_1_SIGNATURE) != 5 or len(EXPECTED_UIITEM_RESOLVER_CALLSITE_2_SIGNATURE) != 5:
            raise SystemExit("UIItem resolver callsite signature length self-test failed")
        agent = build_agent(
            10, capture_frame_references=True, capture_kidx_resolver=True,
            frame_reference_kidx_filter=True
        )
        placeholders = [
            "__MAX_FRAME_REFERENCE_RECORDS__", "__CAPTURE_KIDX_RESOLVER__",
            "__RESOLVER_OBSERVATION_MS__", "__MAX_RESOLVER_CONTEXTS__",
            "__EXPECTED_CONSUMER_SIGNATURE__", "__EXPECTED_RESOLVER_SIGNATURE__",
            "__EXPECTED_UIITEM_RENDERER_SIGNATURE__",
            "__EXPECTED_UIITEM_RESOLVER_CALLSITE_1_SIGNATURE__",
            "__EXPECTED_UIITEM_RESOLVER_CALLSITE_2_SIGNATURE__",
            "__EXPECTED_FALLBACK_SIGNATURE__", "__EXPECTED_FALLBACK_SEEK_SIGNATURE__",
        ]
        if any(token in agent for token in placeholders):
            raise SystemExit("capture agent template replacement self-test failed")
        if "scheduleFrameReferenceSnapshot" not in agent or "kidx_image_resolver_result" not in agent:
            raise SystemExit("frame/resolver agent template self-test failed")
        if "captureTargetItem383" not in agent or "item383_frame_reference_snapshot" not in agent:
            raise SystemExit("targeted Item 383 snapshot self-test failed")
        if "manager.add(0x60)" not in agent or "thingtype_id: 383" not in agent:
            raise SystemExit("targeted Item 383 vector lookup self-test failed")
        if "setTimeout(sendNextBatch, 0)" not in agent:
            raise SystemExit("frame snapshot batch scheduler self-test failed")
        if "thingtype_frame_reference_scan_progress" not in agent:
            raise SystemExit("frame snapshot progress event self-test failed")
        if "FRAME_REFERENCE_KIDX_FILTER[reference.kidx] === true" not in agent:
            raise SystemExit("frame-reference KIDX filter self-test failed")
        resolver_only_agent = build_agent(
            10, capture_frame_references=False, capture_kidx_resolver=True
        )
        if "consumer_callsite" not in resolver_only_agent:
            raise SystemExit("resolver callsite correlation self-test failed")
        if "uiitem_thingtype_renderer_callsite" not in resolver_only_agent or "0x293158" not in resolver_only_agent or "0x29364c" not in resolver_only_agent:
            raise SystemExit("UIItem ThingType renderer callsite capture self-test failed")
        if "kidx_image_resolver_context_result" not in resolver_only_agent:
            raise SystemExit("per-ThingType resolver context capture self-test failed")
        if "thingtype_category" not in resolver_only_agent or "thingtype_id" not in resolver_only_agent:
            raise SystemExit("ThingType identity capture self-test failed")
        if "kidx_fallback_seek" not in resolver_only_agent or "inspectKidxIndexEntry" not in resolver_only_agent:
            raise SystemExit("KIDX fallback table/seek capture self-test failed")
        if "reader_pointer_matches_table" not in resolver_only_agent or "seek_offset_matches_table" not in resolver_only_agent:
            raise SystemExit("KIDX fallback mapping validation self-test failed")
        if "0x28dd61" not in resolver_only_agent or "0x28dfb5" not in resolver_only_agent:
            raise SystemExit("resolver callsite RVA self-test failed")
        preflight_index = resolver_only_agent.find("Preflight every native resolver")
        consumer_hook_index = resolver_only_agent.find("Interceptor.attach(module.base.add(callsiteRva)")
        if preflight_index < 0 or consumer_hook_index < 0 or preflight_index >= consumer_hook_index:
            raise SystemExit("resolver signature preflight ordering self-test failed")
        if "likely_preexisting_inline_detour" not in resolver_only_agent or "startsWithNearJump" not in resolver_only_agent:
            raise SystemExit("resolver inline-detour diagnostic self-test failed")
        with tempfile.TemporaryDirectory() as temporary_dir:
            gzip_path = Path(temporary_dir) / "capture.jsonl.gz"
            with open_capture_output(gzip_path) as handle:
                handle.write(json.dumps({"kind": "gzip_self_test"}) + chr(10))
            with gzip.open(gzip_path, "rt", encoding="utf-8") as handle:
                if json.loads(handle.readline()).get("kind") != "gzip_self_test":
                    raise SystemExit("gzip capture output self-test failed")
        print(json.dumps({
            "status": "PASS",
            "gzip_output": True,
            "frame_batch_size_default": 512,
            "category_offsets": ["0x{:X}".format(v) for v in offsets],
            "signature_bytes": len(EXPECTED_SIGNATURE),
            "frame_reference_record_bytes": 12,
            "frame_vector_header_offset": "0xB0",
            "consumer_rva": "0x{:X}".format(CONSUMER_RVA),
            "resolver_rva": "0x{:X}".format(RESOLVER_RVA),
            "resolver_consumer_callsites": ["0x28DD61", "0x28DFB5"],
            "resolver_only_capture": True,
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
    counts: dict[str, int] = {
        "ready": 0,
        "fatal": 0,
        "getthingtypes_return": 0,
        "thingtype_frame_reference_batch": 0,
        "thingtype_frame_reference_scan_progress": 0,
        "kidx_image_resolver_result": 0,
        "kidx_image_resolver_context_result": 0,
        "kidx_image_resolver_context_image_update": 0,
        "kidx_image_resolver_context_update": 0,
        "kidx_fallback_lookup_enter": 0,
        "kidx_fallback_seek": 0,
        "kidx_fallback_lookup_without_seek": 0,
        "uiitem_renderer_resolver_context_events": 0,
    }
    fatal_seen = False
    snapshot_complete = False
    resolver_summary_complete = False
    session: Any = None
    script: Any = None

    with open_capture_output(args.output) as output_handle:
        def on_message(message: dict[str, Any], data: Any) -> None:
            nonlocal fatal_seen, snapshot_complete, resolver_summary_complete
            if message.get("type") == "send":
                payload = message.get("payload", {})
                kind = payload.get("kind", "event")
                counts[kind] = counts.get(kind, 0) + 1
                if (
                    kind in (
                        "kidx_image_resolver_result",
                        "kidx_image_resolver_context_result",
                        "kidx_image_resolver_context_update",
                        "kidx_image_resolver_context_image_update",
                    )
                    and payload.get("context_source") == "uiitem_thingtype_renderer_callsite"
                    and payload.get("context_valid") is True
                ):
                    counts["uiitem_renderer_resolver_context_events"] += 1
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
                elif kind == "thingtype_frame_reference_batch":
                    batch_index = payload.get("batch_index", 0)
                    if batch_index == 0 or (batch_index + 1) % 25 == 0:
                        print(
                            "Captured frame-reference batch {}/{} objects={}".format(
                                batch_index + 1,
                                payload.get("batch_count"),
                                len(payload.get("objects", [])),
                            )
                        )
                elif kind == "thingtype_frame_reference_scan_progress":
                    scanned = payload.get("objects_scanned", 0)
                    total = payload.get("objects_total", 0)
                    percent = (100.0 * scanned / total) if total else 100.0
                    print(
                        "Scan progress: {}/{} objects ({:.1f}%) | batches {}/{} | matches={} | errors={} | truncated={}".format(
                            scanned,
                            total,
                            percent,
                            payload.get("batches_completed"),
                            payload.get("batch_count"),
                            payload.get("matched_objects"),
                            payload.get("read_errors"),
                            payload.get("truncated_vectors"),
                        ),
                        flush=True,
                    )
                elif kind == "thingtype_frame_reference_snapshot_complete":
                    snapshot_complete = True
                    print(
                        "Frame-reference snapshot complete: unique_objects={} slots={} errors={} truncated={} object_memory_errors={}".format(
                            payload.get("captured_object_count"),
                            payload.get("slot_count"),
                            payload.get("read_error_count"),
                            payload.get("truncated_vector_count"),
                            payload.get("object_memory_error_count"),
                        )
                    )
                elif kind == "kidx_image_resolver_result":
                    if counts[kind] <= 15:
                        print(
                            "KIDX resolver: kidx={} namespace={} resolved={} size={}x{} pixels={} context={}".format(
                                payload.get("kidx"),
                                payload.get("low_high_namespace"),
                                payload.get("image_resolved"),
                                payload.get("image_width"),
                                payload.get("image_height"),
                                payload.get("pixel_count"),
                                payload.get("context_valid"),
                            )
                        )
                elif kind == "kidx_fallback_seek":
                    if counts[kind] <= 20:
                        print(
                            "KIDX fallback seek: category={} thingtype={} kidx={} reader_index={} offset={} table_match={}".format(
                                payload.get("thingtype_category"), payload.get("thingtype_id"),
                                payload.get("kidx"), payload.get("reader_index"),
                                payload.get("seek_offset_actual"),
                                payload.get("reader_pointer_matches_table") and payload.get("seek_offset_matches_table"),
                            )
                        )
                elif kind == "kidx_image_resolver_context_result":
                    print(
                        "KIDX ThingType context: category={} id={} ref={} kidx={} resolved={} size={}x{}".format(
                            payload.get("thingtype_category"),
                            payload.get("thingtype_id"),
                            payload.get("reference_index"),
                            payload.get("kidx"),
                            payload.get("image_resolved"),
                            payload.get("image_width"),
                            payload.get("image_height"),
                        )
                    )
                elif kind == "kidx_image_resolver_snapshot_complete":
                    resolver_summary_complete = True
                    print("KIDX resolver summary: {}".format(json.dumps(payload, sort_keys=True)))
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
            script = session.create_script(build_agent(
                args.max_events,
                capture_frame_references=args.capture_frame_references,
                max_frame_objects=args.max_frame_reference_objects,
                frame_batch_size=args.frame_batch_size,
                max_frame_references_per_object=args.max_frame_references_per_object,
                max_frame_reference_records=args.max_frame_reference_records,
                capture_kidx_resolver=args.capture_kidx_resolver,
                resolver_observation_seconds=args.resolver_observation_seconds,
                max_resolver_contexts=args.max_resolver_contexts,
                frame_reference_kidx_filter=args.frame_reference_kidx_filter,
            ))
            script.on("message", on_message)
            script.load()
            print("Attached to PID {} ({}).".format(pid, args.process))
            if args.capture_frame_references:
                print("Open the PXG screen that initializes the animation/effect preview lists.")
            elif args.capture_kidx_resolver:
                print("Leave PXG running and show an item in a UIItem widget/list.")
            if args.capture_frame_references:
                print("Frame-reference snapshot is enabled; the probe will read each unique ThingType pointer after the getter returns.")
            if args.capture_kidx_resolver:
                print("KIDX resolver capture is enabled; the probe records decoded image dimensions and pixel-vector validity.")
                print("Legacy consumer contexts use R14/R15 at 0x28DC40. UIItem contexts use RBX plus RBP/RDI at 0x293158/0x29364C.")
                print("Show the target item in a UIItem widget/list while capture is running; no animation/effect preview is required.")
            print("Capture window: {} seconds.".format(args.duration))
            print("Output: {}".format(args.output.resolve()))
            deadline = time.monotonic() + args.duration
            while time.monotonic() < deadline and not fatal_seen:
                if snapshot_complete and (
                    not args.capture_kidx_resolver or resolver_summary_complete
                ):
                    break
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
    if (
        counts.get("getthingtypes_return", 0) == 0
        and counts.get("uiitem_renderer_resolver_context_events", 0) == 0
    ):
        print(
            "No getThingTypes getter or UIItem renderer resolver context was observed. "
            "Keep PXG open, show an item in a UIItem widget/list, and run the capture again.",
            file=sys.stderr,
        )
        return 6
    if args.capture_frame_references and not snapshot_complete:
        print(
            "Frame-reference snapshot did not complete. Check that the preview-list getter was triggered and rerun.",
            file=sys.stderr,
        )
        return 7
    if args.capture_kidx_resolver and args.capture_frame_references and not resolver_summary_complete:
        print(
            "KIDX resolver observation did not complete. Keep the raw JSONL and inspect the capture log.",
            file=sys.stderr,
        )
        return 9
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
