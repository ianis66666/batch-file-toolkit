"""Tkinter desktop GUI for Batch File Toolkit.

A clean, 100% offline Windows-ready desktop application with one tab per feature:
  1. Batch Rename (prefix, suffix, find/replace, sequential numbering + live preview)
  2. Image Convert / Resize (JPG, PNG, WebP, max width, quality)
  3. Duplicate Finder (SHA-256 hash grouping + move duplicates while keeping first)
  4. Auto-Classify (sort files into extension folders with editable JSON mapping)
"""

from __future__ import annotations

import json
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Callable

import core


def _format_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{num_bytes} B"


class BatchFileToolkitApp:
    """Main single-window tabbed tkinter application."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Batch File Toolkit")
        self.root.geometry("940x650")
        self.root.minsize(780, 540)

        self._configure_style()

        # State retained between preview and apply actions.
        self._rename_items: list[core.RenameItem] = []
        self._duplicate_groups: list[core.DuplicateGroup] = []
        self._busy = False

        self._build_layout()

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        available = style.theme_names()
        for preferred in ("vista", "xpnative", "clam", "default"):
            if preferred in available:
                style.theme_use(preferred)
                break
        style.configure("Header.TLabel", font=("Segoe UI", 14, "bold"))
        style.configure("Subheader.TLabel", font=("Segoe UI", 9))
        style.configure("Status.TLabel", font=("Segoe UI", 9))
        style.configure("Accent.TButton", padding=(10, 4))

    def _build_layout(self) -> None:
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill=tk.BOTH, expand=True)

        # Header
        header_frame = ttk.Frame(outer)
        header_frame.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(header_frame, text="Batch File Toolkit", style="Header.TLabel").pack(anchor=tk.W)
        ttk.Label(
            header_frame,
            text="100% offline file utility — Rename, Convert Images, Find Duplicates, Auto-Classify",
            style="Subheader.TLabel",
        ).pack(anchor=tk.W)

        # Tabbed Notebook
        self.notebook = ttk.Notebook(outer)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self._build_rename_tab()
        self._build_images_tab()
        self._build_duplicates_tab()
        self._build_classify_tab()

        # Bottom global status bar
        self.global_status = tk.StringVar(value="Ready.")
        status_bar = ttk.Label(
            outer,
            textvariable=self.global_status,
            style="Status.TLabel",
            relief=tk.SUNKEN,
            anchor=tk.W,
            padding=(6, 3),
        )
        status_bar.pack(fill=tk.X, pady=(8, 0))

    # -----------------------------------------------------------------------
    # Background worker helper
    # -----------------------------------------------------------------------

    def _run_async(
        self,
        status_text: str,
        worker: Callable[[], object],
        on_success: Callable[[object], None],
    ) -> None:
        if self._busy:
            messagebox.showinfo("Busy", "Another operation is currently running. Please wait.")
            return

        self._busy = True
        self.global_status.set(status_text)
        self.root.configure(cursor="watch")

        def _target() -> None:
            try:
                result = worker()
            except Exception as exc:  # noqa: BLE001
                self.root.after(0, lambda e=exc: self._finish_error(e))
            else:
                self.root.after(0, lambda r=result: self._finish_success(r, on_success))

        threading.Thread(target=_target, daemon=True).start()

    def _finish_success(self, result: object, callback: Callable[[object], None]) -> None:
        self._busy = False
        self.root.configure(cursor="")
        callback(result)

    def _finish_error(self, exc: Exception) -> None:
        self._busy = False
        self.root.configure(cursor="")
        self.global_status.set(f"Error: {exc}")
        messagebox.showerror("Operation Failed", str(exc))

    def _browse_folder(self, target_var: tk.StringVar, title: str = "Select Folder") -> None:
        initial = target_var.get().strip() or str(Path.home())
        chosen = filedialog.askdirectory(title=title, initialdir=initial)
        if chosen:
            target_var.set(chosen)

    # -----------------------------------------------------------------------
    # Tab 1: Batch Rename
    # -----------------------------------------------------------------------

    def _build_rename_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  1. Batch Rename  ")

        # Folder row
        folder_row = ttk.Frame(tab)
        folder_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(folder_row, text="Target Folder:", width=14).pack(side=tk.LEFT)
        self.rename_folder = tk.StringVar()
        ttk.Entry(folder_row, textvariable=self.rename_folder).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6)
        )
        ttk.Button(
            folder_row,
            text="Browse...",
            command=lambda: self._browse_folder(self.rename_folder, "Select Folder to Rename"),
        ).pack(side=tk.LEFT)
        self.rename_recursive = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            folder_row, text="Include subfolders", variable=self.rename_recursive
        ).pack(side=tk.LEFT, padx=(10, 0))

        # Rules frame
        rules = ttk.LabelFrame(tab, text="Rename Rules", padding=8)
        rules.pack(fill=tk.X, pady=(0, 8))
        for col in (1, 3):
            rules.columnconfigure(col, weight=1)

        self.rename_prefix = tk.StringVar()
        self.rename_suffix = tk.StringVar()
        self.rename_find = tk.StringVar()
        self.rename_replace = tk.StringVar()

        ttk.Label(rules, text="Prefix:").grid(row=0, column=0, sticky=tk.W, padx=(0, 6), pady=3)
        ttk.Entry(rules, textvariable=self.rename_prefix).grid(
            row=0, column=1, sticky=tk.EW, padx=(0, 14), pady=3
        )
        ttk.Label(rules, text="Suffix (before ext):").grid(
            row=0, column=2, sticky=tk.W, padx=(0, 6), pady=3
        )
        ttk.Entry(rules, textvariable=self.rename_suffix).grid(row=0, column=3, sticky=tk.EW, pady=3)

        ttk.Label(rules, text="Find text:").grid(row=1, column=0, sticky=tk.W, padx=(0, 6), pady=3)
        ttk.Entry(rules, textvariable=self.rename_find).grid(
            row=1, column=1, sticky=tk.EW, padx=(0, 14), pady=3
        )
        ttk.Label(rules, text="Replace with:").grid(
            row=1, column=2, sticky=tk.W, padx=(0, 6), pady=3
        )
        ttk.Entry(rules, textvariable=self.rename_replace).grid(row=1, column=3, sticky=tk.EW, pady=3)

        # Sequential numbering row
        num_row = ttk.Frame(rules)
        num_row.grid(row=2, column=0, columnspan=4, sticky=tk.EW, pady=(6, 0))
        self.rename_use_num = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            num_row, text="Sequential numbering", variable=self.rename_use_num
        ).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(num_row, text="Start:").pack(side=tk.LEFT)
        self.rename_start = tk.StringVar(value="1")
        ttk.Spinbox(num_row, from_=0, to=999999, width=6, textvariable=self.rename_start).pack(
            side=tk.LEFT, padx=(4, 12)
        )

        ttk.Label(num_row, text="Digits:").pack(side=tk.LEFT)
        self.rename_padding = tk.StringVar(value="3")
        ttk.Spinbox(num_row, from_=1, to=8, width=4, textvariable=self.rename_padding).pack(
            side=tk.LEFT, padx=(4, 12)
        )

        ttk.Label(num_row, text="Separator:").pack(side=tk.LEFT)
        self.rename_sep = tk.StringVar(value="_")
        ttk.Entry(num_row, width=5, textvariable=self.rename_sep).pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(num_row, text="Position:").pack(side=tk.LEFT)
        self.rename_num_pos = tk.StringVar(value="suffix")
        ttk.Combobox(
            num_row,
            textvariable=self.rename_num_pos,
            values=("suffix", "prefix"),
            state="readonly",
            width=8,
        ).pack(side=tk.LEFT, padx=(4, 0))

        # Action buttons
        btn_row = ttk.Frame(tab)
        btn_row.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(
            btn_row, text="Preview Rename", style="Accent.TButton", command=self._on_rename_preview
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            btn_row, text="Apply Rename", style="Accent.TButton", command=self._on_rename_apply
        ).pack(side=tk.LEFT)
        self.rename_summary = tk.StringVar(value="Click 'Preview Rename' to see changes before applying.")
        ttk.Label(btn_row, textvariable=self.rename_summary).pack(side=tk.RIGHT)

        # Preview table
        table_frame = ttk.Frame(tab)
        table_frame.pack(fill=tk.BOTH, expand=True)
        cols = ("old_name", "new_name", "status")
        self.rename_tree = ttk.Treeview(table_frame, columns=cols, show="headings", selectmode="browse")
        self.rename_tree.heading("old_name", text="Original Filename")
        self.rename_tree.heading("new_name", text="New Filename")
        self.rename_tree.heading("status", text="Status")
        self.rename_tree.column("old_name", width=320)
        self.rename_tree.column("new_name", width=320)
        self.rename_tree.column("status", width=180)

        yscroll = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.rename_tree.yview)
        self.rename_tree.configure(yscrollcommand=yscroll.set)
        self.rename_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        yscroll.pack(side=tk.RIGHT, fill=tk.Y)

    def _on_rename_preview(self) -> None:
        folder = self.rename_folder.get().strip()
        if not folder:
            messagebox.showwarning("Missing Folder", "Please select a target folder first.")
            return
        try:
            start_num = int(self.rename_start.get().strip())
            padding = int(self.rename_padding.get().strip())
        except ValueError:
            messagebox.showerror("Invalid Number", "Start number and Digits must be valid integers.")
            return

        def _work() -> list[core.RenameItem]:
            return core.preview_rename(
                folder,
                prefix=self.rename_prefix.get(),
                suffix=self.rename_suffix.get(),
                find_text=self.rename_find.get(),
                replace_text=self.rename_replace.get(),
                use_numbering=self.rename_use_num.get(),
                start_number=start_num,
                padding=padding,
                number_separator=self.rename_sep.get(),
                number_position=self.rename_num_pos.get(),
                recursive=self.rename_recursive.get(),
            )

        def _done(items: object) -> None:
            assert isinstance(items, list)
            self._rename_items = items
            self.rename_tree.delete(*self.rename_tree.get_children())
            ready = 0
            conflicts = 0
            for item in items:
                if item.conflict:
                    status = f"Conflict: {item.conflict}"
                    conflicts += 1
                elif item.changed:
                    status = "Ready"
                    ready += 1
                else:
                    status = "Unchanged"
                self.rename_tree.insert("", tk.END, values=(item.old_name, item.new_name, status))

            summary = f"{len(items)} file(s): {ready} ready, {conflicts} conflict(s)."
            self.rename_summary.set(summary)
            self.global_status.set(f"Rename preview complete — {summary}")

        self._run_async("Building rename preview...", _work, _done)

    def _on_rename_apply(self) -> None:
        if not self._rename_items:
            messagebox.showinfo("Preview Required", "Please click 'Preview Rename' before applying.")
            return
        ready_count = sum(1 for i in self._rename_items if i.changed and not i.conflict)
        if ready_count == 0:
            messagebox.showinfo("Nothing to Rename", "No files are ready to be renamed.")
            return
        if not messagebox.askyesno(
            "Confirm Batch Rename",
            f"Rename {ready_count} file(s)? Files with conflicts or no changes will be skipped.",
        ):
            return

        items_snapshot = list(self._rename_items)

        def _work() -> core.RenameResult:
            return core.apply_rename(items_snapshot)

        def _done(res: object) -> None:
            assert isinstance(res, core.RenameResult)
            self._rename_items = []
            msg = (
                f"Renamed {len(res.renamed)} file(s), "
                f"skipped {len(res.skipped)}, errors {len(res.errors)}."
            )
            self.rename_summary.set(msg)
            self.global_status.set(msg)
            if res.errors:
                err_text = "\n".join(f"{p.name}: {e}" for p, e in res.errors[:10])
                messagebox.showwarning("Completed with Errors", f"{msg}\n\n{err_text}")
            else:
                messagebox.showinfo("Batch Rename Complete", msg)
            # Refresh preview table so it reflects current folder state.
            self._on_rename_preview()

        self._run_async("Applying batch rename...", _work, _done)

    # -----------------------------------------------------------------------
    # Tab 2: Image Convert / Resize
    # -----------------------------------------------------------------------

    def _build_images_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  2. Image Convert / Resize  ")

        # Source & Output folders
        paths_frame = ttk.LabelFrame(tab, text="Folders", padding=8)
        paths_frame.pack(fill=tk.X, pady=(0, 8))
        paths_frame.columnconfigure(1, weight=1)

        self.img_source = tk.StringVar()
        self.img_output = tk.StringVar()

        ttk.Label(paths_frame, text="Source Folder:").grid(row=0, column=0, sticky=tk.W, pady=3)
        ttk.Entry(paths_frame, textvariable=self.img_source).grid(
            row=0, column=1, sticky=tk.EW, padx=6, pady=3
        )
        ttk.Button(
            paths_frame,
            text="Browse...",
            command=lambda: self._browse_folder(self.img_source, "Select Source Images Folder"),
        ).grid(row=0, column=2, pady=3)

        ttk.Label(paths_frame, text="Output Folder:").grid(row=1, column=0, sticky=tk.W, pady=3)
        ttk.Entry(paths_frame, textvariable=self.img_output).grid(
            row=1, column=1, sticky=tk.EW, padx=6, pady=3
        )
        ttk.Button(
            paths_frame,
            text="Browse...",
            command=lambda: self._browse_folder(self.img_output, "Select Output Folder"),
        ).grid(row=1, column=2, pady=3)
        ttk.Label(
            paths_frame,
            text="(Leave Output Folder blank to save into a 'converted' subfolder inside Source Folder.)",
            style="Subheader.TLabel",
        ).grid(row=2, column=1, sticky=tk.W, padx=6)

        # Conversion options
        opts = ttk.LabelFrame(tab, text="Conversion & Resize Settings", padding=8)
        opts.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(opts, text="Output Format:").pack(side=tk.LEFT)
        self.img_format = tk.StringVar(value="JPG")
        ttk.Combobox(
            opts,
            textvariable=self.img_format,
            values=("JPG", "PNG", "WebP"),
            state="readonly",
            width=8,
        ).pack(side=tk.LEFT, padx=(6, 16))

        ttk.Label(opts, text="Max Width (px, optional):").pack(side=tk.LEFT)
        self.img_max_width = tk.StringVar(value="1920")
        ttk.Entry(opts, textvariable=self.img_max_width, width=8).pack(side=tk.LEFT, padx=(6, 16))

        ttk.Label(opts, text="Quality (1-100):").pack(side=tk.LEFT)
        self.img_quality = tk.StringVar(value="85")
        ttk.Spinbox(opts, from_=1, to=100, width=5, textvariable=self.img_quality).pack(
            side=tk.LEFT, padx=(6, 16)
        )

        self.img_recursive = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Include subfolders", variable=self.img_recursive).pack(
            side=tk.LEFT, padx=(0, 10)
        )
        self.img_overwrite = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Overwrite existing", variable=self.img_overwrite).pack(
            side=tk.LEFT
        )

        # Action bar
        btn_row = ttk.Frame(tab)
        btn_row.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(
            btn_row,
            text="Convert & Resize Images",
            style="Accent.TButton",
            command=self._on_images_run,
        ).pack(side=tk.LEFT)
        self.img_summary = tk.StringVar(
            value="Non-image files are automatically skipped. Aspect ratio is always preserved."
        )
        ttk.Label(btn_row, textvariable=self.img_summary).pack(side=tk.RIGHT)

        # Output log
        self.img_log = scrolledtext.ScrolledText(tab, height=16, state=tk.DISABLED, font=("Consolas", 9))
        self.img_log.pack(fill=tk.BOTH, expand=True)

    def _append_img_log(self, lines: list[str]) -> None:
        self.img_log.configure(state=tk.NORMAL)
        self.img_log.delete("1.0", tk.END)
        self.img_log.insert(tk.END, "\n".join(lines) + "\n")
        self.img_log.configure(state=tk.DISABLED)

    def _on_images_run(self) -> None:
        src = self.img_source.get().strip()
        if not src:
            messagebox.showwarning("Missing Folder", "Please select a source folder first.")
            return
        out = self.img_output.get().strip() or None

        max_w_raw = self.img_max_width.get().strip()
        max_width: int | None = None
        if max_w_raw:
            try:
                max_width = int(max_w_raw)
                if max_width <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Invalid Width", "Max Width must be a positive integer or blank.")
                return

        try:
            quality = int(self.img_quality.get().strip())
            if not (1 <= quality <= 100):
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid Quality", "Quality must be an integer between 1 and 100.")
            return

        fmt = self.img_format.get()

        def _work() -> core.ImageProcessResult:
            return core.convert_and_resize_images(
                src,
                output_folder=out,
                output_format=fmt,
                max_width=max_width,
                quality=quality,
                recursive=self.img_recursive.get(),
                overwrite=self.img_overwrite.get(),
            )

        def _done(res: object) -> None:
            assert isinstance(res, core.ImageProcessResult)
            lines: list[str] = []
            for s, d, (w, h) in res.processed:
                lines.append(f"[OK]    {s.name} -> {d} ({w}x{h})")
            for s, reason in res.skipped:
                lines.append(f"[SKIP]  {s.name} ({reason})")
            for s, err in res.errors:
                lines.append(f"[ERROR] {s}: {err}")
            if not lines:
                lines.append("No files found in the selected folder.")
            self._append_img_log(lines)

            summary = (
                f"Converted {len(res.processed)} image(s), "
                f"skipped {len(res.skipped)}, errors {len(res.errors)}."
            )
            self.img_summary.set(summary)
            self.global_status.set(summary)

        self._run_async("Converting and resizing images...", _work, _done)

    # -----------------------------------------------------------------------
    # Tab 3: Duplicate Finder
    # -----------------------------------------------------------------------

    def _build_duplicates_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  3. Duplicate Finder  ")

        # Scan row
        scan_row = ttk.Frame(tab)
        scan_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(scan_row, text="Scan Folder:", width=14).pack(side=tk.LEFT)
        self.dup_folder = tk.StringVar()
        ttk.Entry(scan_row, textvariable=self.dup_folder).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6)
        )
        ttk.Button(
            scan_row,
            text="Browse...",
            command=lambda: self._browse_folder(self.dup_folder, "Select Folder to Scan"),
        ).pack(side=tk.LEFT, padx=(0, 8))
        self.dup_recursive = tk.BooleanVar(value=True)
        ttk.Checkbutton(scan_row, text="Include subfolders", variable=self.dup_recursive).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(
            scan_row, text="Scan (SHA-256)", style="Accent.TButton", command=self._on_dup_scan
        ).pack(side=tk.LEFT)

        # Results table
        table_frame = ttk.Frame(tab)
        table_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        cols = ("group", "action", "size", "path")
        self.dup_tree = ttk.Treeview(table_frame, columns=cols, show="headings", selectmode="browse")
        self.dup_tree.heading("group", text="Group")
        self.dup_tree.heading("action", text="Action")
        self.dup_tree.heading("size", text="Size")
        self.dup_tree.heading("path", text="File Path")
        self.dup_tree.column("group", width=70, anchor=tk.CENTER)
        self.dup_tree.column("action", width=110, anchor=tk.CENTER)
        self.dup_tree.column("size", width=90, anchor=tk.E)
        self.dup_tree.column("path", width=560)

        yscroll = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.dup_tree.yview)
        self.dup_tree.configure(yscrollcommand=yscroll.set)
        self.dup_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        yscroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Move duplicates row
        move_row = ttk.Frame(tab)
        move_row.pack(fill=tk.X)
        ttk.Label(move_row, text="Move Duplicates To:", width=18).pack(side=tk.LEFT)
        self.dup_dest = tk.StringVar()
        ttk.Entry(move_row, textvariable=self.dup_dest).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6)
        )
        ttk.Button(
            move_row,
            text="Browse...",
            command=lambda: self._browse_folder(self.dup_dest, "Select Folder for Duplicate Files"),
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            move_row,
            text="Move Duplicates (Keep First)",
            style="Accent.TButton",
            command=self._on_dup_move,
        ).pack(side=tk.LEFT)

        self.dup_summary = tk.StringVar(value="Scan a folder to detect exact duplicate files using SHA-256.")
        ttk.Label(tab, textvariable=self.dup_summary).pack(anchor=tk.W, pady=(6, 0))

    def _on_dup_scan(self) -> None:
        folder = self.dup_folder.get().strip()
        if not folder:
            messagebox.showwarning("Missing Folder", "Please select a folder to scan.")
            return
        dest = self.dup_dest.get().strip()
        excludes = [dest] if dest else []

        def _work() -> core.DuplicateScanResult:
            return core.find_duplicates(
                folder,
                recursive=self.dup_recursive.get(),
                exclude_folders=excludes,
            )

        def _done(res: object) -> None:
            assert isinstance(res, core.DuplicateScanResult)
            self._duplicate_groups = res.groups
            self.dup_tree.delete(*self.dup_tree.get_children())
            total_dups = 0
            for idx, group in enumerate(res.groups, start=1):
                size_str = _format_size(group.size_bytes)
                self.dup_tree.insert("", tk.END, values=(f"#{idx}", "Keep", size_str, str(group.keep)))
                for dup in group.duplicates:
                    total_dups += 1
                    self.dup_tree.insert("", tk.END, values=(f"#{idx}", "Move (Dup)", size_str, str(dup)))

            summary = (
                f"Scanned {res.scanned_files} file(s): "
                f"{len(res.groups)} duplicate group(s), {total_dups} duplicate file(s) found"
                + (f", {len(res.errors)} read error(s)." if res.errors else ".")
            )
            self.dup_summary.set(summary)
            self.global_status.set(summary)

        self._run_async("Scanning for duplicates (SHA-256)...", _work, _done)

    def _on_dup_move(self) -> None:
        if not self._duplicate_groups:
            messagebox.showinfo("No Duplicates", "Scan a folder first or no duplicates were found.")
            return
        dest = self.dup_dest.get().strip()
        if not dest:
            messagebox.showwarning(
                "Missing Destination",
                "Please choose a destination folder to move duplicate files into.",
            )
            return

        total_dups = sum(len(g.duplicates) for g in self._duplicate_groups)
        if not messagebox.askyesno(
            "Confirm Move Duplicates",
            f"Move {total_dups} duplicate file(s) to:\n{dest}\n\n"
            "The first file in each group will be kept in its original location.",
        ):
            return

        groups_snapshot = list(self._duplicate_groups)

        def _work() -> core.DuplicateMoveResult:
            return core.move_duplicates(groups_snapshot, dest)

        def _done(res: object) -> None:
            assert isinstance(res, core.DuplicateMoveResult)
            self._duplicate_groups = []
            self.dup_tree.delete(*self.dup_tree.get_children())
            summary = (
                f"Moved {len(res.moved)} duplicate(s), "
                f"skipped {len(res.skipped)}, errors {len(res.errors)}."
            )
            self.dup_summary.set(summary)
            self.global_status.set(summary)
            if res.errors:
                err_text = "\n".join(f"{p.name}: {e}" for p, e in res.errors[:10])
                messagebox.showwarning("Completed with Errors", f"{summary}\n\n{err_text}")
            else:
                messagebox.showinfo("Duplicates Moved", summary)

        self._run_async("Moving duplicate files...", _work, _done)

    # -----------------------------------------------------------------------
    # Tab 4: Auto-Classify
    # -----------------------------------------------------------------------

    def _build_classify_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="  4. Auto-Classify  ")

        # Folder & Config selection
        top = ttk.LabelFrame(tab, text="Folder & Extension Mapping Config", padding=8)
        top.pack(fill=tk.X, pady=(0, 8))
        top.columnconfigure(1, weight=1)

        self.cls_folder = tk.StringVar()
        default_cfg = core.get_default_config_path()
        self.cls_config = tk.StringVar(value=str(default_cfg) if default_cfg.is_file() else "")

        ttk.Label(top, text="Target Folder:").grid(row=0, column=0, sticky=tk.W, pady=3)
        ttk.Entry(top, textvariable=self.cls_folder).grid(
            row=0, column=1, sticky=tk.EW, padx=6, pady=3
        )
        ttk.Button(
            top,
            text="Browse...",
            command=lambda: self._browse_folder(self.cls_folder, "Select Folder to Organize"),
        ).grid(row=0, column=2, pady=3)

        ttk.Label(top, text="Mapping JSON:").grid(row=1, column=0, sticky=tk.W, pady=3)
        ttk.Entry(top, textvariable=self.cls_config).grid(
            row=1, column=1, sticky=tk.EW, padx=6, pady=3
        )
        cfg_btns = ttk.Frame(top)
        cfg_btns.grid(row=1, column=2, pady=3)
        ttk.Button(cfg_btns, text="Browse...", command=self._on_cls_browse_config).pack(
            side=tk.LEFT, padx=(0, 4)
        )
        ttk.Button(cfg_btns, text="Edit JSON...", command=self._on_cls_edit_config).pack(
            side=tk.LEFT
        )

        # Action buttons
        btn_row = ttk.Frame(tab)
        btn_row.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(
            btn_row, text="Preview Classification", style="Accent.TButton", command=self._on_cls_preview
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            btn_row, text="Classify Files", style="Accent.TButton", command=self._on_cls_apply
        ).pack(side=tk.LEFT)
        self.cls_summary = tk.StringVar(
            value="Files with unknown extensions are placed into the 'Others' subfolder."
        )
        ttk.Label(btn_row, textvariable=self.cls_summary).pack(side=tk.RIGHT)

        # Preview table
        table_frame = ttk.Frame(tab)
        table_frame.pack(fill=tk.BOTH, expand=True)
        cols = ("file", "category", "destination")
        self.cls_tree = ttk.Treeview(table_frame, columns=cols, show="headings", selectmode="browse")
        self.cls_tree.heading("file", text="File Name")
        self.cls_tree.heading("category", text="Category Folder")
        self.cls_tree.heading("destination", text="Target Path")
        self.cls_tree.column("file", width=240)
        self.cls_tree.column("category", width=140, anchor=tk.CENTER)
        self.cls_tree.column("destination", width=440)

        yscroll = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.cls_tree.yview)
        self.cls_tree.configure(yscrollcommand=yscroll.set)
        self.cls_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        yscroll.pack(side=tk.RIGHT, fill=tk.Y)

    def _on_cls_browse_config(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Select Classification JSON Config",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if chosen:
            self.cls_config.set(chosen)

    def _on_cls_edit_config(self) -> None:
        """Open a modal JSON editor to customize and save extension-to-folder mappings."""
        cfg_str = self.cls_config.get().strip()
        try:
            mapping = core.load_classify_mapping(cfg_str if cfg_str else None)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Config Error", str(exc))
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Edit Extension Mapping (JSON)")
        dialog.geometry("540x440")
        dialog.transient(self.root)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frame,
            text="Map each subfolder name to a JSON list of file extensions (unlisted go to 'Others'):",
        ).pack(anchor=tk.W, pady=(0, 6))

        editor = scrolledtext.ScrolledText(frame, font=("Consolas", 10))
        editor.pack(fill=tk.BOTH, expand=True)
        editor.insert("1.0", json.dumps(mapping, indent=2) + "\n")

        btn_bar = ttk.Frame(frame)
        btn_bar.pack(fill=tk.X, pady=(8, 0))

        def _reset_default() -> None:
            editor.delete("1.0", tk.END)
            editor.insert("1.0", json.dumps(core.DEFAULT_CLASSIFY_MAPPING, indent=2) + "\n")

        def _save_as() -> None:
            try:
                parsed = json.loads(editor.get("1.0", tk.END))
                if not isinstance(parsed, dict) or not all(isinstance(v, list) for v in parsed.values()):
                    raise ValueError("JSON must map folder names to lists of extensions.")
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("Invalid JSON", str(exc), parent=dialog)
                return

            initial_file = cfg_str or str(core.get_default_config_path())
            save_path = filedialog.asksaveasfilename(
                parent=dialog,
                title="Save Mapping JSON",
                initialfile=Path(initial_file).name,
                defaultextension=".json",
                filetypes=[("JSON files", "*.json")],
            )
            if not save_path:
                return
            try:
                saved = core.save_classify_mapping(parsed, save_path)
            except OSError as exc:
                messagebox.showerror("Save Error", str(exc), parent=dialog)
                return
            self.cls_config.set(str(saved))
            self.global_status.set(f"Saved classification config to {saved}")
            dialog.destroy()

        ttk.Button(btn_bar, text="Reset to Defaults", command=_reset_default).pack(side=tk.LEFT)
        ttk.Button(btn_bar, text="Cancel", command=dialog.destroy).pack(side=tk.RIGHT)
        ttk.Button(btn_bar, text="Save JSON...", style="Accent.TButton", command=_save_as).pack(
            side=tk.RIGHT, padx=(0, 6)
        )

    def _on_cls_preview(self) -> None:
        folder = self.cls_folder.get().strip()
        if not folder:
            messagebox.showwarning("Missing Folder", "Please select a target folder first.")
            return
        cfg = self.cls_config.get().strip() or None

        def _work() -> list[core.ClassifyItem]:
            return core.preview_classify(folder, config_path=cfg)

        def _done(items: object) -> None:
            assert isinstance(items, list)
            self.cls_tree.delete(*self.cls_tree.get_children())
            counts: dict[str, int] = {}
            for item in items:
                counts[item.category] = counts.get(item.category, 0) + 1
                self.cls_tree.insert(
                    "", tk.END, values=(item.source.name, item.category, str(item.target))
                )
            breakdown = ", ".join(f"{cat}: {n}" for cat, n in sorted(counts.items()))
            summary = f"{len(items)} file(s) ready" + (f" ({breakdown})" if breakdown else ".")
            self.cls_summary.set(summary)
            self.global_status.set(f"Classification preview — {summary}")

        self._run_async("Previewing file classification...", _work, _done)

    def _on_cls_apply(self) -> None:
        folder = self.cls_folder.get().strip()
        if not folder:
            messagebox.showwarning("Missing Folder", "Please select a target folder first.")
            return
        cfg = self.cls_config.get().strip() or None

        if not messagebox.askyesno(
            "Confirm Auto-Classify",
            f"Move top-level files in:\n{folder}\ninto category subfolders?",
        ):
            return

        def _work() -> core.ClassifyResult:
            return core.classify_files(folder, config_path=cfg)

        def _done(res: object) -> None:
            assert isinstance(res, core.ClassifyResult)
            self.cls_tree.delete(*self.cls_tree.get_children())
            for src, dst, cat in res.moved:
                self.cls_tree.insert("", tk.END, values=(src.name, cat, str(dst)))
            summary = f"Classified {len(res.moved)} file(s), errors {len(res.errors)}."
            self.cls_summary.set(summary)
            self.global_status.set(summary)
            if res.errors:
                err_text = "\n".join(f"{p.name}: {e}" for p, e in res.errors[:10])
                messagebox.showwarning("Completed with Errors", f"{summary}\n\n{err_text}")
            else:
                messagebox.showinfo("Auto-Classify Complete", summary)

        self._run_async("Classifying files...", _work, _done)


def main() -> None:
    root = tk.Tk()
    BatchFileToolkitApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
