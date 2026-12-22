"""AMS NFC Card Writer: write a link (default https://me.alaahady.com) to NTAG213/215/216 cards
with a USB PC/SC reader such as the ACS ACR122U or ACR1252U.

All card I/O happens on one worker thread; the window only talks to it through two queues.
"""
from __future__ import annotations

import csv
import os
import queue
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

import nfc_core as nc

APP_NAME = "AMS NFC Card Writer"
DEFAULT_URL = "https://me.alaahady.com"
POLL_SECONDS = 0.35
LOG_DIR = Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "AMS NFC Writer"
LOG_FILE = LOG_DIR / "nfc-write-log.csv"

GREEN, RED, AMBER, GREY = "#1f9d55", "#c0392b", "#d68910", "#7f8c8d"


# ---------------------------------------------------------------- card worker

class CardWorker(threading.Thread):
    """Watches the chosen reader, reads cards as they arrive and runs write/lock jobs."""

    def __init__(self, ui_queue: queue.Queue):
        super().__init__(daemon=True)
        self.ui = ui_queue
        self.jobs: queue.Queue = queue.Queue()
        self.reader_name: str | None = None
        self.batch_text: str | None = None      # set while batch mode is on
        self.lock_after_write = False
        self.stop = threading.Event()
        self._conn = None
        self._last_readers: list[str] | None = None

    def post(self, kind, **data):
        self.ui.put((kind, data))

    # -- readers
    def list_readers(self):
        from smartcard.System import readers
        try:
            return readers()
        except Exception as e:   # service stopped / no reader yet
            msg = str(e)
            if "not running" in msg or "8010001D" in msg:
                return None
            return []

    def run(self):
        next_reader_scan = 0.0
        found = []
        while not self.stop.is_set():
            now = time.monotonic()
            if now >= next_reader_scan:
                found = self.list_readers()
                names = None if found is None else [str(r) for r in found]
                if names != self._last_readers:
                    self._last_readers = names
                    self.post("readers", names=names)
                next_reader_scan = now + 1.5

            reader = None
            if found and self.reader_name:
                reader = next((r for r in found if str(r) == self.reader_name), None)
            if reader is None:
                self._drop("no_reader")
                self.stop.wait(POLL_SECONDS)
                continue

            if self._conn is None:
                self._try_connect(reader)
            elif not self._still_there():
                self._drop("waiting")

            self._run_jobs()
            self.stop.wait(POLL_SECONDS)

    def _try_connect(self, reader):
        try:
            conn = reader.createConnection()
            conn.connect()
        except Exception:
            self.post("status", state="waiting")
            return
        self._conn = conn
        self.post("status", state="card")
        self._on_card()

    def _still_there(self) -> bool:
        try:
            nc.get_uid(self._conn)
            return True
        except Exception:
            return False

    def _drop(self, state):
        if self._conn is not None:
            try:
                self._conn.disconnect()
            except Exception:
                pass
            self._conn = None
            self.post("card_gone")
        self.post("status", state=state)

    # -- what happens when a card is tapped
    def _on_card(self):
        try:
            info = nc.read_tag(self._conn)
        except nc.NfcError as e:
            self.post("error", message=str(e))
            return
        except Exception as e:
            self.post("error", message=f"Couldn't read the card: {e}")
            return
        self.post("card", info=info)
        if self.batch_text is not None:
            self._write(self.batch_text, batch=True, info=info)

    def _run_jobs(self):
        while True:
            try:
                job, arg = self.jobs.get_nowait()
            except queue.Empty:
                return
            if self._conn is None:
                self.post("error", message="Tap a card on the reader first.")
                continue
            if job == "read":
                self._on_card_read_only()
            elif job == "write":
                self._write(arg, batch=False)
            elif job == "lock":
                self._lock()

    def _on_card_read_only(self):
        try:
            self.post("card", info=nc.read_tag(self._conn))
        except Exception as e:
            self.post("error", message=str(e))

    def _write(self, text, batch, info=None):
        uid = info.uid if info else ""
        try:
            result = nc.write_text(self._conn, text)
        except nc.NfcError as e:
            self.post("written", ok=False, uid=uid, text=text, message=str(e), batch=batch)
            return
        except Exception as e:
            self.post("written", ok=False, uid=uid, text=text,
                      message=f"Lost the card while writing ({e}). Tap it again.", batch=batch)
            return
        if not result.verified:
            self.post("written", ok=False, uid=result.uid, text=text, batch=batch,
                      message=f"Read-back didn't match: card now holds {result.read_back!r}.")
            return
        locked = False
        if self.lock_after_write:
            try:
                nc.lock_permanently(self._conn)
                locked = True
            except Exception as e:
                self.post("error", message=f"Written and verified, but locking failed: {e}")
        self.post("written", ok=True, uid=result.uid, text=text, batch=batch, locked=locked,
                  message=f"Written and verified on {result.tag_type} "
                          f"({result.bytes_used} of {result.capacity} bytes used)"
                          + (", now locked read-only." if locked else "."))
        self._on_card_read_only()

    def _lock(self):
        try:
            nc.lock_permanently(self._conn)
            self.post("locked")
            self._on_card_read_only()
        except Exception as e:
            self.post("error", message=f"Locking failed: {e}")


# ---------------------------------------------------------------- window

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.minsize(620, 640)
        self.ui_queue: queue.Queue = queue.Queue()
        self.worker = CardWorker(self.ui_queue)
        self.current: nc.TagInfo | None = None
        self.batch_count = 0
        self.batch_seen: set[str] = set()
        self._build()
        self.worker.start()
        self.after(100, self._drain)
        self.protocol("WM_DELETE_WINDOW", self._close)

    # -- layout
    def _build(self):
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Title.TLabel", font=("Segoe UI Semibold", 15))
        style.configure("Hint.TLabel", foreground="#555")
        style.configure("Big.TButton", font=("Segoe UI Semibold", 11), padding=(14, 8))

        pad = {"padx": 14, "pady": 6}
        ttk.Label(self, text=APP_NAME, style="Title.TLabel").pack(anchor="w", padx=14, pady=(12, 0))
        ttk.Label(self, text="Write your card link to NTAG213 / NTAG215 / NTAG216 NFC cards.",
                  style="Hint.TLabel").pack(anchor="w", padx=14)

        # Reader
        rf = ttk.LabelFrame(self, text="Reader")
        rf.pack(fill="x", **pad)
        self.reader_var = tk.StringVar()
        self.reader_box = ttk.Combobox(rf, textvariable=self.reader_var, state="readonly", width=48)
        self.reader_box.grid(row=0, column=0, padx=8, pady=8, sticky="we")
        self.reader_box.bind("<<ComboboxSelected>>", lambda e: self._select_reader())
        self.dot = tk.Canvas(rf, width=16, height=16, highlightthickness=0)
        self.dot.grid(row=0, column=1, padx=(8, 4))
        self.dot_id = self.dot.create_oval(2, 2, 14, 14, fill=GREY, outline="")
        self.status_var = tk.StringVar(value="Looking for readers…")
        ttk.Label(rf, textvariable=self.status_var, width=26).grid(row=0, column=2, sticky="w", padx=(0, 8))
        rf.columnconfigure(0, weight=1)

        # Card
        cf = ttk.LabelFrame(self, text="Card on the reader")
        cf.pack(fill="x", **pad)
        self.info_vars = {k: tk.StringVar(value="—") for k in ("UID", "Type", "Memory", "Locked")}
        for i, (k, v) in enumerate(self.info_vars.items()):
            ttk.Label(cf, text=k + ":").grid(row=i // 2, column=(i % 2) * 2, sticky="w", padx=(8, 4), pady=2)
            ttk.Label(cf, textvariable=v, font=("Consolas", 10)).grid(row=i // 2, column=(i % 2) * 2 + 1,
                                                                    sticky="w", padx=(0, 16))
        ttk.Label(cf, text="Current content:").grid(row=2, column=0, sticky="nw", padx=(8, 4), pady=(6, 8))
        self.content = tk.Text(cf, height=3, width=56, wrap="word", font=("Consolas", 10),
                               relief="flat", background="#f4f6f6")
        self.content.grid(row=2, column=1, columnspan=3, sticky="we", padx=(0, 8), pady=(6, 8))
        self.content.configure(state="disabled")
        cf.columnconfigure(3, weight=1)

        # Write
        wf = ttk.LabelFrame(self, text="Write")
        wf.pack(fill="x", **pad)
        ttk.Label(wf, text="Link or text:").grid(row=0, column=0, sticky="w", padx=8, pady=(8, 2))
        self.text_var = tk.StringVar(value=DEFAULT_URL)
        self.entry = ttk.Entry(wf, textvariable=self.text_var, font=("Segoe UI", 11))
        self.entry.grid(row=1, column=0, columnspan=3, sticky="we", padx=8)
        self.size_var = tk.StringVar()
        ttk.Label(wf, textvariable=self.size_var, style="Hint.TLabel").grid(row=2, column=0, columnspan=3,
                                                                          sticky="w", padx=8, pady=(2, 6))
        self.text_var.trace_add("write", lambda *a: self._update_size())

        bf = ttk.Frame(wf)
        bf.grid(row=3, column=0, columnspan=3, sticky="w", padx=8, pady=(0, 8))
        self.write_btn = ttk.Button(bf, text="Write to card", style="Big.TButton", command=self._write)
        self.write_btn.pack(side="left")
        ttk.Button(bf, text="Read card", command=lambda: self.worker.jobs.put(("read", None))).pack(
            side="left", padx=8)
        ttk.Button(bf, text="Lock card…", command=self._lock_now).pack(side="left")

        self.batch_var = tk.BooleanVar()
        ttk.Checkbutton(wf, text="Batch mode: lock this link and write every card I tap",
                        variable=self.batch_var, command=self._toggle_batch).grid(
            row=4, column=0, columnspan=3, sticky="w", padx=8)
        self.lock_var = tk.BooleanVar()
        ttk.Checkbutton(wf, text="Lock each card permanently after writing (can never be changed again)",
                        variable=self.lock_var, command=self._toggle_lock).grid(
            row=5, column=0, columnspan=3, sticky="w", padx=8, pady=(0, 8))
        wf.columnconfigure(0, weight=1)

        # Result banner
        self.banner = tk.Label(self, text="Tap a card on the reader.", font=("Segoe UI Semibold", 12),
                               bg="#ecf0f1", fg="#2c3e50", anchor="w", padx=12, pady=10, wraplength=580,
                               justify="left")
        self.banner.pack(fill="x", padx=14, pady=(8, 4))

        # Activity + log
        af = ttk.LabelFrame(self, text="Activity")
        af.pack(fill="both", expand=True, **pad)
        self.activity = tk.Listbox(af, height=7, font=("Consolas", 9), activestyle="none")
        self.activity.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        lf = ttk.Frame(af)
        lf.pack(fill="x", padx=8, pady=(0, 8))
        self.batch_info = tk.StringVar(value=f"Log: {LOG_FILE}")
        ttk.Label(lf, textvariable=self.batch_info, style="Hint.TLabel").pack(side="left")
        ttk.Button(lf, text="Open log", command=self._open_log).pack(side="right")

        self._update_size()

    # -- actions
    def _select_reader(self):
        self.worker.reader_name = self.reader_var.get() or None
        self._log(f"Reader: {self.worker.reader_name}")

    def _write(self):
        text = self.text_var.get().strip()
        try:
            nc.encode_message(text)
        except nc.NfcError as e:
            self._banner(str(e), RED)
            return
        self._banner("Writing… keep the card on the reader.", AMBER)
        self.worker.jobs.put(("write", text))

    def _toggle_batch(self):
        if self.batch_var.get():
            text = self.text_var.get().strip()
            try:
                nc.encode_message(text)
            except nc.NfcError as e:
                self.batch_var.set(False)
                self._banner(str(e), RED)
                return
            self.batch_count = 0
            self.batch_seen.clear()
            self.entry.configure(state="disabled")
            self.write_btn.configure(state="disabled")
            self.worker.batch_text = text
            self._banner(f"Batch mode on. Tap cards one after another to write:\n{text}", AMBER)
            self._log(f"Batch started: {text}")
        else:
            self.worker.batch_text = None
            self.entry.configure(state="normal")
            self.write_btn.configure(state="normal")
            self._banner(f"Batch mode off. {self.batch_count} card(s) written.", GREY)
            self._log(f"Batch finished: {self.batch_count} card(s)")

    def _confirm_lock(self) -> bool:
        if not messagebox.askyesno(
                "Lock permanently?",
                "Locking makes a card read-only FOREVER.\n\nThe link can never be changed or erased, "
                "even by this app. If the link is wrong, the card is wasted.\n\nContinue?",
                icon="warning", parent=self):
            return False
        typed = simpledialog.askstring("Confirm lock", "Type LOCK to confirm:", parent=self)
        return (typed or "").strip().upper() == "LOCK"

    def _toggle_lock(self):
        if self.lock_var.get() and not self._confirm_lock():
            self.lock_var.set(False)
        self.worker.lock_after_write = self.lock_var.get()
        if self.lock_var.get():
            self._log("Cards will be locked after each verified write")

    def _lock_now(self):
        if self.current is None:
            self._banner("Tap a card on the reader first.", RED)
            return
        if self._confirm_lock():
            self.worker.jobs.put(("lock", None))

    def _open_log(self):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        if not LOG_FILE.exists():
            self._append_csv(None)
        os.startfile(LOG_FILE)

    # -- helpers
    def _update_size(self):
        text = self.text_var.get().strip()
        if not text:
            self.size_var.set("")
            return
        try:
            used = len(nc.wrap_tlv(nc.encode_message(text)))
        except nc.NfcError as e:
            self.size_var.set(str(e))
            return
        kind = "link" if nc.looks_like_url(text) else "text"
        fits = [name for name, cap, _ in nc.TAG_TYPES.values() if used <= cap]
        cap = self.current.capacity if self.current else None
        where = (f"{used} of {cap} bytes on this card" if cap else f"{used} bytes")
        if cap and used > cap:
            self.size_var.set(f"Too long for this card: {where}. Fits: {', '.join(fits) or 'none'}.")
        else:
            self.size_var.set(f"Writes as a {kind} record, {where}. Fits: {', '.join(fits) or 'none'}.")

    def _banner(self, text, color):
        bg = {GREEN: "#d5f5e3", RED: "#fadbd8", AMBER: "#fdebd0", GREY: "#ecf0f1"}[color]
        self.banner.configure(text=text, bg=bg, fg=color if color != GREY else "#2c3e50")

    def _log(self, line):
        self.activity.insert("end", f"{datetime.now():%H:%M:%S}  {line}")
        self.activity.see("end")

    def _append_csv(self, row):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        new = not LOG_FILE.exists()
        with LOG_FILE.open("a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["timestamp", "uid", "url", "status"])
            if row:
                w.writerow(row)

    def _set_status(self, state):
        text, color = {
            "no_reader": ("No reader selected" if self._readers else "Plug in an NFC reader", GREY),
            "waiting": ("Reader connected · waiting for card", AMBER),
            "card": ("Card detected", GREEN),
        }[state]
        self.status_var.set(text)
        self.dot.itemconfigure(self.dot_id, fill=color)

    _readers: list[str] = []

    # -- messages from the worker
    def _drain(self):
        try:
            while True:
                kind, d = self.ui_queue.get_nowait()
                getattr(self, "_on_" + kind)(**d)
        except queue.Empty:
            pass
        self.after(100, self._drain)

    def _on_readers(self, names):
        if names is None:
            self._readers = []
            self.reader_box.configure(values=[])
            self.reader_var.set("")
            self.worker.reader_name = None
            self.status_var.set("Smart Card service off: plug in the reader")
            self.dot.itemconfigure(self.dot_id, fill=GREY)
            return
        self._readers = names
        self.reader_box.configure(values=names)
        if self.reader_var.get() not in names:
            # Prefer the PICC (contactless) interface on ACR1252U-style dual readers
            pick = next((n for n in names if "PICC" in n.upper()), names[0] if names else "")
            self.reader_var.set(pick)
            self._select_reader()
        if names:
            self._log(f"Found reader(s): {', '.join(names)}")
        else:
            self._set_status("no_reader")

    def _on_status(self, state):
        self._set_status(state)

    def _on_card(self, info: nc.TagInfo):
        self.current = info
        self.info_vars["UID"].set(info.uid)
        self.info_vars["Type"].set(info.tag_type)
        used = len(nc.wrap_tlv(info.ndef_message)) if info.ndef_message else 0
        self.info_vars["Memory"].set(f"{used} / {info.capacity} bytes")
        self.info_vars["Locked"].set("No" if info.writable else "Yes (read-only)")
        self.content.configure(state="normal")
        self.content.delete("1.0", "end")
        self.content.insert("1.0", info.summary)
        self.content.configure(state="disabled")
        self._update_size()
        if self.worker.batch_text is None:
            self._banner("Card ready. Check the link and press Write to card.", GREY)
        self._log(f"Card {info.uid} ({info.tag_type}): {info.summary.splitlines()[0]}")

    def _on_card_gone(self):
        self.current = None
        for v in self.info_vars.values():
            v.set("—")
        self.content.configure(state="normal")
        self.content.delete("1.0", "end")
        self.content.configure(state="disabled")
        self._update_size()

    def _on_written(self, ok, uid, text, message, batch, locked=False):
        status = ("ok-locked" if locked else "ok") if ok else "failed: " + message
        self._append_csv([datetime.now().isoformat(timespec="seconds"), uid, text, status])
        if ok:
            self._banner("✔  " + message, GREEN)
            self.bell()
            if batch:
                if uid not in self.batch_seen:
                    self.batch_count += 1
                    self.batch_seen.add(uid)
                self.batch_info.set(f"Batch: {self.batch_count} card(s) written · log: {LOG_FILE}")
                self._banner(f"✔  Card {self.batch_count} done ({uid}). Remove it and tap the next one.",
                             GREEN)
        else:
            self._banner("✘  " + message, RED)
        self._log(("OK   " if ok else "FAIL ") + f"{uid} {text}" + ("" if ok else f"  ({message})"))

    def _on_locked(self):
        self._banner("✔  Card locked. It is now read-only.", GREEN)
        self._log("Card locked")
        if self.current:
            self._append_csv([datetime.now().isoformat(timespec="seconds"), self.current.uid,
                              self.current.summary, "locked"])

    def _on_error(self, message):
        self._banner("✘  " + message, RED)
        self._log("ERROR " + message)

    def _close(self):
        self.worker.stop.set()
        self.destroy()


def main():
    if sys.platform == "win32":
        try:   # sharp text on high-DPI screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App().mainloop()


if __name__ == "__main__":
    main()
