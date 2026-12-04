"""v0.4 GUI entry point with Carel cDesign import planning."""

from __future__ import annotations

from dataclasses import replace
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .atvise_symbols import AtviseSymbolExportError, atvise_symbol_line, is_physical_batch_mapping
from .carel_convert import apply_carel_import_plan, batch_carel_read_items, build_carel_import_plan
from .carel_import import load_carel_xls
from .gui import enabled_mark, vars_for
from .gui_import_scan import ImportBatchScanWindow
from .gui_scada import ScadaProjectEditor
from .gui_widgets import tree_with_scrollbars
from .mapping_lifecycle import remove_server_mappings
from .models import ServerMapping
from .live_test import target_for_request


class CarelProjectEditor(ScadaProjectEditor):
    def _build_menu(self):
        super()._build_menu()
        menu = self.nametowidget(self.cget("menu"))
        import_menu = tk.Menu(menu, tearoff=False)
        import_menu.add_command(label="Carel cDesign XLS import...", command=self.preview_carel_xls)
        menu.add_cascade(label="Carel", menu=import_menu)

    def _build_mappings_tab(self):
        """Show TCP Server mappings grouped by source device."""
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text="TCP Server Mappings")
        self.mappings_tree = ttk.Treeview(
            tab,
            columns=("request", "type", "register", "perm", "dtype", "count", "enabled", "symbol"),
            show="tree headings",
        )
        self.mappings_tree.heading("#0", text="Source device / Mapping")
        self.mappings_tree.column("#0", width=250, anchor="w")
        for key, title, width in (
            ("request", "Request", 190), ("type", "Type", 120), ("register", "Register", 80),
            ("perm", "Access", 65), ("dtype", "Data type", 100), ("count", "Count", 55),
            ("enabled", "Enabled", 65), ("symbol", "atvise Symbol export", 310),
        ):
            self.mappings_tree.heading(key, text=title)
            self.mappings_tree.column(key, width=width, anchor="w")
        self.mappings_tree.pack(fill="both", expand=True)

        buttons = ttk.Frame(tab); buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Add", command=self.add_mapping).pack(side="left")
        ttk.Button(buttons, text="Edit", command=self.edit_mapping).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Delete", command=self.delete_mapping).pack(side="left", padx=(6, 0))
        ttk.Button(buttons, text="Edit atvise group", command=self.edit_atvise_symbol_group).pack(side="left", padx=(16, 0))
        ttk.Button(buttons, text="Collapse all", command=lambda: self._set_mapping_groups(False)).pack(side="right")
        ttk.Button(buttons, text="Expand all", command=lambda: self._set_mapping_groups(True)).pack(side="right", padx=(0, 6))

    def _set_mapping_groups(self, opened: bool):
        for iid in self.mappings_tree.get_children(""):
            self.mappings_tree.item(iid, open=opened)

    def refresh_mappings(self):
        if not hasattr(self, "mappings_tree"):
            return
        open_items = {
            iid
            for root in self.mappings_tree.get_children("")
            for iid in (root, *self.mappings_tree.get_children(root))
            if self.mappings_tree.item(iid, "open")
        }
        self.mappings_tree.delete(*self.mappings_tree.get_children())
        grouped = {}
        aliases = {}
        for index, mapping in enumerate(self.project.mappings):
            # Symbol aliases describe individual SCADA variables inside a
            # deployed block.  They belong in the .Symbol export, not in the
            # list of physical RutOS TCP Server mappings.
            if not mapping.deploy:
                aliases.setdefault((mapping.device, mapping.request), []).append((index, mapping))
                continue
            grouped.setdefault(mapping.device, []).append((index, mapping))
        for device_name, mappings in grouped.items():
            group_iid = f"device::{device_name}"
            source = self._mapping_source_device(device_name)
            symbol_group = ((source.symbol_group if source else None) or device_name).strip()
            self.mappings_tree.insert(
                "", "end", iid=group_iid, text=f"{device_name}   [{symbol_group}]",
                open=(group_iid in open_items or not open_items),
                values=("", "", "", "", "", "", "", ""),
                tags=("device_group",),
            )
            for index, mapping in mappings:
                mapping_iid = f"mapping::{index}"
                mapping_aliases = aliases.get((mapping.device, mapping.request), [])
                raw_batch = is_physical_batch_mapping(mapping)
                symbol_text = ""
                if not mapping_aliases and mapping.export_symbol and not raw_batch:
                    try:
                        symbol_text = atvise_symbol_line(mapping).rstrip(",")
                    except AtviseSymbolExportError as exc:
                        symbol_text = f"Export error: {exc}"
                self.mappings_tree.insert(
                    group_iid, "end", iid=mapping_iid, text=mapping.name,
                    open=(mapping_iid in open_items),
                    values=(mapping.request, mapping.register_type, mapping.register, mapping.permissions,
                            mapping.data_type, mapping.count, enabled_mark(mapping.enabled), symbol_text),
                    tags=("write_mapping",) if mapping.permissions == "w" else ("read_mapping",),
                )
                for alias_index, alias in mapping_aliases:
                    try:
                        alias_symbol = atvise_symbol_line(alias).rstrip(",")
                    except AtviseSymbolExportError as exc:
                        alias_symbol = f"Export error: {exc}"
                    self.mappings_tree.insert(
                        mapping_iid, "end", iid=f"alias::{alias_index}", text=alias.name,
                        values=(alias.request, alias.register_type, alias.register, alias.permissions,
                                alias.symbol_data_type or alias.data_type, alias.count,
                                enabled_mark(alias.enabled), alias_symbol),
                        tags=("symbol_alias",),
                    )
                if raw_batch and not mapping_aliases:
                    self.mappings_tree.insert(
                        mapping_iid, "end", iid=f"missing-aliases::{index}",
                        text="(symbol aliases unavailable)",
                        values=("", "", "", "", "", "", "", "Open saved YAML or repeat the original source import"),
                        tags=("missing_aliases",),
                    )
        self.mappings_tree.tag_configure("symbol_alias", foreground="#245b8a")
        self.mappings_tree.tag_configure("missing_aliases", foreground="#a33a2b")
        self.mappings_tree.tag_configure("device_group", foreground="#25364a")
        self.mappings_tree.tag_configure("read_mapping", foreground="#245b8a")
        self.mappings_tree.tag_configure("write_mapping", foreground="#7a3f88")

    def _mapping_source_device(self, device_name: str):
        return next(
            (source for source in (*self.project.devices, *self.project.tcp_clients) if source.name == device_name),
            None,
        )

    def _selected_mapping_device_name(self):
        selection = self.mappings_tree.selection()
        if not selection:
            return None
        iid = selection[0]
        if iid.startswith("mapping::"):
            iid = self.mappings_tree.parent(iid)
        if not iid.startswith("device::"):
            return None
        return iid.split("::", 1)[1]

    def edit_atvise_symbol_group(self):
        device_name = self._selected_mapping_device_name()
        if device_name is None:
            messagebox.showinfo(
                "atvise symbol group",
                "Select a source-device expander or one of its TCP mappings first.",
                parent=self,
            )
            return
        source = self._mapping_source_device(device_name)
        if source is None:
            messagebox.showerror(
                "atvise symbol group",
                f"Source device {device_name!r} could not be found.",
                parent=self,
            )
            return
        current = source.symbol_group or source.name
        value = simpledialog.askstring(
            "atvise symbol group",
            "Folder name written as [group] in the exported .Symbol file.\n"
            "Leave empty to use the source device name:",
            initialvalue=current,
            parent=self,
        )
        if value is None:
            return
        value = value.strip()
        if any(ch in value for ch in "[]\r\n"):
            messagebox.showerror(
                "Invalid atvise symbol group",
                "The group name cannot contain [, ], or a line break.",
                parent=self,
            )
            return
        source.symbol_group = value or None
        self.mark_dirty()
        self.refresh_mappings()
        shown = source.symbol_group or source.name
        self.status.set(f"atvise symbol group for {source.name}: [{shown}]")

    def _mapping_index_from_selection(self):
        selection = self.mappings_tree.selection()
        if not selection:
            return None
        iid = selection[0]
        if not iid.startswith("mapping::"):
            return None
        return int(iid.split("::", 1)[1])

    def edit_mapping(self):
        if len(self.mappings_tree.selection()) > 1:
            messagebox.showinfo("Edit mapping", "Select exactly one mapping to edit.", parent=self)
            return
        index = self._mapping_index_from_selection()
        if index is None:
            messagebox.showinfo("TCP mapping", "Expand a source device and select a mapping to edit.", parent=self)
            return
        mapping = self.project.mappings[index]
        values = self._mapping_dialog(vars_for(mapping))
        if not values:
            return
        access = self._mapping_access(values["device"], values["request"])
        self.project.mappings[index] = replace(
            mapping,
            name=values["name"], device=values["device"], request=values["request"],
            register=int(values["register"]), register_type=values["register_type"],
            enabled=bool(values["enabled"]), permissions=access, data_type=values["data_type"],
            count=int(values["count"]),
        )
        self.mark_dirty()
        self.refresh_mappings()

    def delete_mapping(self):
        index = self._mapping_index_from_selection()
        if index is None:
            messagebox.showinfo("TCP mapping", "Expand a source device and select a mapping to delete.", parent=self)
            return
        remove_server_mappings(self.project, [index])
        self.mark_dirty()
        self.refresh_mappings()

    def preview_carel_xls(self):
        filename = filedialog.askopenfilename(
            parent=self,
            title="Open Carel cDesign Modbus export",
            filetypes=[("Carel / Excel 97-2003", "*.xls"), ("All files", "*.*")],
        )
        if not filename:
            return
        try:
            preview = load_carel_xls(filename)
        except Exception as exc:
            messagebox.showerror("Carel import", str(exc), parent=self)
            return
        CarelPreviewWindow(self, preview)


class CarelPreviewWindow(tk.Toplevel):
    def __init__(self, parent: CarelProjectEditor, preview):
        super().__init__(parent)
        self.parent = parent
        self.preview = preview
        self.plan = []
        self.plan_by_iid = {}
        self.title("Carel cDesign XLS import")
        self.geometry("1450x820")
        self.transient(parent)

        summary = (
            f"File: {preview.path}\n"
            f"Sheets: {', '.join(preview.sheets) or '<none>'}\n"
            f"Detected header row: {preview.header_row or '<not detected>'}   Candidate rows: {len(preview.rows)}"
        )
        ttk.Label(self, text=summary, justify="left").pack(fill="x", padx=10, pady=(10, 5))

        options = ttk.LabelFrame(self, text="Import options")
        options.pack(fill="x", padx=10, pady=(0, 5))
        ttk.Label(options, text="Target Modbus device:").grid(row=0, column=0, padx=6, pady=6, sticky="w")
        self.device_var = tk.StringVar()
        self.device_targets = {
            **{f"[RTU] {device.name}": device.name for device in parent.project.devices},
            **{f"[TCP] {device.name}": device.name for device in parent.project.tcp_clients},
        }
        devices = list(self.device_targets)
        self.device_box = ttk.Combobox(options, textvariable=self.device_var, values=devices, state="readonly", width=32)
        self.device_box.grid(row=0, column=1, padx=6, pady=6, sticky="w")
        if devices:
            self.device_var.set(devices[0])

        self.add_one_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(options, text="Carel Index + 1 for RutOS request address", variable=self.add_one_var).grid(row=0, column=2, padx=12, pady=6, sticky="w")
        ttk.Label(options, text="TCP Server mapping start:").grid(row=0, column=3, padx=(12, 4), pady=6, sticky="w")
        self.start_var = tk.StringVar(value="1025")
        ttk.Entry(options, textvariable=self.start_var, width=8).grid(row=0, column=4, padx=4, pady=6, sticky="w")
        ttk.Button(options, text="Build import plan", command=self.build_plan).grid(row=0, column=5, padx=10, pady=6)

        ttk.Label(options, text="Existing names:").grid(row=1, column=0, padx=6, pady=(0, 6), sticky="w")
        self.conflict_var = tk.StringVar(value="Skip existing")
        ttk.Combobox(
            options,
            textvariable=self.conflict_var,
            values=("Skip existing", "Replace matching on selected device"),
            state="readonly",
            width=36,
        ).grid(row=1, column=1, columnspan=2, padx=6, pady=(0, 6), sticky="w")

        self.write_companions_var = tk.BooleanVar(value=False)
        self.write_only_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            options,
            text="Write requests only (do not create reads or read mappings)",
            variable=self.write_only_var,
        ).grid(row=2, column=0, columnspan=6, padx=6, pady=(0, 6), sticky="w")
        ttk.Checkbutton(
            options,
            text="Create SCADA write companions for selected ReadWrite Coil/HoldingRegister values",
            variable=self.write_companions_var,
        ).grid(row=3, column=0, columnspan=6, padx=6, pady=(0, 6), sticky="w")

        self.batch_writes_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            options,
            text="Batch write requests (FC15/FC16; test on target hardware first)",
            variable=self.batch_writes_var,
        ).grid(row=4, column=0, columnspan=6, padx=6, pady=(0, 6), sticky="w")

        self.read_mode_var = tk.StringVar(value="batched")
        ttk.Label(options, text="Read import mode:").grid(row=5, column=0, padx=6, pady=(0, 6), sticky="w")
        ttk.Radiobutton(
            options,
            text="Batched (recommended; FC03/FC04 up to 100 registers, FC01/FC02 up to 1000 bits)",
            variable=self.read_mode_var,
            value="batched",
        ).grid(row=5, column=1, columnspan=4, padx=6, pady=(0, 6), sticky="w")
        ttk.Radiobutton(
            options,
            text="Register by register",
            variable=self.read_mode_var,
            value="individual",
        ).grid(row=5, column=5, padx=6, pady=(0, 6), sticky="w")

        filters = ttk.Frame(self); filters.pack(fill="x", padx=10, pady=(0, 5))
        ttk.Label(filters, text="Modbus type:").pack(side="left")
        self.area_var = tk.StringVar(value="All")
        areas = ["All"] + sorted({r.modbus_type for r in preview.rows if r.modbus_type})
        ttk.Combobox(filters, textvariable=self.area_var, values=areas, state="readonly", width=20).pack(side="left", padx=(4, 12))
        ttk.Label(filters, text="Direction:").pack(side="left")
        self.direction_var = tk.StringVar(value="All")
        directions = ["All"] + sorted({r.access for r in preview.rows if r.access})
        ttk.Combobox(filters, textvariable=self.direction_var, values=directions, state="readonly", width=16).pack(side="left", padx=(4, 12))
        ttk.Button(filters, text="Apply filter", command=self.apply_filter).pack(side="left")
        ttk.Button(filters, text="Select all visible", command=self.select_all_visible).pack(side="left", padx=(12, 4))
        ttk.Button(filters, text="Clear selection", command=self.clear_selection).pack(side="left")

        tree_frame, self.tree = tree_with_scrollbars(
            self,
            columns=("name", "carel", "area", "dtype", "direction", "fc", "rutos", "server", "status"),
            show="headings", selectmode="extended",
        )
        for key, title, width in (
            ("name", "Name", 330), ("carel", "Carel index", 80), ("area", "Modbus type", 120),
            ("dtype", "Data type", 85), ("direction", "Direction", 85), ("fc", "FC", 42),
            ("rutos", "RutOS addr", 75), ("server", "TCP Server", 105), ("status", "Status", 260),
        ):
            self.tree.heading(key, text=title); self.tree.column(key, width=width, anchor="w")
        tree_frame.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self._populate_parsed_rows(preview.rows)

        footer = ttk.Frame(self); footer.pack(fill="x", padx=10, pady=(0, 10))
        self.info_var = tk.StringVar(value="Parse preview only. Build an import plan before anything is added to the project.")
        ttk.Label(footer, textvariable=self.info_var).pack(side="left")
        ttk.Button(footer, text="Close", command=self.destroy).pack(side="right")
        self.import_button = ttk.Button(footer, text="Import selected ready rows", command=self.apply_plan, state="disabled")
        self.import_button.pack(side="right", padx=(0, 8))
        self.scan_button = ttk.Button(footer, text="Scan proposed batches", command=self.scan_batches, state="disabled")
        self.scan_button.pack(side="right", padx=(0, 8))

    def _row_visible(self, row) -> bool:
        area = self.area_var.get(); direction = self.direction_var.get()
        return (area == "All" or row.modbus_type == area) and (direction == "All" or row.access == direction)

    def _clear_tree(self):
        for item_id in self.tree.get_children(): self.tree.delete(item_id)

    def _populate_parsed_rows(self, rows):
        self._clear_tree()
        for row in rows:
            if self._row_visible(row):
                self.tree.insert("", "end", values=(row.name, row.register, row.modbus_type, row.data_type, row.access, "", "", "", "Parsed"))

    def _populate_plan_rows(self):
        self._clear_tree(); self.plan_by_iid = {}; ready = 0; skipped = 0; conflicts = 0; replacements = 0
        for index, item in enumerate(self.plan):
            row = item.source
            if not self._row_visible(row): continue
            request = item.request; mapping = item.mapping
            if request and mapping:
                ready += 1; server = f"{mapping.register_type}:{mapping.register}"; fc = int(request.function); rutos = request.register
            else:
                skipped += 1; server = ""; fc = ""; rutos = ""
            status_lower = item.status.lower()
            if "existing" in status_lower or "belongs to another device" in status_lower:
                conflicts += 1
            if item.replace_existing:
                replacements += 1
            tag = "replace" if item.replace_existing else ("conflict" if "existing" in status_lower or "another device" in status_lower else ("skip" if request is None else "ready"))
            iid = self.tree.insert("", "end", values=(row.name, row.register, row.modbus_type, row.data_type, row.access, fc, rutos, server, item.status), tags=(tag,))
            self.plan_by_iid[iid] = index
        self.tree.tag_configure("ready", foreground="#176b2c")
        self.tree.tag_configure("replace", foreground="#9a6500")
        self.tree.tag_configure("conflict", foreground="#a32929")
        self.tree.tag_configure("skip", foreground="#6a6a6a")
        self.info_var.set(
            f"Visible plan: {ready} ready ({replacements} replacements), {skipped} skipped, "
            f"{conflicts} conflicts. Select ready rows to import."
        )
        self.import_button.configure(state="normal" if ready else "disabled")
        self.scan_button.configure(state="normal" if ready else "disabled")

    def apply_filter(self):
        self._populate_plan_rows() if self.plan else self._populate_parsed_rows(self.preview.rows)

    def select_all_visible(self): self.tree.selection_set(self.tree.get_children())
    def clear_selection(self): self.tree.selection_remove(self.tree.selection())

    def build_plan(self):
        if not self.device_var.get():
            messagebox.showerror("Carel import", "Create or select a Modbus RTU device or TCP client first.", parent=self); return
        device_name = self.device_targets[self.device_var.get()]
        try:
            self.plan = build_carel_import_plan(
                self.parent.project, self.preview.rows, device_name=device_name,
                add_one_to_index=self.add_one_var.get(), mapping_start=int(self.start_var.get()),
                conflict_policy="replace" if self.conflict_var.get().startswith("Replace") else "skip",
                write_only=self.write_only_var.get(),
            )
        except Exception as exc:
            messagebox.showerror("Carel import", str(exc), parent=self); return
        self._populate_plan_rows()

    def scan_batches(self):
        if self.read_mode_var.get() != "batched" or self.write_only_var.get():
            messagebox.showinfo(
                "Batch scan", "Select Batched read import mode; write-only imports have no read batches to scan.",
                parent=self,
            )
            return
        selected = [self.plan_by_iid[iid] for iid in self.tree.selection() if iid in self.plan_by_iid]
        indexes = selected or list(self.plan_by_iid.values())
        items = [
            self.plan[index] for index in indexes
            if self.plan[index].request is not None and self.plan[index].mapping is not None
        ]
        if not items:
            messagebox.showinfo("Batch scan", "Build a plan containing ready read rows first.", parent=self)
            return
        device_name = self.device_targets[self.device_var.get()]
        device = next(
            source for source in (*self.parent.project.devices, *self.parent.project.tcp_clients)
            if source.name == device_name
        )
        requests, _mappings, _items = batch_carel_read_items(device, items)
        execute = self.parent.prompt_live_test_executor()
        if execute is None:
            return
        targets = [
            target_for_request(
                self.parent.project.devices, self.parent.project.tcp_clients,
                self.parent.project.connections, device_name=device_name, request=request,
            )
            for request in requests
        ]
        ImportBatchScanWindow(self, targets=targets, execute=execute)

    def apply_plan(self):
        if not self.plan: return
        selected_items = []
        for iid in self.tree.selection():
            plan_index = self.plan_by_iid.get(iid)
            if plan_index is not None:
                item = self.plan[plan_index]
                if item.request is not None and item.mapping is not None: selected_items.append(item)
        if not selected_items:
            messagebox.showwarning("Carel import", "Select at least one ready row to import.", parent=self); return
        device_name = self.device_targets[self.device_var.get()]
        write_only = self.write_only_var.get()
        create_writes = self.write_companions_var.get() or write_only
        extra = "\nOnly write requests/mappings will be created; no reads will be duplicated." if write_only else ""
        if self.write_companions_var.get() and not write_only:
            extra += "\nSCADA write companions will also be created for selected ReadWrite Coil/HoldingRegister rows."
        if create_writes and self.batch_writes_var.get():
            extra += "\nWrites will be grouped into FC15/FC16 blocks."
        batch_reads = self.read_mode_var.get() == "batched"
        if batch_reads:
            extra += "\nSelected reads will share bounded block requests using RutOS tag offsets."
        if not messagebox.askyesno(
            "Carel import",
            f"Import {len(selected_items)} selected Carel variables into {self.device_var.get()}?\n\n"
            "Selected rows will be packed into compact TCP Server blocks per Modbus type."
            f"{extra}\nThis does not deploy to RutOS.", parent=self,
        ):
            return
        try:
            read_count, write_count = apply_carel_import_plan(
                self.parent.project, selected_items, device_name=device_name,
                mapping_start=int(self.start_var.get()), create_write_companions=create_writes,
                batch_reads=batch_reads, write_only=write_only,
                batch_writes=create_writes and self.batch_writes_var.get(),
            )
        except Exception as exc:
            messagebox.showerror("Carel import", str(exc), parent=self); return
        self.parent.mark_dirty(); self.parent.refresh_all()
        self.info_var.set(f"Imported {read_count} Carel variables and {write_count} SCADA write companions. Review mappings and Validate before deployment.")
        messagebox.showinfo("Carel import", f"Imported {read_count} Carel variables.\nCreated {write_count} write companions.", parent=self)


def main() -> None:
    CarelProjectEditor().mainloop()


if __name__ == "__main__":
    main()
