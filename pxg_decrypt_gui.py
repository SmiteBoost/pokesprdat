#!/usr/bin/env python3
"""Tkinter UI for the PXG folder decryptor."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from pxg_decrypt_client_folder import default_output_directory

ROOT = Path(__file__).resolve().parent
WORKER = ROOT / "pxg_decrypt_client_folder.py"


class PXGDecryptApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("PXG Resource Decryptor | pokesprdat")
        self.geometry("900x640")
        self.minsize(760, 540)
        self.configure(bg="#0b1018")
        self.events: queue.Queue[tuple[str, str]] = queue.Queue()
        self.worker: threading.Thread | None = None
        self.output_path: Path | None = None
        self._build()
        self.after(120, self._drain_events)

    def _build(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#0b1018")
        style.configure("TLabel", background="#0b1018", foreground="#e7eef7", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI Semibold", 22), foreground="#eaf3ff")
        style.configure("Muted.TLabel", foreground="#9db0c6")
        style.configure("TButton", font=("Segoe UI Semibold", 10), padding=(12, 8))
        style.configure("Accent.TButton", background="#2d75ba", foreground="#ffffff")
        style.map("Accent.TButton", background=[("active", "#3e8bd4"), ("disabled", "#344355")])
        style.configure("TEntry", fieldbackground="#152235", foreground="#e7eef7", insertcolor="#ffffff")

        outer = ttk.Frame(self, padding=24)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="PXG RESOURCE DECRYPTOR", style="Muted.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Descriptografar recursos do cliente", style="Title.TLabel").pack(anchor="w", pady=(4, 2))
        ttk.Label(
            outer,
            text="Selecione a pasta do cliente PXG. A ferramenta descriptografa KDAT/KIDX e os registros de cada shard SPR.",
            style="Muted.TLabel", wraplength=820,
        ).pack(anchor="w", pady=(0, 20))

        card = tk.Frame(outer, bg="#111d2c", highlightbackground="#2a3b51", highlightthickness=1)
        card.pack(fill="x", pady=(0, 14))
        card_inner = tk.Frame(card, bg="#111d2c")
        card_inner.pack(fill="x", padx=18, pady=16)
        tk.Label(card_inner, text="PASTA DO CLIENTE", bg="#111d2c", fg="#9db0c6", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        row = tk.Frame(card_inner, bg="#111d2c")
        row.pack(fill="x", pady=(8, 14))
        self.source_var = tk.StringVar()
        self.source_entry = ttk.Entry(row, textvariable=self.source_var)
        self.source_entry.pack(side="left", fill="x", expand=True, ipady=5)
        ttk.Button(row, text="Selecionar pasta...", command=self._choose_source).pack(side="left", padx=(10, 0))

        tk.Label(card_inner, text="PASTA DE SAIDA (opcional)", bg="#111d2c", fg="#9db0c6", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        row2 = tk.Frame(card_inner, bg="#111d2c")
        row2.pack(fill="x", pady=(8, 0))
        self.output_var = tk.StringVar()
        ttk.Entry(row2, textvariable=self.output_var).pack(side="left", fill="x", expand=True, ipady=5)
        ttk.Button(row2, text="Escolher...", command=self._choose_output).pack(side="left", padx=(10, 0))

        action_row = ttk.Frame(outer)
        action_row.pack(fill="x", pady=(4, 12))
        self.run_button = ttk.Button(action_row, text="DESCRIPTOGRAFAR KDAT / KIDX / SPR", style="Accent.TButton", command=self._run)
        self.run_button.pack(side="left")
        self.open_button = ttk.Button(action_row, text="Abrir resultados", command=self._open_output, state="disabled")
        self.open_button.pack(side="left", padx=(10, 0))
        self.status_var = tk.StringVar(value="Aguardando selecao da pasta do cliente.")
        ttk.Label(action_row, textvariable=self.status_var, style="Muted.TLabel").pack(side="right")

        log_header = tk.Frame(outer, bg="#0b1018")
        log_header.pack(fill="x", pady=(10, 6))
        tk.Label(log_header, text="LOG DO PROCESSAMENTO", bg="#0b1018", fg="#9db0c6", font=("Segoe UI", 9, "bold")).pack(side="left")
        self.progress = ttk.Progressbar(log_header, mode="indeterminate", length=150)
        self.progress.pack(side="right")
        log_frame = tk.Frame(outer, bg="#08111c", highlightbackground="#26384d", highlightthickness=1)
        log_frame.pack(fill="both", expand=True)
        self.log_box = tk.Text(log_frame, bg="#08111c", fg="#d7e2ef", insertbackground="#ffffff", relief="flat", wrap="word", font=("Consolas", 9), padx=12, pady=10)
        scroll = ttk.Scrollbar(log_frame, command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=scroll.set)
        self.log_box.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self._log("Pronto. O resultado padrao sera criado ao lado da pasta selecionada.")

    def _choose_source(self) -> None:
        chosen = filedialog.askdirectory(title="Selecione a pasta do cliente PXG")
        if chosen:
            self.source_var.set(chosen)
            self.status_var.set("Pasta selecionada.")
            if not self.output_var.get().strip():
                root = Path(chosen).resolve()
                self.output_var.set(str(default_output_directory(root)))

    def _choose_output(self) -> None:
        chosen = filedialog.askdirectory(title="Selecione a pasta de saida")
        if chosen:
            self.output_var.set(chosen)

    def _log(self, text: str) -> None:
        self.log_box.insert("end", text.rstrip() + "\n")
        self.log_box.see("end")

    def _run(self) -> None:
        source_text = self.source_var.get().strip()
        if not source_text or not Path(source_text).is_dir():
            messagebox.showwarning("Pasta necessaria", "Selecione uma pasta valida do cliente PXG.")
            return
        output_text = self.output_var.get().strip()
        args = [sys.executable, str(WORKER), source_text]
        if output_text:
            args.extend(["--output", output_text])
        self.run_button.configure(state="disabled")
        self.open_button.configure(state="disabled")
        self.progress.start(10)
        self.status_var.set("Processando recursos...")
        self._log("\nIniciando processamento...")
        self.worker = threading.Thread(target=self._run_process, args=(args,), daemon=True)
        self.worker.start()

    def _run_process(self, args: list[str]) -> None:
        try:
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            process = subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, encoding="utf-8", errors="replace", creationflags=flags)
            assert process.stdout is not None
            for line in process.stdout:
                self.events.put(("log", line.rstrip()))
            code = process.wait()
            if code == 0:
                output_text = self.output_var.get().strip()
                if not output_text:
                    source = Path(self.source_var.get()).resolve()
                    output_text = str(default_output_directory(source))
                self.events.put(("done", output_text))
            else:
                self.events.put(("error", f"O processador terminou com codigo {code}. Consulte o log acima."))
        except Exception as exc:
            self.events.put(("error", str(exc)))

    def _drain_events(self) -> None:
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "log":
                    self._log(value)
                elif kind == "done":
                    self.progress.stop()
                    self.run_button.configure(state="normal")
                    self.status_var.set("Concluido e validado.")
                    self.output_path = Path(value)
                    self.open_button.configure(state="normal")
                    self._log(f"\nPROCESSAMENTO CONCLUIDO\nResultados: {value}\nManifesto: {Path(value) / 'pxg_decryption_manifest.json'}")
                    messagebox.showinfo("Concluido", "Os recursos PXG foram descriptografados e validados.")
                elif kind == "error":
                    self.progress.stop()
                    self.run_button.configure(state="normal")
                    self.status_var.set("Falha no processamento.")
                    self._log("\nERRO: " + value)
                    messagebox.showerror("Falha", value)
        except queue.Empty:
            pass
        self.after(120, self._drain_events)

    def _open_output(self) -> None:
        if self.output_path and self.output_path.is_dir():
            os.startfile(self.output_path) if os.name == "nt" else subprocess.Popen(["xdg-open", str(self.output_path)])


def main() -> None:
    if not WORKER.is_file():
        messagebox.showerror("Instalacao incompleta", f"Arquivo nao encontrado: {WORKER}")
        return
    PXGDecryptApp().mainloop()


if __name__ == "__main__":
    main()