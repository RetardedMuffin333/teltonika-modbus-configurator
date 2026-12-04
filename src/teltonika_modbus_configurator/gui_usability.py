"""Usability layer for large Modbus projects.

Keeps Carel import conservative while making large request/mapping sets easier to
work with: double-click edits, multi-delete, deliberate multi-select write-request
creation, and direct TCP Server mapping creation from requests.
"""

from __future__ import annotations

from tkinter import messagebox, ttk

from .existing_request_batching import apply_existing_batch_plan, build_existing_batch_plan
from .gui_carel import CarelProjectEditor
from .mapping_lifecycle import (
    deployed_mappings_for_request,
    remove_server_mappings,
    remove_symbol_aliases_for_requests,
)
from .request_mapping import create_tcp_mappings_from_requests
from .scada_write import create_write_request_companion, manual_write_companion_details


def selected_numeric_indices(selection) -> list[int]:
    result = []
    for iid in selection:
        try:
            result.append(int(iid))
        except (TypeError, ValueError):
            continue
    return sorted(set(result), reverse=True)


def selected_mapping_indices(selection) -> list[int]:
    result = []
    for iid in selection:
        if not str(iid).startswith("mapping::"):
            continue
        try:
            result.append(int(str(iid).split("::", 1)[1]))
        except ValueError:
            continue
    return sorted(set(result), reverse=True)


class UsableCarelProjectEditor(CarelProjectEditor):
    def _build_devices_tab(self):
        super()._build_devices_tab()
        self.requests_tree.configure(selectmode="extended")
        self.requests_tree.bind("<Double-1>", self._double_click_rtu_request)
        action_bar = self.rtu_request_actions
        ttk.Separator(action_bar, orient="vertical").pack(side="left", fill="y", padx=7)
        ttk.Button(action_bar, text="Create mapping(s)", command=self.create_rtu_tcp_mappings).pack(side="left", padx=3)
        ttk.Button(action_bar, text="Create write request(s)", command=self.create_rtu_scada_write_target).pack(side="left", padx=3)
        ttk.Separator(action_bar, orient="vertical").pack(side="left", fill="y", padx=7)
        ttk.Button(action_bar, text="Batch selected", command=self.batch_selected_rtu_reads).pack(side="left", padx=3)
        ttk.Button(action_bar, text="Auto-batch all", command=self.auto_batch_rtu_reads).pack(side="left", padx=3)

    def _build_tcp_clients_tab(self):
        super()._build_tcp_clients_tab()
        self.tcp_client_requests_tree.configure(selectmode="extended")
        self.tcp_client_requests_tree.bind("<Double-1>", self._double_click_tcp_request)
        action_bar = self.tcp_request_actions
        ttk.Separator(action_bar, orient="vertical").pack(side="left", fill="y", padx=7)
        ttk.Button(action_bar, text="Create mapping(s)", command=self.create_tcp_client_tcp_mappings).pack(side="left", padx=3)
        ttk.Button(action_bar, text="Create write request(s)", command=self.create_tcp_scada_write_target).pack(side="left", padx=3)
        ttk.Separator(action_bar, orient="vertical").pack(side="left", fill="y", padx=7)
        ttk.Button(action_bar, text="Batch selected", command=self.batch_selected_tcp_reads).pack(side="left", padx=3)
        ttk.Button(action_bar, text="Auto-batch all", command=self.auto_batch_tcp_reads).pack(side="left", padx=3)

    def _build_mappings_tab(self):
        super()._build_mappings_tab()
        self.mappings_tree.configure(selectmode="extended")
        self.mappings_tree.bind("<Double-1>", self._double_click_mapping)

    @staticmethod
    def _clicked_row(tree, event):
        return tree.identify_row(event.y)

    def _double_click_rtu_request(self, event):
        iid = self._clicked_row(self.requests_tree, event)
        if iid and str(iid).isdigit():
            self.requests_tree.selection_set(iid); self.edit_request()
        elif iid:
            self.requests_tree.item(iid, open=not self.requests_tree.item(iid, "open"))
        return "break"

    def _double_click_tcp_request(self, event):
        iid = self._clicked_row(self.tcp_client_requests_tree, event)
        if iid and str(iid).isdigit():
            self.tcp_client_requests_tree.selection_set(iid); self.edit_tcp_client_request()
        elif iid:
            self.tcp_client_requests_tree.item(iid, open=not self.tcp_client_requests_tree.item(iid, "open"))
        return "break"

    def _double_click_mapping(self, event):
        iid = self._clicked_row(self.mappings_tree, event)
        if not iid: return "break"
        if iid.startswith("mapping::"):
            self.mappings_tree.selection_set(iid); self.edit_mapping()
        else:
            self.mappings_tree.item(iid, open=not self.mappings_tree.item(iid, "open"))
        return "break"

    def delete_request(self):
        device_index = self.selected_device_index(); indices = selected_numeric_indices(self.requests_tree.selection())
        if device_index is None or not indices: return
        source = self.project.devices[device_index]
        names = [source.requests[i].name for i in indices if 0 <= i < len(source.requests)]
        blocked = [name for name in names if deployed_mappings_for_request(self.project, device_name=source.name, request_name=name)]
        if blocked:
            messagebox.showerror("Requests in use", "Delete the TCP Server mappings for these requests first:\n\n" + "\n".join(blocked), parent=self); return
        if len(indices) > 1 and not messagebox.askyesno("Delete requests", f"Delete {len(indices)} selected RTU requests?", parent=self): return
        remove_symbol_aliases_for_requests(self.project, device_name=source.name, request_names=set(names))
        for index in indices:
            if 0 <= index < len(source.requests): del source.requests[index]
        self.mark_dirty(); self.refresh_requests()

    def delete_tcp_client_request(self):
        device_index = self.selected_tcp_client_index(); indices = selected_numeric_indices(self.tcp_client_requests_tree.selection())
        if device_index is None or not indices: return
        source = self.project.tcp_clients[device_index]
        names = [source.requests[i].name for i in indices if 0 <= i < len(source.requests)]
        blocked = [name for name in names if deployed_mappings_for_request(self.project, device_name=source.name, request_name=name)]
        if blocked:
            messagebox.showerror("Requests in use", "Delete the TCP Server mappings for these requests first:\n\n" + "\n".join(blocked), parent=self); return
        if len(indices) > 1 and not messagebox.askyesno("Delete requests", f"Delete {len(indices)} selected TCP requests?", parent=self): return
        remove_symbol_aliases_for_requests(self.project, device_name=source.name, request_names=set(names))
        for index in indices:
            if 0 <= index < len(source.requests): del source.requests[index]
        self.mark_dirty(); self.refresh_tcp_client_requests()

    def delete_mapping(self):
        indices = selected_mapping_indices(self.mappings_tree.selection())
        if not indices:
            messagebox.showinfo("TCP mapping", "Expand a source device and select one or more mappings to delete.", parent=self); return
        if len(indices) > 1 and not messagebox.askyesno("Delete mappings", f"Delete {len(indices)} selected TCP Server mappings?", parent=self): return
        remove_server_mappings(self.project, indices)
        self.mark_dirty(); self.refresh_mappings()

    def _create_selected_tcp_mappings(self, *, device_name: str, request_names: list[str]):
        if not request_names: return
        result = create_tcp_mappings_from_requests(self.project, device_name=device_name, request_names=request_names, start_register=1025)
        if result.created:
            self.mark_dirty(); self.refresh_all(); self.status.set(f"Created {len(result.created)} TCP Server mapping(s) from existing requests")
        lines = []
        if result.created:
            lines.append(f"Created {len(result.created)} TCP Server mapping(s):")
            lines.extend(f"{m.name} -> {m.register_type}:{m.register} ({m.data_type}, count {m.count})" for m in result.created)
        if result.skipped:
            if lines: lines.append("")
            lines.append(f"Skipped {len(result.skipped)}:"); lines.extend(result.skipped)
        messagebox.showinfo("TCP Server mappings", "\n".join(lines) if lines else "No TCP Server mappings were created.", parent=self)

    def create_rtu_tcp_mappings(self):
        device_index = self.selected_device_index(); indices = sorted(selected_numeric_indices(self.requests_tree.selection()))
        if device_index is None or not indices:
            messagebox.showerror("TCP Server mappings", "Select one or more RTU requests first.", parent=self); return
        device = self.project.devices[device_index]
        self._create_selected_tcp_mappings(device_name=device.name, request_names=[device.requests[i].name for i in indices if 0 <= i < len(device.requests)])

    def create_tcp_client_tcp_mappings(self):
        device_index = self.selected_tcp_client_index(); indices = sorted(selected_numeric_indices(self.tcp_client_requests_tree.selection()))
        if device_index is None or not indices:
            messagebox.showerror("TCP Server mappings", "Select one or more TCP client requests first.", parent=self); return
        device = self.project.tcp_clients[device_index]
        self._create_selected_tcp_mappings(device_name=device.name, request_names=[device.requests[i].name for i in indices if 0 <= i < len(device.requests)])

    def _batch_existing_reads(self, *, device_name: str, request_names: list[str]):
        plan = build_existing_batch_plan(
            self.project, device_name=device_name, request_names=request_names, mapping_start=1025
        )
        if not plan.batch_requests:
            detail = "\n".join(plan.skipped) or "No eligible individual read requests were found."
            messagebox.showinfo("Batch selected requests", detail, parent=self)
            return
        blocks = "\n".join(
            f"• {request.name}: FC{int(request.function):02d} source {request.register}.."
            f"{request.register + request.count - 1} -> {mapping.register_type} "
            f"{mapping.register}..{mapping.register + mapping.count - 1}"
            for request, mapping in zip(plan.batch_requests, plan.block_mappings)
        )
        skipped = ""
        if plan.skipped:
            skipped = "\n\nSkipped:\n" + "\n".join(f"• {line}" for line in plan.skipped)
        if not messagebox.askyesno(
            "Batch selected requests",
            f"Replace {plan.ready_count} individual cyclic read request(s) with "
            f"{len(plan.batch_requests)} physical batch request(s)?\n\n"
            f"The {plan.ready_count} original names remain as atvise symbol aliases.\n\n"
            f"New physical blocks:\n{blocks}{skipped}\n\nApply this batching plan?",
            parent=self,
        ):
            return
        count = apply_existing_batch_plan(self.project, plan)
        self.mark_dirty()
        self.refresh_all()
        self.status.set(
            f"Batched {count} individual read(s) into {len(plan.batch_requests)} physical request(s); symbol names preserved"
        )

    def batch_selected_rtu_reads(self):
        device_index = self.selected_device_index()
        indices = sorted(selected_numeric_indices(self.requests_tree.selection()))
        if device_index is None or not indices:
            messagebox.showerror("Batch selected requests", "Select one or more RTU requests first.", parent=self); return
        device = self.project.devices[device_index]
        self._batch_existing_reads(
            device_name=device.name,
            request_names=[device.requests[index].name for index in indices if 0 <= index < len(device.requests)],
        )

    def auto_batch_rtu_reads(self):
        device_index = self.selected_device_index()
        if device_index is None:
            messagebox.showerror("Batch selected requests", "Select an RTU source device first.", parent=self); return
        device = self.project.devices[device_index]
        self._batch_existing_reads(device_name=device.name, request_names=[request.name for request in device.requests])

    def batch_selected_tcp_reads(self):
        device_index = self.selected_tcp_client_index()
        indices = sorted(selected_numeric_indices(self.tcp_client_requests_tree.selection()))
        if device_index is None or not indices:
            messagebox.showerror("Batch selected requests", "Select one or more TCP requests first.", parent=self); return
        device = self.project.tcp_clients[device_index]
        self._batch_existing_reads(
            device_name=device.name,
            request_names=[device.requests[index].name for index in indices if 0 <= index < len(device.requests)],
        )

    def auto_batch_tcp_reads(self):
        device_index = self.selected_tcp_client_index()
        if device_index is None:
            messagebox.showerror("Batch selected requests", "Select a Modbus TCP source device first.", parent=self); return
        device = self.project.tcp_clients[device_index]
        self._batch_existing_reads(device_name=device.name, request_names=[request.name for request in device.requests])

    def _create_selected_write_requests(self, *, device_name: str, request_names: list[str]):
        if not request_names: return
        source = next(d for d in (*self.project.devices, *self.project.tcp_clients) if d.name == device_name)
        blocks = []
        for request in source.requests:
            if request.name not in request_names:
                continue
            try:
                function, count = manual_write_companion_details(request)
            except ValueError:
                continue
            if count > 1:
                blocks.append(f"{request.name}: FC{int(function):02d}, source {request.register}–{request.register + count - 1} ({count} values)")
        if blocks and not messagebox.askyesno(
            "Create whole-block write requests",
            "Create disabled write requests for these complete source ranges?\n\n"
            + "\n".join(blocks)
            + "\n\nEvery address in each block must support writing. The requests stay disabled; no live writes are sent.",
            parent=self,
        ):
            return
        created = []; failed = []
        for request_name in request_names:
            try:
                created.append(create_write_request_companion(self.project, device_name=device_name, read_request_name=request_name))
            except Exception as exc:
                failed.append(f"{request_name}: {exc}")
        if created:
            self.mark_dirty(); self.refresh_all(); self.status.set(f"Created {len(created)} write request(s); TCP mappings unchanged")
        text = ""
        if created:
            text += f"Created {len(created)} write request(s):\n" + "\n".join(f"{r.name} (FC{int(r.function):02d}, count {r.count}, disabled)" for r in created)
            text += "\n\nNo TCP Server mappings were created. Use the TCP mapping button separately if needed."
        if failed:
            if text: text += "\n\n"
            text += f"Skipped/failed {len(failed)}:\n" + "\n".join(failed)
        messagebox.showinfo("Write requests", text or "No write requests created.", parent=self)

    def create_rtu_scada_write_target(self):
        device_index = self.selected_device_index(); indices = sorted(selected_numeric_indices(self.requests_tree.selection()))
        if device_index is None or not indices:
            messagebox.showerror("Write request", "Select one or more RTU FC03/FC01 read requests first.", parent=self); return
        device = self.project.devices[device_index]
        self._create_selected_write_requests(device_name=device.name, request_names=[device.requests[i].name for i in indices if 0 <= i < len(device.requests)])

    def create_tcp_scada_write_target(self):
        device_index = self.selected_tcp_client_index(); indices = sorted(selected_numeric_indices(self.tcp_client_requests_tree.selection()))
        if device_index is None or not indices:
            messagebox.showerror("Write request", "Select one or more TCP FC03/FC01 read requests first.", parent=self); return
        device = self.project.tcp_clients[device_index]
        self._create_selected_write_requests(device_name=device.name, request_names=[device.requests[i].name for i in indices if 0 <= i < len(device.requests)])


def main() -> None:
    UsableCarelProjectEditor().mainloop()


if __name__ == "__main__":
    main()
