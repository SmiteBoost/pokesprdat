#!/usr/bin/env python3
"""Capture the global U16 tree parsed by PXG loadDat/loadDatExtra."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

DEFAULT_PROCESS = "pxgme.exe"
DEFAULT_OUTPUT = Path("Saidas/pxg_global_u16_tree_capture_20261225.jsonl")
TREE_RVA = 0x2851B0
U16_READER_RVA = 0x470070
TREE_SIGNATURE = bytes.fromhex(
    "41 57 41 56 41 55 41 54 55 57 56 53 48 81 ec a8 02 00 00"
)
READER_SIGNATURE = bytes.fromhex(
    "56 53 48 83 ec 58 31 c0 80 79 4d 00 66 89 44 24 2e 48 89 cb"
)
LOAD_DAT_CALLSITE_RVA = 0x28ABA1
LOAD_DAT_CALLSITE = bytes.fromhex("e8 0a a6 ff ff")
LOAD_EXTRA_CALLSITE_RVA = 0x287754
LOAD_EXTRA_CALLSITE = bytes.fromhex("e8 57 da ff ff")


def build_agent(max_captures: int) -> str:
    return r"""
'use strict';
const MAX_CAPTURES = __MAX_CAPTURES__;
const TREE_RVA = 0x2851b0;
const TREE_END_RVA = 0x285680;
const READER_RVA = 0x470070;
const EXPECTED_TREE = '4157415641554154555756534881eca8020000';
const EXPECTED_READER = '56534883ec5831c080794d00668944242e4889cb';
const EXPECTED_LOAD_DAT = 'e80aa6ffff';
const EXPECTED_LOAD_EXTRA = 'e857daffff';
const LOAD_DAT_CALLSITE = 0x28aba1;
const LOAD_EXTRA_CALLSITE = 0x287754;
const active = new Map();
let captureCount = 0;

function bytesAt(address, length) {
  return Array.from(new Uint8Array(address.readByteArray(length)))
    .map(x => x.toString(16).padStart(2, '0')).join('');
}
function safe(fn, fallback) {
  try { return fn(); } catch (_) { return fallback; }
}
function rva(address) {
  return parseInt(address.sub(module.base).toString(), 16);
}
function safeU32(address, offset) {
  return safe(() => address.add(offset).readU32(), null);
}
function safePtr(address, offset) {
  return safe(() => address.add(offset).readPointer(), ptr(0));
}
function sendFatal(reason) {
  send({kind: 'fatal', reason: reason});
}

const module = Process.findModuleByName('pxgme.exe');
if (module === null) {
  sendFatal('pxgme.exe module not found');
} else {
  const checks = [
    ['tree', module.base.add(TREE_RVA), EXPECTED_TREE],
    ['reader', module.base.add(READER_RVA), EXPECTED_READER],
    ['loadDat_callsite', module.base.add(LOAD_DAT_CALLSITE), EXPECTED_LOAD_DAT],
    ['loadDatExtra_callsite', module.base.add(LOAD_EXTRA_CALLSITE), EXPECTED_LOAD_EXTRA]
  ];
  let mismatch = null;
  for (const item of checks) {
    const actual = safe(() => bytesAt(item[1], item[2].length / 2), '');
    if (actual !== item[2]) {
      mismatch = {name: item[0], expected: item[2], actual: actual};
      break;
    }
  }
  if (mismatch !== null) {
    sendFatal('PXG build signature mismatch: ' + JSON.stringify(mismatch));
  } else {
    const treeAddress = module.base.add(TREE_RVA);
    const readerAddress = module.base.add(READER_RVA);

    Interceptor.attach(treeAddress, {
      onEnter(args) {
        if (captureCount >= MAX_CAPTURES) {
          this.skipCapture = true;
          return;
        }
        const tid = Process.getCurrentThreadId();
        const stack = active.get(tid) || [];
        const callsite = rva(this.returnAddress);
        const frame = {
          id: captureCount + 1,
          thread_id: tid,
          loader_callsite_rva: '0x' + callsite.toString(16).toUpperCase(),
          loader: callsite === LOAD_DAT_CALLSITE + 5 ? 'loadDat' :
                  callsite === LOAD_EXTRA_CALLSITE + 5 ? 'loadDatExtra' : 'unknown',
          manager: args[0].toString(),
          reader_context: args[1].toString(),
          reader_object: safe(() => args[1].readPointer().toString(), null),
          reads: [],
          read_errors: 0
        };
        stack.push(frame);
        active.set(tid, stack);
        this.tid = tid;
        this.frame = frame;
        captureCount++;
      },
      onLeave(retval) {
        if (this.skipCapture) return;
        const stack = active.get(this.tid) || [];
        const frame = this.frame;
        if (stack.length && stack[stack.length - 1] === frame) stack.pop();
        else {
          const index = stack.lastIndexOf(frame);
          if (index >= 0) stack.splice(index, 1);
        }
        if (stack.length) active.set(this.tid, stack);
        else active.delete(this.tid);

        const count = frame.reads.length ? frame.reads[0].value : null;
        const expectedReads = count === null ? null : 1 + (count * 2);
        const pairs = [];
        for (let i = 1; i + 1 < frame.reads.length; i += 2) {
          pairs.push({
            sequence: pairs.length,
            key_u16: frame.reads[i].value,
            value_u16: frame.reads[i + 1].value,
            key_offset_before: frame.reads[i].offset_before,
            value_offset_before: frame.reads[i + 1].offset_before
          });
        }
        const manager = ptr(frame.manager);
        const treeCount = safe(() => manager.add(0x228).readU64().toString(), null);
        const root = safe(() => manager.add(0x210).readPointer().toString(), null);
        send({
          kind: 'global_u16_tree_capture',
          capture_id: frame.id,
          thread_id: frame.thread_id,
          loader: frame.loader,
          loader_callsite_rva: frame.loader_callsite_rva,
          manager: frame.manager,
          reader_context: frame.reader_context,
          reader_object: frame.reader_object,
          reader_values: frame.reads,
          declared_entry_count: count,
          observed_reader_calls: frame.reads.length,
          expected_reader_calls: expectedReads,
          parsed_pairs: pairs,
          pair_count: pairs.length,
          read_errors: frame.read_errors,
          read_sequence_complete: expectedReads !== null &&
            frame.reads.length === expectedReads && frame.read_errors === 0,
          manager_tree_count_after: treeCount,
          manager_tree_root_after: root,
          function_return: retval.toString()
        });
      }
    });

    Interceptor.attach(readerAddress, {
      onEnter(args) {
        this.frame = null;
        const tid = Process.getCurrentThreadId();
        const stack = active.get(tid);
        if (!stack || !stack.length) return;
        const returnRva = rva(this.returnAddress);
        if (returnRva < TREE_RVA || returnRva >= TREE_END_RVA) return;
        this.frame = stack[stack.length - 1];
        this.reader = args[0];
        this.return_rva = '0x' + returnRva.toString(16).toUpperCase();
        this.offset_before = safeU32(this.reader, 0x48);
        this.buffer_length = safeU32(this.reader, 0x50);
        this.buffer = safePtr(this.reader, 0x58);
        this.raw_u16 = null;
        if (this.offset_before !== null && this.buffer_length !== null &&
            this.offset_before + 2 <= this.buffer_length &&
            !this.buffer.isNull()) {
          this.raw_u16 = safe(() => this.buffer.add(this.offset_before).readU16(), null);
        }
      },
      onLeave(retval) {
        if (this.frame === null) return;
        const value = retval.toUInt32() & 0xffff;
        const offsetAfter = safeU32(this.reader, 0x48);
        if (this.raw_u16 !== null && this.raw_u16 !== value) {
          this.frame.read_errors++;
        }
        this.frame.reads.push({
          index: this.frame.reads.length,
          callsite_rva: this.return_rva,
          reader: this.reader.toString(),
          offset_before: this.offset_before,
          offset_after: offsetAfter,
          buffer_length: this.buffer_length,
          raw_buffer_u16: this.raw_u16,
          value: value
        });
      }
    });

    send({
      kind: 'ready',
      module: module.name,
      module_base: module.base.toString(),
      tree_rva: '0x2851B0',
      u16_reader_rva: '0x470070',
      max_captures: MAX_CAPTURES
    });
  }
}
""".replace("__MAX_CAPTURES__", str(max_captures))


def self_test() -> None:
    agent = build_agent(7)
    required = [
        "0x2851b0", "0x470070", "loadDat", "loadDatExtra",
        "declared_entry_count", "parsed_pairs", "read_sequence_complete",
        "manager.add(0x228)", "reader_values"
    ]
    if any(token not in agent for token in required):
        raise SystemExit("capture agent self-test failed")
    if "__MAX_CAPTURES__" in agent:
        raise SystemExit("capture agent placeholder replacement failed")
    if len(TREE_SIGNATURE) != 19 or len(READER_SIGNATURE) != 20:
        raise SystemExit("signature length self-test failed")
    if len(LOAD_DAT_CALLSITE) != 5 or len(LOAD_EXTRA_CALLSITE) != 5:
        raise SystemExit("loader callsite signature self-test failed")
    print(json.dumps({
        "status": "PASS",
        "tree_rva": hex(TREE_RVA),
        "reader_rva": hex(U16_READER_RVA),
        "loadDat_callsite": hex(LOAD_DAT_CALLSITE_RVA),
        "loadDatExtra_callsite": hex(LOAD_EXTRA_CALLSITE_RVA),
        "agent_template": "PASS"
    }, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--process", default=DEFAULT_PROCESS)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--spawn-path", type=Path, help="Start pxgme.exe suspended, install hooks, then resume it.")
    parser.add_argument("--duration", type=int, default=120)
    parser.add_argument("--max-captures", type=int, default=100)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    if args.duration < 1 or args.max_captures < 1:
        parser.error("--duration and --max-captures must be positive")
    if args.output.exists():
        print("Output already exists; choose a new filename: {}".format(args.output), file=sys.stderr)
        return 2
    try:
        import frida
    except ImportError:
        print("Frida Python module not found. Install with: py -m pip install frida==17.5.1", file=sys.stderr)
        return 2

    device = frida.get_local_device()
    spawned = False
    if args.spawn_path is not None:
        executable = args.spawn_path.resolve()
        if not executable.is_file():
            print("Executable not found: {}".format(executable), file=sys.stderr)
            return 2
        if args.pid is not None:
            parser.error("--pid and --spawn-path cannot be used together")
        pid = device.spawn(str(executable), argv=[str(executable)], cwd=str(executable.parent))
        spawned = True
    elif args.pid is not None:
        pid = args.pid
    else:
        matches = [p for p in device.enumerate_processes() if p.name.casefold() == args.process.casefold()]
        if not matches:
            print("Process {} not found. Open PXG and retry.".format(args.process), file=sys.stderr)
            return 2
        if len(matches) != 1:
            print("Multiple matching processes; use --pid:")
            for p in matches:
                print("  PID {}  {}".format(p.pid, p.name))
            return 2
        pid = matches[0].pid

    args.output.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    fatal = False
    session: Any = None
    script: Any = None
    with args.output.open("w", encoding="utf-8") as output:
        def on_message(message: dict[str, Any], data: Any) -> None:
            nonlocal fatal
            if message.get("type") == "send":
                payload = message.get("payload", {})
                kind = payload.get("kind", "event")
                counts[kind] = counts.get(kind, 0) + 1
                output.write(json.dumps(payload, ensure_ascii=False) + "\n")
                output.flush()
                if kind in ("ready", "fatal"):
                    print(json.dumps(payload, ensure_ascii=False))
                elif kind == "global_u16_tree_capture":
                    print("Captured {}: entries={} pairs={} complete={}".format(
                        payload.get("loader"), payload.get("declared_entry_count"),
                        payload.get("pair_count"), payload.get("read_sequence_complete")))
                if kind == "fatal":
                    fatal = True
            elif message.get("type") == "error":
                output.write(json.dumps({"kind": "agent_error", "stack": message.get("stack", str(message))}) + "\n")
                output.flush()
                print(message.get("stack", message), file=sys.stderr)

        try:
            session = device.attach(pid)
            script = session.create_script(build_agent(args.max_captures))
            script.on("message", on_message)
            script.load()
            if spawned:
                device.resume(pid)
                print("Spawned and resumed {} (PID {}).".format(args.spawn_path, pid))
            else:
                print("Attached to PID {} ({}).".format(pid, args.process))
            print("Leave PXG running while it loads/reloads its DAT resources.")
            print("Capture window: {} seconds.".format(args.duration))
            print("Output: {}".format(args.output.resolve()))
            deadline = time.monotonic() + args.duration
            while time.monotonic() < deadline and not fatal:
                if counts.get("global_u16_tree_capture", 0) >= args.max_captures:
                    break
                time.sleep(0.25)
        except KeyboardInterrupt:
            print("Capture stopped by user.")
        except frida.ProcessNotFoundError:
            print("PXG process exited before capture completed.", file=sys.stderr)
            return 3
        except frida.PermissionDeniedError:
            print("Access denied. Retry with PowerShell opened as Administrator.", file=sys.stderr)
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
    if fatal:
        return 5
    if counts.get("global_u16_tree_capture", 0) == 0:
        print("No loadDat/loadDatExtra tree rebuild was observed in this window.")
        return 6
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
