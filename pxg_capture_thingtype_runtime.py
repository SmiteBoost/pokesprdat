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
import time
from pathlib import Path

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


def build_agent(max_events: int, dump_bytes: int) -> str:
    return r"""
'use strict';

const MAX_EVENTS = __MAX_EVENTS__;
const DUMP_BYTES = __DUMP_BYTES__;
const HOOK_RVA = ptr('0x28ecd0');
let eventCount = 0;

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

            send({
                kind: 'thingtype_parser_enter',
                sequence: eventCount,
                thread_id: Process.getCurrentThreadId(),
                pc: ptrText(c.rip),
                return_address: ptrText(this.returnAddress),
                rsp: ptrText(rsp),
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
        }
    });
}
""".replace("__MAX_EVENTS__", str(max_events)).replace(
        "__DUMP_BYTES__", str(dump_bytes)
    )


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
    parser.add_argument("--output", type=Path,
                        default=Path("Saidas/pxg_thingtype_runtime_capture.jsonl"))
    args = parser.parse_args()

    if args.duration < 1 or args.max_events < 1:
        parser.error("--duration and --max-events must be positive")
    if args.dump_bytes < 0x20 or args.dump_bytes > 0x400:
        parser.error("--dump-bytes must be between 0x20 and 0x400")

    device = frida.get_local_device()
    spawned_pid = None

    if args.spawn:
        exe = args.exe.expanduser().resolve()
        if not exe.is_file():
            print("Executable not found: {}".format(exe), file=sys.stderr)
            return 2
        spawned_pid = device.spawn([str(exe)])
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
    counts = {"thingtype_parser_enter": 0, "fatal": 0, "ready": 0}

    def on_message(message, data):
        if message.get("type") == "send":
            payload = message.get("payload", {})
            kind = payload.get("kind", "event")
            counts[kind] = counts.get(kind, 0) + 1
            with args.output.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
            if kind in ("ready", "fatal"):
                print(json.dumps(payload, ensure_ascii=False))
            elif kind == "thingtype_parser_enter":
                seq = payload.get("sequence", 0)
                if seq <= 5 or seq % 25 == 0:
                    print("Captured parser call #{}".format(seq))
        elif message.get("type") == "error":
            counts["agent_error"] = counts.get("agent_error", 0) + 1
            print(message.get("stack", message), file=sys.stderr)

    try:
        session = device.attach(pid)
        script = session.create_script(build_agent(args.max_events, args.dump_bytes))
        script.on("message", on_message)
        script.load()
        if spawned_pid is not None:
            device.resume(spawned_pid)
            print("Process resumed; capturing startup parser calls.")
        else:
            print("Attached to PID {}; capture active.".format(pid))
        print("Output: {}".format(args.output.resolve()))
        print("Capture window: {} seconds.".format(args.duration))
        deadline = time.monotonic() + args.duration
        while time.monotonic() < deadline:
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("Capture stopped by user.")
    except frida.ProcessNotFoundError:
        print("Process exited before capture could attach.", file=sys.stderr)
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

    print("Summary: {}".format(json.dumps(counts, sort_keys=True)))
    print("Log: {}".format(args.output.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
