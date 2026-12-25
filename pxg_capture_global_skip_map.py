#!/usr/bin/env python3
"""Capture the PXG global generic-attribute skip map during loadDat/loadDatExtra.

The hook is read-only. It records the U16 count + U16 key/value pairs at the
0x2851B0 entry point and independently snapshots the resulting manager tree.
"""
from __future__ import annotations

import argparse
import json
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
HOOK_RVA = 0x2851B0


def build_agent(max_events: int) -> str:
    return r"""
'use strict';

const MAX_EVENTS = __MAX_EVENTS__;
const HOOK_RVA = ptr('0x2851b0');
const GLOBAL_THINGS_POINTER_SLOT_RVA = ptr('0x1178990');
let moduleBase = ptr(0);
let eventCount = 0;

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

function safeReadU64(address, offset) {
    try { return address.add(offset).readU64().toString(); } catch (e) { return null; }
}

function safeReadPointer(address, offset) {
    try { return address.add(offset).readPointer(); } catch (e) { return null; }
}

function bytesToHex(address, length) {
    try {
        if (address.isNull() || length <= 0)
            return null;
        const range = Process.findRangeByAddress(address);
        if (range === null || range.protection.indexOf('r') === -1)
            return null;
        const available = range.base.add(range.size).sub(address).toInt32();
        const count = Math.max(0, Math.min(length, available));
        if (count === 0)
            return null;
        const bytes = new Uint8Array(address.readByteArray(count));
        let output = '';
        for (let i = 0; i < bytes.length; i++)
            output += bytes[i].toString(16).padStart(2, '0');
        return output;
    } catch (e) {
        return null;
    }
}

function inspectStream(reader) {
    const result = {
        reader_pointer: ptrText(reader),
        buffered_mode: safeReadU8(reader, 0x4d),
        cursor: safeReadU32(reader, 0x48),
        buffer_size: safeReadU32(reader, 0x50),
        buffer_pointer: null,
        entry_count: null,
        entries: [],
        entries_truncated: false,
        raw_table_hex: null,
        error: null
    };

    try {
        const data = safeReadPointer(reader, 0x58);
        result.buffer_pointer = data === null ? null : ptrText(data);
        if (result.buffered_mode !== 1 || data === null || data.isNull()) {
            result.error = 'reader is not in buffered mode or buffer pointer is null';
            return result;
        }
        const cursor = result.cursor;
        const size = result.buffer_size;
        if (!Number.isInteger(cursor) || !Number.isInteger(size) || cursor < 0 || size < cursor + 2) {
            result.error = 'invalid reader cursor/buffer bounds';
            return result;
        }

        const count = data.add(cursor).readU16();
        const totalBytes = 2 + count * 4;
        if (cursor + totalBytes > size) {
            result.entry_count = count;
            result.error = 'skip-map table exceeds buffered stream bounds';
            return result;
        }

        result.entry_count = count;
        result.raw_table_hex = bytesToHex(data.add(cursor), totalBytes);
        for (let i = 0; i < count; i++) {
            const record = data.add(cursor + 2 + i * 4);
            result.entries.push({
                attribute_id: record.readU16(),
                skip_size_or_mode: record.add(2).readU16()
            });
        }
        return result;
    } catch (e) {
        result.error = e.message || String(e);
        return result;
    }
}

function inspectTree(manager) {
    const result = {
        sentinel: ptrText(manager.add(0x208)),
        root: null,
        declared_count: safeReadU64(manager, 0x228),
        entries: [],
        visited_count: 0,
        truncated: false,
        error: null
    };

    try {
        const sentinel = manager.add(0x208);
        const root = safeReadPointer(manager, 0x210);
        result.root = root === null ? null : ptrText(root);
        if (root === null || root.isNull())
            return result;

        const stack = [];
        const visited = Object.create(null);
        let current = root;
        const maxNodes = 65535;

        while ((!current.isNull() && !current.equals(sentinel)) || stack.length > 0) {
            while (!current.isNull() && !current.equals(sentinel)) {
                const key = ptrText(current);
                if (visited[key]) {
                    result.error = 'cycle detected while traversing global skip-map tree';
                    current = ptr(0);
                    break;
                }
                visited[key] = true;
                stack.push(current);
                const left = safeReadPointer(current, 0x10);
                current = left === null ? ptr(0) : left;
                if (stack.length > maxNodes) {
                    result.truncated = true;
                    current = ptr(0);
                    break;
                }
            }
            if (stack.length === 0)
                break;
            const node = stack.pop();
            result.visited_count++;
            if (result.entries.length < maxNodes) {
                result.entries.push({
                    attribute_id: safeReadU16(node, 0x20),
                    skip_size_or_mode: safeReadU16(node, 0x22),
                    node_pointer: ptrText(node)
                });
            } else {
                result.truncated = true;
                break;
            }
            const right = safeReadPointer(node, 0x18);
            current = right === null ? ptr(0) : right;
        }
        if (result.visited_count >= maxNodes)
            result.truncated = true;
        return result;
    } catch (e) {
        result.error = e.message || String(e);
        return result;
    }
}

function attachLoadMethod(rva, methodName) {
    const target = moduleBase.add(ptr(rva));
    Interceptor.attach(target, {
        onEnter(args) {
            this.methodName = methodName;
            this.methodSequence = Date.now();
            this.methodThis = args[0];
            send({
                kind: 'load_method_enter',
                method: methodName,
                method_rva: rva,
                timestamp_ms: Date.now(),
                thread_id: this.threadId,
                return_address: ptrText(this.returnAddress),
                this_pointer: ptrText(args[0]),
                arg1: ptrText(args[1]),
                arg2: ptrText(args[2]),
                arg3: ptrText(args[3])
            });
        },
        onLeave(retval) {
            send({
                kind: 'load_method_leave',
                method: this.methodName,
                method_rva: rva,
                timestamp_ms: Date.now(),
                thread_id: this.threadId,
                this_pointer: ptrText(this.methodThis),
                return_value: ptrText(retval)
            });
        }
    });
}

const mod = Process.findModuleByName('pxgme.exe');
if (mod === null) {
    send({ kind: 'fatal', error: 'Module pxgme.exe not found' });
} else {
    moduleBase = mod.base;
    attachLoadMethod('0x28a7b0', 'loadDat');
    attachLoadMethod('0x287470', 'loadDatExtra');
    const target = mod.base.add(HOOK_RVA);
    const globalManager = safeReadPointer(mod.base, GLOBAL_THINGS_POINTER_SLOT_RVA.toInt32());
    send({
        kind: 'ready',
        module: mod.name,
        base: mod.base.toString(),
        size: mod.size,
        hook_rva: HOOK_RVA.toString(),
        hook_address: target.toString(),
        global_things_pointer_slot: mod.base.add(GLOBAL_THINGS_POINTER_SLOT_RVA).toString(),
        global_things_pointer_at_attach: globalManager === null ? null : ptrText(globalManager)
    });

    Interceptor.attach(target, {
        onEnter(args) {
            eventCount++;
            if (eventCount > MAX_EVENTS)
                return;

            this.sequence = eventCount;
            this.manager = args[0];
            this.reader_holder = args[1];
            this.reader = ptr(0);
            this.stream_snapshot = null;
            try {
                if (!this.reader_holder.isNull())
                    this.reader = this.reader_holder.readPointer();
                if (!this.reader.isNull())
                    this.stream_snapshot = inspectStream(this.reader);
            } catch (e) {
                this.stream_snapshot = { error: e.message || String(e) };
            }

            send({
                kind: 'global_skip_map_enter',
                sequence: this.sequence,
                timestamp_ms: Date.now(),
                thread_id: this.threadId,
                caller: ptrText(this.returnAddress),
                manager_pointer: ptrText(this.manager),
                global_things_pointer: ptrText(safeReadPointer(moduleBase, GLOBAL_THINGS_POINTER_SLOT_RVA.toInt32())),
                manager_matches_global_things: (() => { const p = safeReadPointer(moduleBase, GLOBAL_THINGS_POINTER_SLOT_RVA.toInt32()); return p !== null && this.manager.equals(p); })(),
                reader_holder_pointer: ptrText(this.reader_holder),
                stream: this.stream_snapshot
            });
        },

        onLeave(retval) {
            if (this.sequence === undefined)
                return;
            send({
                kind: 'global_skip_map_complete',
                sequence: this.sequence,
                timestamp_ms: Date.now(),
                manager_pointer: ptrText(this.manager),
                return_value: ptrText(retval),
                tree: inspectTree(this.manager)
            });
        }
    });
}
""".replace("__MAX_EVENTS__", str(max_events))


def cleanup_frida(script: Any, session: Any, timeout: float = 5.0) -> bool:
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

    thread = threading.Thread(target=worker, name="frida-cleanup", daemon=True)
    thread.start()
    thread.join(timeout)
    return not thread.is_alive()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=DEFAULT_EXE)
    parser.add_argument("--process", default="pxgme.exe")
    parser.add_argument("--pid", type=int)
    parser.add_argument("--spawn", action="store_true",
                        help="start pxgme.exe under Frida before initialization")
    parser.add_argument("--duration", type=int, default=180)
    parser.add_argument("--max-events", type=int, default=8)
    parser.add_argument("--output", type=Path,
                        default=Path("Saidas/pxg_global_skip_map_capture.jsonl"))
    args = parser.parse_args()

    if args.duration < 1 or args.max_events < 1:
        parser.error("--duration and --max-events must be positive")

    device = frida.get_local_device()
    spawned_pid = None
    if args.spawn:
        exe = args.exe.expanduser().resolve()
        if not exe.is_file():
            print("Executable not found: {}".format(exe), file=sys.stderr)
            return 2
        spawned_pid = device.spawn([str(exe)], cwd=str(exe.parent))
        pid = spawned_pid
    elif args.pid is not None:
        pid = args.pid
    else:
        matches = [
            item for item in device.enumerate_processes()
            if item.name.casefold() == args.process.casefold()
        ]
        if not matches:
            print("Process {} not found. Use --spawn or start PXG first.".format(
                args.process
            ), file=sys.stderr)
            return 2
        if len(matches) > 1:
            print("Multiple matching processes; select one with --pid:")
            for item in matches:
                print("  PID {}  {}".format(item.pid, item.name))
            return 2
        pid = matches[0].pid

    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        args.output.unlink()

    session = None
    script = None
    counts: dict[str, int] = {}
    started = None
    stop_reason = "setup_failed"

    def on_message(message, data):
        if message.get("type") == "send":
            payload = message.get("payload", {})
            kind = payload.get("kind", "event")
            counts[kind] = counts.get(kind, 0) + 1
            if started is not None:
                payload["host_elapsed_seconds"] = round(time.monotonic() - started, 6)
            with args.output.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
            if kind in ("ready", "fatal"):
                print(json.dumps(payload, ensure_ascii=False))
            elif kind == "global_skip_map_enter":
                stream = payload.get("stream") or {}
                print("Skip-map call #{}: count={} cursor={} mode={}".format(
                    payload.get("sequence"), stream.get("entry_count"),
                    stream.get("cursor"), stream.get("buffered_mode")
                ))
            elif kind == "global_skip_map_complete":
                tree = payload.get("tree") or {}
                print("Skip-map #{} captured {} tree entries.".format(
                    payload.get("sequence"), tree.get("visited_count")
                ))
        elif message.get("type") == "error":
            print(message.get("stack", message), file=sys.stderr)

    try:
        session = device.attach(pid)
        script = session.create_script(build_agent(args.max_events))
        script.on("message", on_message)
        started = time.monotonic()
        script.load()
        if spawned_pid is not None:
            device.resume(spawned_pid)
            print("PXG resumed; capturing loadDat/loadDatExtra calls.")
        else:
            print("Attached to PID {}; waiting for skip-map calls.".format(pid))
        print("Output: {}".format(args.output.resolve()))
        deadline = started + args.duration
        while time.monotonic() < deadline:
            time.sleep(0.25)
        stop_reason = "duration_elapsed"
    except KeyboardInterrupt:
        stop_reason = "keyboard_interrupt"
        print("Capture stopped by user.")
    except frida.ProcessNotFoundError:
        stop_reason = "process_not_found"
        print("PXG exited before capture completed.", file=sys.stderr)
        return 3
    finally:
        end_record = {
            "kind": "capture_end",
            "stop_reason": stop_reason,
            "counts": counts,
            "cleanup_completion_confirmed": cleanup_frida(script, session)
        }
        with args.output.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(end_record, ensure_ascii=False) + "\n")

    print("Summary: {}".format(json.dumps(counts, sort_keys=True)))
    print("Stop reason: {}".format(stop_reason))
    print("Log: {}".format(args.output.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
