
# -*- coding: utf-8 -*-

import argparse
import json
import os
import time
import traceback
from datetime import datetime

import frida


AGENT = r"""
'use strict';

function report(data, bytes) {
    send(data, bytes);
}

function getExport(moduleName, functionName) {
    const mod = Process.getModuleByName(moduleName);

    if (typeof mod.getExportByName === 'function') {
        return mod.getExportByName(functionName);
    }

    if (typeof mod.findExportByName === 'function') {
        const address = mod.findExportByName(functionName);

        if (address !== null) {
            return address;
        }
    }

    throw new Error('Export not found: ' + functionName);
}

function installHook(moduleName, functionName, callbacks) {
    try {
        report({
            event: 'HOOK_START',
            name: functionName,
            module: moduleName
        });

        const address = getExport(moduleName, functionName);

        Interceptor.attach(address, callbacks);

        report({
            event: 'HOOK_OK',
            name: functionName,
            address: address.toString()
        });

    } catch (e) {
        report({
            event: 'HOOK_ERROR',
            name: functionName,
            error: String(e),
            stack: e.stack ? String(e.stack) : ''
        });
    }
}

const trackedFiles = {};

function handleKey(handle) {
    return handle.toString();
}

function isTarget(path) {
    const p = path.toLowerCase().replace(/\//g, '\\');

    return p.endsWith('\\things.kdat') ||
           p.endsWith('\\things.kidx');
}

function captureRead(handle, buffer, length, offset, source) {
    const file = trackedFiles[handleKey(handle)];

    if (!file || buffer.isNull()) {
        return;
    }

    if (length <= 0 || length > 67108864) {
        return;
    }

    try {
        const bytes = buffer.readByteArray(length);

        report({
            event: 'FILE_READ',
            name: file.name,
            path: file.path,
            handle: handleKey(handle),
            offset: offset,
            length: length,
            source: source
        }, bytes);

        if (offset === null) {
            file.offset += length;
        }

    } catch (e) {
        report({
            event: 'READ_ERROR',
            name: file.name,
            error: String(e),
            stack: e.stack ? String(e.stack) : ''
        });
    }
}

// --------------------------------------------------
// CreateFileW
// --------------------------------------------------

installHook('KernelBase.dll', 'CreateFileW', {
    onEnter(args) {
        this.path = '';
        this.target = false;

        try {
            if (!args[0].isNull()) {
                this.path = args[0].readUtf16String();
            }

            this.target = this.path.length > 0 && isTarget(this.path);

        } catch (e) {
            report({
                event: 'CREATEFILE_ERROR',
                error: String(e)
            });
        }
    },

    onLeave(retval) {
        if (!this.target) {
            return;
        }

        if (retval.isNull() ||
            retval.equals(ptr('0xffffffffffffffff'))) {
            report({
                event: 'FILE_OPEN_FAILED',
                path: this.path
            });
            return;
        }

        const lower = this.path.toLowerCase();

        const name = lower.endsWith('things.kdat')
            ? 'things.kdat'
            : 'things.kidx';

        trackedFiles[handleKey(retval)] = {
            name: name,
            path: this.path,
            offset: 0
        };

        report({
            event: 'FILE_OPEN',
            name: name,
            path: this.path,
            handle: handleKey(retval)
        });
    }
});

// --------------------------------------------------
// ReadFile
// --------------------------------------------------

installHook('KernelBase.dll', 'ReadFile', {
    onEnter(args) {
        this.handle = args[0];
        this.buffer = args[1];
        this.bytesRead = args[3];
        this.overlapped = args[4];

        this.file = trackedFiles[handleKey(this.handle)];
        this.offset = null;

        if (!this.file) {
            return;
        }

        if (!this.overlapped.isNull()) {
            try {
                const low = this.overlapped.add(16).readU32();
                const high = this.overlapped.add(20).readU32();

                this.offset = high * 4294967296 + low;
            } catch (e) {
                this.offset = null;
            }
        }
    },

    onLeave(retval) {
        if (!this.file) {
            return;
        }

        if (retval.toInt32() === 0) {
            return;
        }

        let length = 0;

        try {
            if (!this.bytesRead.isNull()) {
                length = this.bytesRead.readU32();

            } else if (!this.overlapped.isNull()) {
                length = this.overlapped.add(8).readU32();
            }

        } catch (e) {
            report({
                event: 'READ_LENGTH_ERROR',
                name: this.file.name,
                error: String(e)
            });
        }

        captureRead(
            this.handle,
            this.buffer,
            length,
            this.offset,
            'ReadFile'
        );
    }
});

// --------------------------------------------------
// Diagnostics
// --------------------------------------------------

try {
    report({
        event: 'READY',
        fridaVersion: Frida.version,
        kernelBase: Process.getModuleByName('KernelBase.dll').name,
        getExportByName: typeof Process.getModuleByName(
            'KernelBase.dll'
        ).getExportByName,
        findExportByName: typeof Process.getModuleByName(
            'KernelBase.dll'
        ).findExportByName
    });

} catch (e) {
    report({
        event: 'INITIALIZATION_ERROR',
        error: String(e),
        stack: e.stack ? String(e.stack) : ''
    });
}
"""


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--process", required=True)
    parser.add_argument("--spawn", action="store_true")

    args = parser.parse_args()

    output_dir = os.path.abspath(
        "pxg_file_reads_" +
        datetime.now().strftime("%Y%m%d_%H%M%S")
    )

    os.makedirs(output_dir, exist_ok=True)

    metadata_path = os.path.join(
        output_dir,
        "metadata.jsonl"
    )

    metadata = open(
        metadata_path,
        "w",
        encoding="utf-8"
    )

    device = frida.get_local_device()
    session = None

    def on_message(message, data):
        if message["type"] == "error":
            print("\n[FRIDA JAVASCRIPT ERROR]")
            print(message.get("stack", message))
            return

        item = message.get("payload", {})
        event = item.get("event", "UNKNOWN")

        metadata.write(
            json.dumps(item, ensure_ascii=False) + "\n"
        )
        metadata.flush()

        if event == "FILE_READ" and data is not None:
            filename = "{}_{:012d}_{}.bin".format(
                item["name"],
                item["offset"] if item["offset"] is not None else 0,
                item["length"]
            )

            filepath = os.path.join(output_dir, filename)

            with open(filepath, "wb") as f:
                f.write(data)

            print(
                "[READ]",
                item["name"],
                "offset:",
                item["offset"],
                "size:",
                item["length"]
            )

        elif event == "FILE_OPEN":
            print("[OPEN]", item["path"])

        elif event in (
            "HOOK_ERROR",
            "INITIALIZATION_ERROR",
            "CREATEFILE_ERROR",
            "READ_ERROR",
            "READ_LENGTH_ERROR",
            "FILE_OPEN_FAILED"
        ):
            print("[ERROR]", json.dumps(item, ensure_ascii=False))

            if item.get("stack"):
                print(item["stack"])

        else:
            print("[INFO]", json.dumps(item, ensure_ascii=False))

    try:
        if args.spawn:
            executable = os.path.abspath(args.process)

            print("[INFO] Starting:", executable)

            pid = device.spawn([executable])
            session = device.attach(pid)

        else:
            target = os.path.basename(args.process).lower()

            matches = [
                process
                for process in device.enumerate_processes()
                if process.name.lower() == target
            ]

            if not matches:
                print("[ERROR] Process not found:", target)
                return

            pid = matches[0].pid

            print("[INFO] Attaching PID:", pid)

            session = device.attach(pid)

        script = session.create_script(AGENT)
        script.on("message", on_message)
        script.load()

        if args.spawn:
            device.resume(pid)

        print()
        print("[READY] Capture initialized.")
        print("[OUTPUT]", output_dir)
        print("Load the PXG client and wait for file reads.")
        print("Press CTRL+C to stop.")
        print()

        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        print("\n[STOP] Capture stopped.")

    except Exception:
        print("[PYTHON ERROR]")
        traceback.print_exc()

    finally:
        metadata.close()

        if session:
            try:
                session.detach()
            except Exception:
                pass

        print("[OUTPUT]", output_dir)


if __name__ == "__main__":
    main()
