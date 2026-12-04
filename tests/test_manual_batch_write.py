from copy import deepcopy

import pytest

from teltonika_modbus_configurator.atvise_symbols import export_atvise_symbols
from teltonika_modbus_configurator.loader import load_project
from teltonika_modbus_configurator.models import Device, FunctionCode, Project, Request, SerialConnection, ServerMapping, TcpClientDevice
from teltonika_modbus_configurator.request_mapping import create_tcp_mappings_from_requests
from teltonika_modbus_configurator.scada_write import create_write_request_companion
from teltonika_modbus_configurator.uci_generator import generate_uci
from teltonika_modbus_configurator.uci_parser import parse_uci
from teltonika_modbus_configurator.validator import validate_project
from teltonika_modbus_configurator.yaml_writer import dump_project


def project_for_batch(transport='tcp', coils=False, count=4):
    read = Request('Batch_DA_10_13' if coils else 'Batch_HR_10_13',
                   FunctionCode.READ_COILS if coils else FunctionCode.READ_HOLDING_REGISTERS,
                   10, count=count, data_type='bool' if coils else 'uint16',
                   byte_order='none' if coils else 'high_byte_first')
    if transport == 'tcp':
        source = TcpClientDevice('PLC', host='192.0.2.1', requests=[read])
        project = Project(tcp_clients=[source])
    else:
        source = Device('PLC', 1, 'Bus', requests=[read])
        project = Project(connections=[SerialConnection('Bus')], devices=[source])
    return project, source, read


@pytest.mark.parametrize('transport', ['rtu', 'tcp'])
@pytest.mark.parametrize('coils', [False, True])
def test_create_full_batch_then_mapping(transport, coils):
    project, source, read = project_for_batch(transport, coils)
    write = create_write_request_companion(project, device_name='PLC', read_request_name=read.name)
    assert write.function == (FunctionCode.WRITE_MULTIPLE_COILS if coils else FunctionCode.WRITE_MULTIPLE_HOLDING_REGISTERS)
    assert write.register == 10
    assert write.count == 4
    assert write.values == '0 0 0 0'
    assert write.data_type == read.data_type
    assert write.byte_order == read.byte_order
    assert not write.enabled
    assert not project.mappings
    result = create_tcp_mappings_from_requests(project, device_name='PLC', request_names=[write.name])
    assert not result.skipped
    assert result.created[0].count == 4
    assert result.created[0].register == 20000
    assert result.created[0].permissions == 'w'
    assert not [m for m in validate_project(project) if m.level == 'error']
    generated = generate_uci(project)
    sections = [s for s in parse_uci(generated.modbus_client) if s.section_type.startswith('request_')]
    write_section = next(s for s in sections if s.options.get('name') == write.name)
    assert write_section.options['enabled'] == '0'
    assert write_section.options['function'] == ('15' if coils else '16')
    assert write_section.options['reg_count'] == '0 0 0 0'


@pytest.mark.parametrize('transport', ['rtu', 'tcp'])
def test_mapping_preserves_mixed_batch_symbols_and_round_trips(tmp_path, transport):
    project, source, read = project_for_batch(transport)
    project.mappings = [
        ServerMapping(read.name, 'PLC', read.name, 1025, 'holding_register', data_type='uint16', count=4, export_symbol=False),
        ServerMapping('Signed', 'PLC', read.name, 1025, 'holding_register', data_type='uint16', count=2, symbol_data_type='int32', deploy=False),
        ServerMapping('Unsigned', 'PLC', read.name, 1027, 'holding_register', data_type='uint16', count=2, source_offset=2, symbol_data_type='uint32', deploy=False),
    ]
    original_mappings = deepcopy(project.mappings)
    write = create_write_request_companion(project, device_name='PLC', read_request_name=read.name)
    result = create_tcp_mappings_from_requests(project, device_name='PLC', request_names=[write.name])
    assert len(result.created) == 1
    assert not result.created[0].export_symbol
    assert project.mappings[:3] == original_mappings
    aliases = [m for m in project.mappings if m.request == write.name and not m.deploy]
    assert [(m.name, m.register, m.source_offset, m.symbol_data_type) for m in aliases] == [
        ('Signed_w', 20000, 0, 'int32'), ('Unsigned_w', 20002, 2, 'uint32')]
    assert all(m.permissions == 'w' for m in aliases)
    symbols = export_atvise_symbols(project)
    assert '[PLC_w]' in symbols
    assert 'sym-Signed_w=HRD20000,' in symbols
    assert 'sym-Unsigned_w=HRDW20002,' in symbols
    assert generate_uci(project).modbus_server.count('config tag ') == 2
    path = tmp_path / 'project.yaml'
    path.write_text(dump_project(project))
    assert export_atvise_symbols(load_project(path)) == symbols
    before = len(project.mappings)
    result = create_tcp_mappings_from_requests(project, device_name='PLC', request_names=[write.name])
    assert not result.created
    assert len(project.mappings) == before


def test_batch_mapping_name_conflict_leaves_no_partial_mapping():
    project, source, read = project_for_batch()
    project.mappings = [
        ServerMapping('X', 'PLC', read.name, 1025, 'holding_register', deploy=False),
        ServerMapping('X_w', 'PLC', 'Other', 20000, 'holding_register'),
    ]
    write = create_write_request_companion(project, device_name='PLC', read_request_name=read.name)
    before = deepcopy(project.mappings)
    result = create_tcp_mappings_from_requests(project, device_name='PLC', request_names=[write.name])
    assert not result.created
    assert 'already exists' in result.skipped[0]
    assert project.mappings == before


@pytest.mark.parametrize('function,dtype,count', [
    (FunctionCode.READ_INPUT_REGISTERS, 'uint16', 4),
    (FunctionCode.READ_DISCRETE_INPUTS, 'bool', 4),
    (FunctionCode.READ_HOLDING_REGISTERS, 'uint16', 101),
    (FunctionCode.READ_COILS, 'bool', 1001),
    (FunctionCode.READ_HOLDING_REGISTERS, 'float32', 3),
])
def test_unsupported_read_blocks_do_not_mutate(function, dtype, count):
    project, source, read = project_for_batch()
    read.function, read.data_type, read.count = function, dtype, count
    before = deepcopy(source.requests)
    with pytest.raises(ValueError):
        create_write_request_companion(project, device_name='PLC', read_request_name=read.name)
    assert source.requests == before
    assert not project.mappings


def test_duplicate_write_request_does_not_mutate():
    project, source, read = project_for_batch()
    create_write_request_companion(project, device_name='PLC', read_request_name=read.name)
    with pytest.raises(ValueError, match='already exists'):
        create_write_request_companion(project, device_name='PLC', read_request_name=read.name)
    assert len(source.requests) == 2


@pytest.mark.parametrize('coils', [False, True])
def test_single_register_batch_keeps_symbol_alias(coils):
    project, source, read = project_for_batch(coils=coils, count=1)
    area = 'coil' if coils else 'holding_register'
    project.mappings = [ServerMapping('OneValue', 'PLC', read.name, 1025, area,
                                     data_type=read.data_type, deploy=False)]
    write = create_write_request_companion(project, device_name='PLC', read_request_name=read.name)
    assert int(write.function) == (5 if coils else 6)
    result = create_tcp_mappings_from_requests(project, device_name='PLC', request_names=[write.name])
    assert not result.skipped
    assert not result.created[0].export_symbol
    assert f"sym-OneValue_w={'DA' if coils else 'HR'}20000," in export_atvise_symbols(project)


@pytest.mark.parametrize('transport', ['rtu', 'tcp'])
@pytest.mark.parametrize('dtype', ['int32', 'uint32', 'float32'])
@pytest.mark.parametrize('order', ['1234', '2143', '3412', '4321'])
def test_typed_14_register_batch_creates_seven_write_values(tmp_path, transport, dtype, order):
    project, source, read = project_for_batch(transport, count=14)
    read.name = 'Status_Power_Batch'
    read.register = 50537
    read.data_type = dtype
    read.byte_order = order
    write = create_write_request_companion(project, device_name='PLC', read_request_name=read.name)
    assert write.function == FunctionCode.WRITE_MULTIPLE_HOLDING_REGISTERS
    assert write.count == 7
    assert write.values.split() == ['0'] * 7
    assert write.register == 50537
    assert write.data_type == dtype
    assert write.byte_order == order
    assert not write.enabled
    result = create_tcp_mappings_from_requests(project, device_name='PLC', request_names=[write.name])
    assert not result.skipped
    assert result.created[0].count == 7
    assert result.created[0].data_type == dtype
    generated = generate_uci(project)
    section = next(s for s in parse_uci(generated.modbus_client) if s.options.get('name') == write.name)
    assert section.options['reg_count'] == '0 0 0 0 0 0 0'
    assert section.options['function'] == '16'
    assert section.options['first_reg'] == '50537'
    assert section.options['enabled'] == '0'
    path = tmp_path / 'project.yaml'
    path.write_text(dump_project(project))
    assert generate_uci(load_project(path)) == generated


@pytest.mark.parametrize('count,register', [(3, 10), (102, 10), (4, 65534)])
def test_invalid_typed_block_does_not_create_partial_request(count, register):
    project, source, read = project_for_batch(count=count)
    read.data_type, read.byte_order, read.register = 'int32', '1234', register
    before = deepcopy(source.requests)
    with pytest.raises(ValueError):
        create_write_request_companion(project, device_name='PLC', read_request_name=read.name)
    assert source.requests == before
