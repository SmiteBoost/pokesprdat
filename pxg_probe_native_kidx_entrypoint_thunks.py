#!/usr/bin/env python3
"""Read-only probe for PXG native KIDX entrypoints redirected by relative JMPs."""
from __future__ import annotations

import argparse
import json
import queue
import sys
import time

import frida


DEFAULT_PROCESS = "pxgme.exe"

AGENT = r"""
'use strict';

function bytesAt(address, length) {
    try {
        const data = Memory.readByteArray(address, length);
        if (data === null) return null;
        return Array.from(new Uint8Array(data)).map(function (v) {
            return ('0' + v.toString(16)).slice(-2);
        }).join('');
    } catch (e) {
        return null;
    }
}

function rangeAt(address) {
    try {
        const r = Process.findRangeByAddress(address);
        if (r === null) return null;
        return {
            base: r.base.toString(),
            size: r.size,
            protection: r.protection
        };
    } catch (e) {
        return null;
    }
}

function relTarget(address, opcode) {
    try {
        if (address.readU8() !== opcode) return null;
        const displacement = address.add(1).readS32();
        return address.add(5).add(displacement);
    } catch (e) {
        return null;
    }
}

function expectedRelTarget(address, hex, opcode) {
    try {
        const raw = [];
        for (let i = 0; i < hex.length; i += 2)
            raw.push(parseInt(hex.slice(i, i + 2), 16));
        if (raw[0] !== opcode || raw.length < 5) return null;
        let value = raw[1] | (raw[2] << 8) | (raw[3] << 16) | (raw[4] << 24);
        if (value & 0x80000000) value -= 0x100000000;
        return address.add(5).add(value);
    } catch (e) {
        return null;
    }
}

function inspect(module, item) {
    const address = module.base.add(item.rva);
    const actual = bytesAt(address, item.expected.length / 2);
    const result = {
        kind: 'entrypoint_probe',
        name: item.name,
        rva: '0x' + item.rva.toString(16).toUpperCase(),
        address: address.toString(),
        expected: item.expected,
        actual: actual,
        range: rangeAt(address),
        direct_match: actual === item.expected
    };

    const jmpTarget = relTarget(address, 0xE9);
    if (jmpTarget !== null) {
        const targetBytes = bytesAt(jmpTarget, item.expected.length / 2 + 8);
        result.redirect_type = 'rel32_jmp';
        result.redirect_target = jmpTarget.toString();
        result.redirect_target_range = rangeAt(jmpTarget);
        result.redirect_target_bytes = targetBytes;
        if (item.kind === 'callsite') {
            const callTarget = relTarget(jmpTarget, 0xE8);
            const expectedCallTarget = expectedRelTarget(address, item.expected, 0xE8);
            result.trampoline_starts_with_call = callTarget !== null;
            result.expected_call_target = expectedCallTarget === null ? null : expectedCallTarget.toString();
            result.trampoline_call_target = callTarget === null ? null : callTarget.toString();
            result.call_target_preserved = callTarget !== null &&
                expectedCallTarget !== null && callTarget.equals(expectedCallTarget);
        } else {
            result.redirect_target_matches_expected = targetBytes !== null &&
                targetBytes.slice(0, item.expected.length) === item.expected;
        }
    } else if (actual !== null && actual.slice(0, 2) === 'e8') {
        const callTarget = relTarget(address, 0xE8);
        result.redirect_type = 'direct_call';
        result.call_target = callTarget === null ? null : callTarget.toString();
    } else {
        result.redirect_type = 'none';
    }
    send(result);
}

const module = Process.findModuleByName('pxgme.exe');
if (module === null) {
    send({ kind: 'fatal', error: 'Module pxgme.exe not found' });
} else {
    send({
        kind: 'module',
        name: module.name,
        base: module.base.toString(),
        size: module.size
    });
    const items = [
        { name: 'consumer', rva: 0x28DC40, expected: '4157415641554154555756534881ec68020000', kind: 'entry' },
        { name: 'resolver', rva: 0x29D2F0, expected: '4157415641554154555756534881ec78020000', kind: 'entry' },
        { name: 'fallback', rva: 0x29C9F0, expected: '4157415641554154555756534881ec88020000', kind: 'entry' },
        { name: 'fallback_seek', rva: 0x46FEE0, expected: '56534883ec4880794d004889cb74113951507240', kind: 'entry' },
        { name: 'uiitem_renderer', rva: 0x292540, expected: '4157415641554154555756534881ecf8020000', kind: 'entry' },
        { name: 'uiitem_callsite_1', rva: 0x293158, expected: 'e893a10000', kind: 'callsite' },
        { name: 'uiitem_callsite_2', rva: 0x29364C, expected: 'e89f9c0000', kind: 'callsite' }
    ];
    for (const item of items) inspect(module, item);
    send({ kind: 'complete', count: items.length });
}
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect redirected PXG KIDX entrypoints without installing hooks."
    )
    parser.add_argument("--process", default=DEFAULT_PROCESS)
    parser.add_argument("--output", default="-")
    args = parser.parse_args()

    events: queue.Queue[dict] = queue.Queue()

    def on_message(message, _data):
        if message.get("type") == "send":
            payload = message.get("payload")
            if isinstance(payload, dict):
                events.put(payload)
        elif message.get("type") == "error":
            events.put({
                "kind": "agent_error",
                "description": message.get("description"),
                "stack": message.get("stack")
            })

    output = sys.stdout
    close_output = False
    if args.output != "-":
        output = open(args.output, "w", encoding="utf-8")
        close_output = True

    session = None
    script = None
    try:
        session = frida.attach(args.process)
        script = session.create_script(AGENT)
        script.on("message", on_message)
        script.load()

        deadline = time.time() + 5.0
        received = 0
        while time.time() < deadline:
            try:
                event = events.get(timeout=0.25)
            except queue.Empty:
                continue
            output.write(json.dumps(event, ensure_ascii=False) + "\n")
            output.flush()
            received += 1
            if event.get("kind") in ("complete", "fatal"):
                break

        if received == 0:
            print("No probe events received.", file=sys.stderr)
            return 2
        return 0
    except frida.ProcessNotFoundError:
        print("Process not found: " + args.process, file=sys.stderr)
        return 2
    except Exception as exc:
        print("Probe failed: " + str(exc), file=sys.stderr)
        return 1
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
        if close_output:
            output.close()


if __name__ == "__main__":
    raise SystemExit(main())
