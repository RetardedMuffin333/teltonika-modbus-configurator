import pytest
from teltonika_modbus_configurator.models import Device, FunctionCode, Project, SerialConnection, TcpClientDevice
from teltonika_modbus_configurator.symbol_import import (
    SymbolRow,
    apply_symbol_import_plan,
    build_symbol_import_plan,
    load_symbol_file,
)
from teltonika_modbus_configurator.atvise_symbols import export_atvise_symbols
from teltonika_modbus_configurator.uci_generator import generate_uci


def test_load_symbol_file_parses_real_syntax(tmp_path):
    path = tmp_path / "Conn.Symbol"
    path.write_text(
        "[]\n"
        "sym-Temperature=IRR97,\n"
        "sym-Mode=HR3,\n"
        "sym-Alarm=DI51,\n"
        "sym-Enable=DA12,\n"
        "sym-Scheduler_Day=HRD84,\n",
        encoding="utf-8",
    )
    preview = load_symbol_file(path)
    assert [(r.name, r.symbol_type, r.register) for r in preview.rows] == [
        ("Temperature", "IRR", 97),
        ("Mode", "HR", 3),
        ("Alarm", "DI", 51),
        ("Enable", "DA", 12),
        ("Scheduler_Day", "HRD", 84),
    ]
    assert preview.ignored_lines == 0


def test_symbol_plan_maps_known_types_including_verified_hrd_dint():
    project = Project(tcp_clients=[TcpClientDevice(name="PLC", host="10.0.0.2")])
    from teltonika_modbus_configurator.symbol_import import SymbolRow
    rows = [
        SymbolRow(1, "Temperature", "IRR", 97),
        SymbolRow(2, "Mode", "HR", 3),
        SymbolRow(3, "Scheduler_Day", "HRD", 84),
    ]
    plan = build_symbol_import_plan(project, rows, device_name="PLC", mapping_start=1025)
    assert plan[0].request.register == 97
    assert plan[0].request.data_type == "float32"
    assert plan[0].mapping.register_type == "input_register"
    assert plan[0].mapping.register == 1025
    assert plan[1].request.data_type == "int16"
    assert plan[1].mapping.register_type == "holding_register"
    assert plan[1].mapping.register == 1025

    hrd = plan[2]
    assert hrd.request is not None
    assert hrd.mapping is not None
    assert hrd.request.register == 84
    assert hrd.request.data_type == "int32"
    assert hrd.request.byte_order == "1234"
    assert hrd.request.count == 2
    assert hrd.mapping.register_type == "holding_register"
    assert hrd.mapping.data_type == "int32"
    assert hrd.mapping.count == 1
    # HR at 1025 consumes one register, HRD then consumes 1026-1027.
    assert hrd.mapping.register == 1026


def test_symbol_import_supports_rtu_target_and_offset():
    project = Project(
        connections=[SerialConnection(name="RS485")],
        devices=[Device(name="Thermostat", slave_id=1, connection="RS485")],
    )
    from teltonika_modbus_configurator.symbol_import import SymbolRow
    rows = [SymbolRow(1, "RoomTemp", "IR", 4)]
    plan = build_symbol_import_plan(project, rows, device_name="Thermostat", source_address_offset=1)
    assert plan[0].request.register == 5
    assert apply_symbol_import_plan(project, plan, device_name="Thermostat") == 1
    assert project.devices[0].requests[0].name == "RoomTemp"
    assert project.mappings[0].device == "Thermostat"


def test_selected_float_rows_are_repacked_without_gaps():
    project = Project(tcp_clients=[TcpClientDevice(name="PLC", host="10.0.0.2")])
    from teltonika_modbus_configurator.symbol_import import SymbolRow
    rows = [
        SymbolRow(1, "A", "HRR", 10),
        SymbolRow(2, "B", "HRR", 20),
        SymbolRow(3, "C", "HRR", 30),
    ]
    plan = build_symbol_import_plan(project, rows, device_name="PLC", mapping_start=1100)
    assert apply_symbol_import_plan(project, [plan[0], plan[2]], device_name="PLC", mapping_start=1100) == 2
    assert [m.register for m in project.mappings] == [1100, 1102]


def test_selected_hrd_rows_are_repacked_as_two_register_values():
    project = Project(tcp_clients=[TcpClientDevice(name="PLC", host="10.0.0.2")])
    from teltonika_modbus_configurator.symbol_import import SymbolRow
    rows = [
        SymbolRow(1, "Day", "HRD", 47),
        SymbolRow(2, "CopyToDay", "HRD", 50),
    ]
    plan = build_symbol_import_plan(project, rows, device_name="PLC", mapping_start=1200)
    assert [item.request.count for item in plan] == [2, 2]
    assert [item.mapping.register for item in plan] == [1200, 1202]


def test_symbol_import_can_use_same_physical_batch_model_as_register_tables():
    project = Project(tcp_clients=[TcpClientDevice(name="PLC", host="10.0.0.2")])
    from teltonika_modbus_configurator.symbol_import import SymbolRow
    rows = [
        SymbolRow(1, "Temperature", "HRR", 10),
        SymbolRow(2, "Mode", "HR", 12),
        SymbolRow(3, "Scheduler_Day", "HRD", 20),
    ]
    plan = build_symbol_import_plan(project, rows, device_name="PLC", mapping_start=1025)

    assert apply_symbol_import_plan(
        project, plan, device_name="PLC", mapping_start=1025, batch_reads=True
    ) == 3

    assert [(r.name, r.register, r.count, r.data_type) for r in project.tcp_clients[0].requests] == [
        ("Batch_HR_10_12", 10, 3, "uint16"),
        ("Batch_HR_20_21", 20, 2, "uint16"),
    ]
    deployed = [m for m in project.mappings if m.deploy]
    aliases = {m.name: m for m in project.mappings if not m.deploy}
    assert [(m.name, m.register, m.count, m.export_symbol) for m in deployed] == [
        ("Batch_HR_10_12", 1025, 3, False),
        ("Batch_HR_20_21", 1028, 2, False),
    ]
    assert (aliases["Temperature"].register, aliases["Temperature"].source_offset) == (1025, 0)
    assert (aliases["Mode"].register, aliases["Mode"].source_offset) == (1027, 2)
    assert (aliases["Scheduler_Day"].register, aliases["Scheduler_Day"].source_offset) == (1028, 0)

    generated = generate_uci(project)
    assert generated.modbus_client.count("config request_") == 2
    assert generated.modbus_server.count("config tag ") == 2
    symbols = export_atvise_symbols(project)
    assert "sym-Temperature=HRR1025," in symbols
    assert "sym-Mode=HR1027," in symbols
    assert "sym-Scheduler_Day=HRD1028," in symbols


def test_batched_symbol_import_can_create_individual_write_companions():
    project = Project(tcp_clients=[TcpClientDevice(name="PLC", host="10.0.0.2")])
    from teltonika_modbus_configurator.symbol_import import SymbolRow
    rows = [
        SymbolRow(1, "Temperature", "HRR", 10),
        SymbolRow(2, "Mode", "HR", 12),
        SymbolRow(3, "Enable", "DA", 20),
        SymbolRow(4, "ReadOnly", "IR", 30),
    ]
    plan = build_symbol_import_plan(project, rows, device_name="PLC", mapping_start=1025)

    assert apply_symbol_import_plan(
        project,
        plan,
        device_name="PLC",
        mapping_start=1025,
        batch_reads=True,
        create_write_companions=True,
    ) == 4

    writes = {request.name: request for request in project.tcp_clients[0].requests if request.function.is_write}
    assert set(writes) == {"Temperature_w", "Mode_w", "Enable_w"}
    assert writes["Temperature_w"].function == FunctionCode.WRITE_MULTIPLE_HOLDING_REGISTERS
    assert writes["Mode_w"].function == FunctionCode.WRITE_SINGLE_HOLDING_REGISTER
    assert writes["Enable_w"].function == FunctionCode.WRITE_SINGLE_COIL
    write_mappings = {mapping.name: mapping for mapping in project.mappings if mapping.permissions == "w"}
    assert set(write_mappings) == set(writes)
    assert all(mapping.register >= 20000 for mapping in write_mappings.values())


def test_replace_symbol_inside_shared_batch_preserves_other_alias_and_replaces_write():
    project = Project(tcp_clients=[TcpClientDevice(name="PLC", host="10.0.0.2")])
    rows = [SymbolRow(1, "A", "HR", 10), SymbolRow(2, "B", "HR", 11)]
    plan = build_symbol_import_plan(project, rows, device_name="PLC")
    apply_symbol_import_plan(
        project, plan, device_name="PLC", batch_reads=True, create_write_companions=True,
    )

    changed = [SymbolRow(1, "A", "HRR", 30)]
    replacement = build_symbol_import_plan(
        project, changed, device_name="PLC", conflict_policy="replace",
    )
    assert replacement[0].status == "Ready (replace existing)"
    apply_symbol_import_plan(
        project,
        replacement,
        device_name="PLC",
        batch_reads=True,
        create_write_companions=True,
    )

    requests = project.tcp_clients[0].requests
    assert any(request.name == "Batch_HR_10_11" for request in requests)
    assert any(mapping.name == "B" and mapping.request == "Batch_HR_10_11" for mapping in project.mappings)
    assert sum(mapping.name == "A" for mapping in project.mappings) == 1
    assert sum(mapping.name == "A_w" for mapping in project.mappings) == 1
    assert sum(request.name == "A_w" for request in requests) == 1
    assert next(request for request in requests if request.name == "A_w").function == FunctionCode.WRITE_MULTIPLE_HOLDING_REGISTERS


@pytest.mark.parametrize("prefix,dtype,fc,area", [
    ("HRD", "int32", 3, "holding_register"),
    ("HRDW", "uint32", 3, "holding_register"),
    ("IRD", "int32", 4, "input_register"),
    ("IRDW", "uint32", 4, "input_register"),
])
@pytest.mark.parametrize("batched", [False, True])
def test_dword_symbol_import_export_preserves_sign(tmp_path, prefix, dtype, fc, area, batched):
    path = tmp_path / "counter.Symbol"
    path.write_text(f"[]\nsym-Counter={prefix}20,\n")
    rows = load_symbol_file(path).rows
    project = Project(tcp_clients=[TcpClientDevice(name="PLC", host="10.0.0.2")])
    plan = build_symbol_import_plan(project, rows, device_name="PLC", mapping_start=1200)
    assert plan[0].request.data_type == dtype
    assert plan[0].request.count == 2
    assert int(plan[0].request.function) == fc
    assert plan[0].mapping.register_type == area
    assert plan[0].mapping.data_type == dtype
    apply_symbol_import_plan(project, plan, device_name="PLC", mapping_start=1200,
                             batch_reads=batched, create_write_companions=True)
    symbols = export_atvise_symbols(project)
    assert f"sym-Counter={prefix}1200," in symbols
    writes = [r for r in project.tcp_clients[0].requests if r.function.is_write]
    if fc == 3:
        assert len(writes) == 1
        assert int(writes[0].function) == 16
        assert writes[0].data_type == dtype
        assert f"sym-Counter_w={prefix}20000," in symbols
    else:
        assert not writes
