#!/usr/bin/env python3
r"""Capture the native PXG decompression call for sprite decoding.

Run while the PXG client is open:
    py pxg_decompress_capture.py --process pxgme.exe

To launch under Frida:
    py pxg_decompress_capture.py --process "C:\PXG\pxgme.exe" --spawn
"""

from __future__ import annotations

import argparse
import json
import os
import time
import traceback
from datetime import datetime

import frida


AGENT = r'''
'use strict';

const MODULE_NAME = 'pxgme.exe';
const PARSER_RVA = 0x29c9f0;
const IV_INIT_RVA = 0x4ba2b0;
const TRANSFORM_RVA = 0x4ba2d0;
const DECOMPRESS_RVA = 0x8093b0;
const MAX_CAPTURE_BYTES = 16 * 1024 * 1024;
const activeIds = new Map();
let parserSequence = 0;
let transformSequence = 0;
let decompressSequence = 0;

function emit(payload, data) {
    payload.ts = new Date().toISOString();
    send(payload, data || null);
}

function readU32Safe(p) {
    try { return p.readU32(); } catch (_) { return null; }
}

function bytesSafe(p, length) {
    try {
        if (p.isNull() || length <= 0 || length > MAX_CAPTURE_BYTES) return null;
        return p.readByteArray(length);
    } catch (_) {
        return null;
    }
}

function readerSnapshot(p) {
    try {
        if (p.isNull()) return { error: 'null reader' };
        return {
            cursor: p.add(0x48).readU32(),
            length: p.add(0x50).readU32(),
            dataPointer: p.add(0x58).readPointer().toString(),
            mode: p.add(0x4d).readU8()
        };
    } catch (e) {
        return { error: String(e) };
    }
}

function hexSafe(p, length) {
    const raw = bytesSafe(p, length);
    if (raw === null) return null;
    return Array.from(new Uint8Array(raw), value => value.toString(16).padStart(2, '0')).join('');
}

function disassemble(address, count) {
    const rows = [];
    let cursor = address;
    for (let i = 0; i < count; i++) {
        try {
            const ins = Instruction.parse(cursor);
            rows.push({
                address: ins.address.toString(),
                size: ins.size,
                mnemonic: ins.mnemonic,
                operands: ins.opStr
            });
            cursor = cursor.add(ins.size);
            if (ins.mnemonic === 'ret' || ins.mnemonic === 'retq') break;
        } catch (e) {
            rows.push({ address: cursor.toString(), error: String(e) });
            break;
        }
    }
    return rows;
}


function captureNativeBacktrace(context) {
    let frames = [];
    let mode = 'accurate';
    try {
        frames = Thread.backtrace(context, Backtracer.ACCURATE);
    } catch (accurateError) {
        mode = 'fuzzy';
        try {
            frames = Thread.backtrace(context, Backtracer.FUZZY);
        } catch (fuzzyError) {
            return {
                mode: mode,
                error: String(accurateError) + ' | ' + String(fuzzyError),
                frames: []
            };
        }
    }

    const rows = [];
    for (const address of frames.slice(0, 16)) {
        const owner = Process.findModuleByAddress(address);
        rows.push({
            address: address.toString(),
            module: owner ? owner.name : '',
            moduleRva: owner ? address.sub(owner.base).toString() : '',
            symbol: DebugSymbol.fromAddress(address).toString()
        });
    }
    return { mode: mode, frames: rows };
}

function install() {
    const mod = Process.getModuleByName(MODULE_NAME);
    const parser = mod.base.add(PARSER_RVA);
    const ivInit = mod.base.add(IV_INIT_RVA);
    const transform = mod.base.add(TRANSFORM_RVA);
    const decompressor = mod.base.add(DECOMPRESS_RVA);

    emit({
        event: 'READY',
        module: MODULE_NAME,
        base: mod.base.toString(),
        parser: parser.toString(),
        parserRva: '0x' + PARSER_RVA.toString(16),
        ivInit: ivInit.toString(),
        ivInitRva: '0x' + IV_INIT_RVA.toString(16),
        transform: transform.toString(),
        transformRva: '0x' + TRANSFORM_RVA.toString(16),
        decompressor: decompressor.toString(),
        decompressorRva: '0x' + DECOMPRESS_RVA.toString(16),
        fridaVersion: Frida.version
    });

    const helperDumps = [
        { name: 'PARSER', address: parser, count: 140 },
        { name: 'SPRITE_IV_INIT_CANDIDATE', address: ivInit, count: 180 },
        { name: 'SPRITE_TRANSFORM_CANDIDATE', address: transform, count: 512 },
        { name: 'READ_U16_CANDIDATE', address: mod.base.add(0x470070), count: 60 },
        { name: 'READ_U32_CANDIDATE', address: mod.base.add(0x470130), count: 60 },
        { name: 'READ_BUFFER_CANDIDATE', address: mod.base.add(0x46fca0), count: 100 },
        { name: 'POST_TRANSFORM_DECOMPRESS_CANDIDATE', address: decompressor, count: 120 }
    ];
    for (const item of helperDumps) {
        emit({
            event: 'FUNCTION_DISASSEMBLY',
            name: item.name,
            address: item.address.toString(),
            instructions: disassemble(item.address, item.count)
        });
    }

    function attachReaderTrace(name, rva) {
        Interceptor.attach(mod.base.add(rva), {
            onEnter(args) {
                const tid = Process.getCurrentThreadId();
                const stack = activeIds.get(tid) || [];
                if (!stack.length) {
                    this.tracked = false;
                    return;
                }
                this.tracked = true;
                this.tid = tid;
                const active = stack[stack.length - 1];
                this.spriteId = active.spriteId;
                this.parserCallId = active.parserCallId;
                this.reader = args[0];
                this.readerBefore = readerSnapshot(this.reader);
                this.returnAddress = this.returnAddress ? this.returnAddress.toString() : null;
                this.arg0 = args[0].toString();
                this.arg1 = args[1].toString();
                this.arg2 = args[2].toString();
                this.arg3 = args[3].toString();
                emit({
                    event: 'READER_HELPER_ENTER',
                    name,
                    tid: this.tid,
                    spriteId: this.spriteId,
                    parserCallId: this.parserCallId,
                    returnAddress: this.returnAddress,
                    readerBefore: this.readerBefore,
                    arg0: this.arg0,
                    arg1: this.arg1,
                    arg2: this.arg2,
                    arg3: this.arg3
                });
            },
            onLeave(retval) {
                if (!this.tracked) return;
                emit({
                    event: 'READER_HELPER_LEAVE',
                    name,
                    tid: this.tid,
                    spriteId: this.spriteId,
                    parserCallId: this.parserCallId,
                    returnAddress: this.returnAddress,
                    readerAfter: readerSnapshot(this.reader),
                    returnValue: retval.toString(),
                    returnValueU32: retval.toUInt32()
                });
            }
        });
    }

    attachReaderTrace('READ_U16_CANDIDATE', 0x470070);
    attachReaderTrace('READ_U32_CANDIDATE', 0x470130);
    attachReaderTrace('READ_BUFFER_CANDIDATE', 0x46fca0);

    Interceptor.attach(ivInit, {
        onEnter(args) {
            const tid = Process.getCurrentThreadId();
            const stack = activeIds.get(tid) || [];
            if (!stack.length) {
                this.tracked = false;
                return;
            }

            const active = stack[stack.length - 1];
            this.tracked = true;
            this.tid = tid;
            this.spriteId = active.spriteId;
            this.parserCallId = active.parserCallId;
            this.state = args[0];
            this.seed = args[1];
            this.stateBeforeHex = hexSafe(this.state, 80);
            this.seedHex = hexSafe(this.seed, 8);
            this.registers = {};
            try {
                this.registers.r8 = this.context.r8.toString();
                this.registers.rsi = this.context.rsi.toString();
                this.registers.r15 = this.context.r15.toString();
                this.registers.r10 = this.context.r10.toString();
            } catch (_) {
                this.registers.contextReadFailed = true;
            }

            emit({
                event: 'SPRITE_IV_INIT_ENTER',
                tid: this.tid,
                spriteId: this.spriteId,
                parserCallId: this.parserCallId,
                state: this.state.toString(),
                seed: this.seed.toString(),
                seedHex: this.seedHex,
                stateBeforeHex: this.stateBeforeHex,
                registers: this.registers,
                arg0: args[0].toString(),
                arg1: args[1].toString(),
                arg2: args[2].toString(),
                arg3: args[3].toString()
            });
        },

        onLeave(retval) {
            if (!this.tracked) return;
            emit({
                event: 'SPRITE_IV_INIT_LEAVE',
                tid: this.tid,
                spriteId: this.spriteId,
                parserCallId: this.parserCallId,
                returnValue: retval.toString(),
                seedHex: this.seedHex,
                stateBeforeHex: this.stateBeforeHex,
                stateAfterHex: hexSafe(this.state, 80)
            });
        }
    });

    Interceptor.attach(transform, {
        onEnter(args) {
            const tid = Process.getCurrentThreadId();
            const stack = activeIds.get(tid) || [];
            if (!stack.length) {
                this.tracked = false;
                return;
            }

            const active = stack[stack.length - 1];
            this.tracked = true;
            this.transformId = ++transformSequence;
            this.tid = tid;
            this.spriteId = active.spriteId;
            this.parserCallId = active.parserCallId;
            this.context = args[0];
            this.stateBeforeHex = hexSafe(this.context, 80);
            this.buffer = args[1];
            this.length = args[2].toUInt32();
            this.returnAddress = this.returnAddress ? this.returnAddress.toString() : null;

            emit({
                event: 'SPRITE_TRANSFORM_ENTER',
                transformId: this.transformId,
                tid: this.tid,
                spriteId: this.spriteId,
                parserCallId: this.parserCallId,
                returnAddress: this.returnAddress,
                context: this.context.toString(),
                stateBeforeHex: this.stateBeforeHex,
                buffer: this.buffer.toString(),
                length: this.length,
                arg0: args[0].toString(),
                arg1: args[1].toString(),
                arg2: args[2].toString(),
                arg3: args[3].toString()
            });

            const beforeBytes = bytesSafe(this.buffer, this.length);
            if (beforeBytes !== null) {
                emit({
                    event: 'SPRITE_TRANSFORM_BEFORE',
                    transformId: this.transformId,
                    spriteId: this.spriteId,
                    parserCallId: this.parserCallId,
                    length: this.length
                }, beforeBytes);
            } else {
                emit({
                    event: 'SPRITE_TRANSFORM_BEFORE_SKIPPED',
                    transformId: this.transformId,
                    spriteId: this.spriteId,
                    parserCallId: this.parserCallId,
                    length: this.length
                });
            }
        },

        onLeave(retval) {
            if (!this.tracked) return;

            emit({
                event: 'SPRITE_TRANSFORM_LEAVE',
                transformId: this.transformId,
                tid: this.tid,
                spriteId: this.spriteId,
                parserCallId: this.parserCallId,
                returnValue: retval.toString(),
                buffer: this.buffer.toString(),
                length: this.length,
                stateAfterHex: hexSafe(this.context, 80)
            });

            const afterBytes = bytesSafe(this.buffer, this.length);
            if (afterBytes !== null) {
                emit({
                    event: 'SPRITE_TRANSFORM_AFTER',
                    transformId: this.transformId,
                    spriteId: this.spriteId,
                    parserCallId: this.parserCallId,
                    length: this.length
                }, afterBytes);
            } else {
                emit({
                    event: 'SPRITE_TRANSFORM_AFTER_SKIPPED',
                    transformId: this.transformId,
                    spriteId: this.spriteId,
                    parserCallId: this.parserCallId,
                    length: this.length
                });
            }
        }
    });

    Interceptor.attach(parser, {
        onEnter(args) {
            this.tid = Process.getCurrentThreadId();
            this.spriteId = args[2].toUInt32();
            this.parserCallId = ++parserSequence;
            let readerObject = ptr(0);
            let readerHolder = args[6];
            try { if (!readerHolder.isNull()) readerObject = readerHolder.readPointer(); } catch (_) {}
            this.returnAddress = this.returnAddress ? this.returnAddress.toString() : null;
            const stack = activeIds.get(this.tid) || [];
            stack.push({ spriteId: this.spriteId, parserCallId: this.parserCallId });
            activeIds.set(this.tid, stack);
            emit({
                event: 'PARSER_ENTER',
                tid: this.tid,
                parserCallId: this.parserCallId,
                spriteId: this.spriteId,
                returnAddress: this.returnAddress,
                readerHolder: readerHolder.toString(),
                readerObject: readerObject.toString(),
                readerState: readerSnapshot(readerObject),
                nativeBacktrace: captureNativeBacktrace(this.context),
                arg0: args[0].toString(),
                arg1: args[1].toString(),
                arg2: args[2].toString(),
                arg3: args[3].toString(),
                arg4: args[4].toString(),
                arg5: args[5].toString(),
                arg6: args[6].toString(),
                arg7: args[7].toString()
            });
        },
        onLeave() {
            emit({ event: 'PARSER_LEAVE', tid: this.tid, parserCallId: this.parserCallId, spriteId: this.spriteId });
            const stack = activeIds.get(this.tid) || [];
            stack.pop();
            if (stack.length) activeIds.set(this.tid, stack);
            else activeIds.delete(this.tid);
        }
    });

    Interceptor.attach(decompressor, {
        onEnter(args) {
            this.tid = Process.getCurrentThreadId();
            const stack = activeIds.get(this.tid) || [];
            if (!stack.length) {
                this.tracked = false;
                return;
            }
            this.tracked = true;
            const active = stack[stack.length - 1];
            this.callId = ++decompressSequence;
            this.spriteId = active.spriteId;
            this.parserCallId = active.parserCallId;
            this.dst = args[0];
            this.dstLenPtr = args[1];
            this.src = args[2];
            this.srcLen = args[3].toUInt32();
            this.dstCapacity = readU32Safe(this.dstLenPtr);
            this.callSite = this.returnAddress ? this.returnAddress.toString() : null;

            emit({
                event: 'DECOMPRESS_ENTER',
                callId: this.callId,
                tid: this.tid,
                spriteId: this.spriteId,
                parserCallId: this.parserCallId,
                returnAddress: this.callSite,
                dst: this.dst.toString(),
                dstLenPtr: this.dstLenPtr.toString(),
                dstCapacity: this.dstCapacity,
                src: this.src.toString(),
                srcLength: this.srcLen,
                arg0: args[0].toString(),
                arg1: args[1].toString(),
                arg2: args[2].toString(),
                arg3: args[3].toString()
            });

            const sourceBytes = bytesSafe(this.src, this.srcLen);
            if (sourceBytes !== null) {
                emit({
                    event: 'DECOMPRESS_INPUT',
                    callId: this.callId,
                    spriteId: this.spriteId,
                    parserCallId: this.parserCallId,
                    length: this.srcLen
                }, sourceBytes);
            } else {
                emit({ event: 'DECOMPRESS_INPUT_SKIPPED', callId: this.callId, spriteId: this.spriteId });
            }
        },

        onLeave(retval) {
            if (!this.tracked) return;
            const actualLength = readU32Safe(this.dstLenPtr);
            const ok = retval.toInt32() === 0;
            emit({
                event: 'DECOMPRESS_LEAVE',
                callId: this.callId,
                tid: this.tid,
                spriteId: this.spriteId,
                parserCallId: this.parserCallId,
                status: retval.toInt32(),
                success: ok,
                outputLength: actualLength
            });

            if (ok && actualLength !== null && actualLength > 0 && actualLength <= MAX_CAPTURE_BYTES) {
                const outputBytes = bytesSafe(this.dst, actualLength);
                if (outputBytes !== null) {
                    emit({
                        event: 'DECOMPRESS_OUTPUT',
                        callId: this.callId,
                        spriteId: this.spriteId,
                        parserCallId: this.parserCallId,
                        length: actualLength
                    }, outputBytes);
                } else {
                    emit({ event: 'DECOMPRESS_OUTPUT_READ_FAILED', callId: this.callId, spriteId: this.spriteId });
                }
            }
        }
    });

    emit({
        event: 'HOOKS_INSTALLED',
        parser: parser.toString(),
        ivInit: ivInit.toString(),
        transform: transform.toString(),
        decompressor: decompressor.toString()
    });
}

try {
    install();
} catch (e) {
    emit({ event: 'FATAL', error: String(e), stack: e.stack ? String(e.stack) : '' });
}
'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--process", default="pxgme.exe", help="Process name or executable path")
    parser.add_argument("--pid", type=int, default=None, help="Attach to an exact process ID")
    parser.add_argument("--list-processes", action="store_true", help="List visible PXG/Poke-related processes and exit")
    parser.add_argument("--spawn", action="store_true", help="Launch the executable under Frida")
    parser.add_argument("--output", default="", help="Output folder (default: timestamped)")
    args = parser.parse_args()

    output_dir = os.path.abspath(
        args.output or ("pxg_decompress_capture_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    )
    os.makedirs(output_dir, exist_ok=True)
    metadata_path = os.path.join(output_dir, "metadata.jsonl")
    metadata = open(metadata_path, "w", encoding="utf-8")
    device = frida.get_local_device()
    session = None

    def on_message(message, data):
        if message.get("type") == "error":
            print("[FRIDA ERROR]", message.get("stack", message))
            return

        item = message.get("payload", {})
        event = item.get("event", "UNKNOWN")
        metadata.write(json.dumps(item, ensure_ascii=True) + "\n")
        metadata.flush()

        if data is not None and event in (
            "SPRITE_TRANSFORM_BEFORE", "SPRITE_TRANSFORM_AFTER",
            "DECOMPRESS_INPUT", "DECOMPRESS_OUTPUT"
        ):
            sprite_id = item.get("spriteId")
            sprite_label = str(sprite_id) if sprite_id is not None else "unknown"
            if event.startswith("SPRITE_TRANSFORM_"):
                sequence_id = int(item.get("transformId", 0))
                suffix = "before" if event == "SPRITE_TRANSFORM_BEFORE" else "after"
                parser_call_id = int(item.get("parserCallId", 0))
                name = f"transform_{sequence_id:06d}_parser_{parser_call_id:06d}_sprite_{sprite_label}_{suffix}.bin"
            else:
                sequence_id = int(item.get("callId", 0))
                suffix = "input" if event == "DECOMPRESS_INPUT" else "output"
                parser_call_id = int(item.get("parserCallId", 0))
                name = f"decompress_{sequence_id:06d}_parser_{parser_call_id:06d}_sprite_{sprite_label}_{suffix}.bin"
            filepath = os.path.join(output_dir, name)
            with open(filepath, "wb") as handle:
                handle.write(data)
            print(f"[{event}] sprite={sprite_label} seq={sequence_id} bytes={len(data)} file={name}")
        elif event in ("READY", "HOOKS_INSTALLED", "FATAL", "FUNCTION_DISASSEMBLY"):
            print("[INFO]", event, json.dumps(item, ensure_ascii=True)[:1600])
        elif event in ("DECOMPRESS_ENTER", "DECOMPRESS_LEAVE", "SPRITE_TRANSFORM_ENTER", "SPRITE_TRANSFORM_LEAVE"):
            if event.startswith("SPRITE_TRANSFORM_") and event == "SPRITE_TRANSFORM_ENTER":
                transform_id = int(item.get("transformId", 0))
                if transform_id <= 10 or transform_id % 100 == 0:
                    print("[INFO]", json.dumps(item, ensure_ascii=True))
            else:
                print("[INFO]", json.dumps(item, ensure_ascii=True))

    try:
        if args.list_processes:
            processes = device.enumerate_processes()
            related = [
                p for p in processes
                if any(token in p.name.lower() for token in ("pxg", "poke", "pokemon"))
            ]
            shown = related if related else processes[:80]
            print("[PROCESS LIST] Frida can currently see these processes:")
            for process in sorted(shown, key=lambda p: (p.name.lower(), p.pid)):
                print(f"  PID={process.pid} NAME={process.name}")
            if not related:
                print("[INFO] No PXG/Poke-named process was visible; showing the first 80 processes instead.")
            return 0

        if args.pid is not None:
            pid = args.pid
            print("[INFO] Attaching explicit PID:", pid)
            session = device.attach(pid)
        elif args.spawn:
            executable = os.path.abspath(args.process)
            if not os.path.isfile(executable):
                raise FileNotFoundError(f"Executable path does not exist: {executable}")
            print("[INFO] Starting:", executable)
            pid = device.spawn([executable])
            session = device.attach(pid)
        else:
            target = args.process.replace("\\\\", "/").replace("\\", "/").rsplit("/", 1)[-1].lower()
            target_stem = os.path.splitext(target)[0]
            processes = device.enumerate_processes()
            exact = [p for p in processes if p.name.lower() == target]
            stem_matches = [
                p for p in processes
                if os.path.splitext(p.name.lower())[0] == target_stem
            ]
            matches = exact or stem_matches

            if len(matches) > 1:
                choices = ", ".join(f"{p.name} (PID {p.pid})" for p in matches)
                raise RuntimeError(
                    f"Multiple processes match {target}: {choices}. "
                    "Use --pid with the desired PID."
                )
            if not matches:
                related = [
                    p for p in processes
                    if any(token in p.name.lower() for token in ("pxg", "poke", "pokemon"))
                ]
                choices = ", ".join(f"{p.name} (PID {p.pid})" for p in related)
                if not choices:
                    choices = "(none)"
                raise RuntimeError(
                    f"Process not found: {target}. Frida enumerated {len(processes)} processes. "
                    f"PXG/Poke-related processes visible: {choices}. "
                    "Run with --list-processes. If the game is elevated, run this PowerShell as Administrator."
                )

            pid = matches[0].pid
            print("[INFO] Matched process:", matches[0].name, "PID:", pid)
            session = device.attach(pid)

        frida_script = session.create_script(AGENT)
        frida_script.on("message", on_message)
        frida_script.load()
        if args.spawn:
            device.resume(pid)

        print("[READY] Capturing parser-origin sprite transform and decompression buffers.")
        print("[OUTPUT]", output_dir)
        print("[INFO] Load sprite/game assets, then press CTRL+C to stop.")
        print("[INFO] Transform files: transform_SEQ_parser_CALL_sprite_ID_before.bin / after.bin")
        print("[INFO] Decompression files: decompress_SEQ_parser_CALL_sprite_ID_input.bin / output.bin")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[STOP] Capture stopped.")
    except Exception:
        print("[PYTHON ERROR]")
        traceback.print_exc()
        return 1
    finally:
        metadata.close()
        if session is not None:
            try:
                session.detach()
            except Exception:
                pass
        print("[OUTPUT]", output_dir)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
