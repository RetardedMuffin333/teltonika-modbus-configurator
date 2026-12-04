from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from teltonika_modbus_configurator.gui import ProjectEditor
from teltonika_modbus_configurator.gui_extended import ExtendedProjectEditor
from teltonika_modbus_configurator.gui_bulk import BulkGeneratorWindow
from teltonika_modbus_configurator.gui_selection import enable_multiselect, restore_selection, single_numeric_index
from teltonika_modbus_configurator.models import Device, Project, SerialConnection, ServerMapping, TcpClientDevice
from teltonika_modbus_configurator.bulk import BulkMappingSpec


class Tree:
    def __init__(self, selection=(), children=None):
        self.selected = tuple(selection)
        self.children = children or {'': ('0', '1', '2', '3')}
        self.bindings = {}

    def selection(self):
        return self.selected

    def selection_set(self, items):
        self.selected = tuple(items)

    def selection_remove(self, items):
        self.selected = tuple(i for i in self.selected if i not in items)

    def get_children(self, parent=''):
        return self.children.get(parent, ())

    def exists(self, iid):
        return any(iid in values for values in self.children.values())

    def configure(self, **kw):
        self.config = kw

    def bind(self, event, callback):
        self.bindings[event] = callback


def editor(project, tree, attr):
    obj = SimpleNamespace(project=project, mark_dirty=Mock(), refresh_all=Mock())
    setattr(obj, attr, tree)
    return obj


@pytest.mark.parametrize('tcp', [False, True])
@pytest.mark.parametrize('confirm', [False, True])
def test_multidelete_devices_keeps_indices_and_cleans_only_selected_aliases(monkeypatch, tcp, confirm):
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *a, **k: confirm)
    devices = [TcpClientDevice(f'D{i}') if tcp else Device(f'D{i}', i+1, 'Bus') for i in range(4)]
    project = Project(tcp_clients=devices if tcp else [], devices=[] if tcp else devices,
                      mappings=[ServerMapping(f'A{i}', f'D{i}', 'R', 1025+i, 'holding_register', deploy=False) for i in range(4)])
    obj = editor(project, Tree(('0', '2')), 'tcp_clients_tree' if tcp else 'devices_tree')
    method = ExtendedProjectEditor.delete_tcp_client if tcp else ProjectEditor.delete_device
    method(obj)
    assert [d.name for d in devices] == (['D1', 'D3'] if confirm else ['D0', 'D1', 'D2', 'D3'])
    assert [m.device for m in project.mappings] == (['D1', 'D3'] if confirm else ['D0', 'D1', 'D2', 'D3'])
    assert obj.mark_dirty.call_count == int(confirm)
    assert obj.refresh_all.call_count == int(confirm)


@pytest.mark.parametrize('tcp', [False, True])
def test_mapped_device_blocks_entire_delete_selection(monkeypatch, tcp):
    error = Mock()
    confirm = Mock()
    monkeypatch.setattr('tkinter.messagebox.showerror', error)
    monkeypatch.setattr('tkinter.messagebox.askyesno', confirm)
    devices = [TcpClientDevice(f'D{i}') if tcp else Device(f'D{i}', i+1, 'Bus') for i in range(3)]
    project = Project(tcp_clients=devices if tcp else [], devices=[] if tcp else devices,
                      mappings=[ServerMapping('M', 'D2', 'R', 1025, 'holding_register')])
    obj = editor(project, Tree(('0', '2')), 'tcp_clients_tree' if tcp else 'devices_tree')
    (ExtendedProjectEditor.delete_tcp_client if tcp else ProjectEditor.delete_device)(obj)
    assert len(devices) == 3
    error.assert_called_once()
    confirm.assert_not_called()
    obj.mark_dirty.assert_not_called()


@pytest.mark.parametrize('in_use', [False, True])
def test_connection_multidelete_is_atomic(monkeypatch, in_use):
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *a, **k: True)
    monkeypatch.setattr('tkinter.messagebox.showerror', Mock())
    project = Project(connections=[SerialConnection(f'B{i}') for i in range(3)],
                      devices=[Device('D', 1, 'B2')] if in_use else [])
    obj = editor(project, Tree(('0', '2')), 'connections_tree')
    ProjectEditor.delete_connection(obj)
    assert [c.name for c in project.connections] == (['B0', 'B1', 'B2'] if in_use else ['B1'])


def test_bulk_multidelete_cleans_block_aliases(monkeypatch):
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *a, **k: True)
    obj = SimpleNamespace(map_tree=Tree(('0', '3')), _refresh_tables=Mock(), mappings=[
        BulkMappingSpec('Block', 'R', 'holding_register', 1025),
        BulkMappingSpec('Alias', 'R', 'holding_register', 1025, deploy=False),
        BulkMappingSpec('Keep', 'K', 'holding_register', 1100),
        BulkMappingSpec('Other', 'O', 'holding_register', 1200),
    ])
    BulkGeneratorWindow.delete_mapping(obj)
    assert [m.name_pattern for m in obj.mappings] == ['Keep']


def test_bulk_request_delete_never_partially_deletes_referenced_selection(monkeypatch):
    monkeypatch.setattr('tkinter.messagebox.showerror', Mock())
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *a, **k: True)
    obj = SimpleNamespace(req_tree=Tree(('0', '2')), _refresh_tables=Mock(),
                          requests=[SimpleNamespace(name=f'R{i}') for i in range(3)],
                          mappings=[SimpleNamespace(request='R2')])
    BulkGeneratorWindow.delete_request(obj)
    assert len(obj.requests) == 3
    obj.mappings.clear()
    BulkGeneratorWindow.delete_request(obj)
    assert [r.name for r in obj.requests] == ['R1']


def test_ctrl_a_selects_nested_rows_and_single_item_context_is_unambiguous():
    tree = Tree(children={'': ('group',), 'group': ('0', '2'), '0': ('alias',)})
    enable_multiselect(tree)
    assert tree.config == {'selectmode': 'extended'}
    assert tree.bindings['<Control-a>'](None) == 'break'
    assert tree.selection() == ('group', '0', 'alias', '2')
    assert single_numeric_index(('0', '2')) is None
    assert single_numeric_index(('0',)) == 0
    restore_selection(tree, ('0', '2', 'removed'))
    assert tree.selection() == ('0', '2')


@pytest.mark.parametrize('tcp', [False, True])
def test_multiple_selected_devices_have_no_implicit_first_device(tcp):
    obj = SimpleNamespace()
    setattr(obj, 'tcp_clients_tree' if tcp else 'devices_tree', Tree(('0', '2')))
    method = ExtendedProjectEditor.selected_tcp_client_index if tcp else ProjectEditor.selected_device_index
    assert method(obj) is None
