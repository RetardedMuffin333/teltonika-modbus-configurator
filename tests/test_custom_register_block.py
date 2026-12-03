from dataclasses import replace

import pytest
import yaml

from teltonika_modbus_configurator.loader import load_project
from teltonika_modbus_configurator.models import Project, TcpServerSettings, ServerMapping
from teltonika_modbus_configurator.register_allocator import first_free_register_range, next_free_register
from teltonika_modbus_configurator.uci_generator import generate_uci
from teltonika_modbus_configurator.uci_parser import import_project, parse_uci
from teltonika_modbus_configurator.validator import validate_project
from teltonika_modbus_configurator.yaml_writer import dump_project


SERVER = """config modbus 'modbus'
 option keepconn '1'
 option port '502'
 option device_id '1'
 option enabled '1'
 option clientregs '1'
 option regfile '/tmp/icounter_modbus'
 option regfilesize '10'
 option regfilestart '1025'
 option broadcasts '0'
 option timeout '0'

config tag 'opaque'
 option tag_source 'other_source'
 option vendor_option 'preserve_me'
"""


def options(text):
    return next(s.options for s in parse_uci(text) if s.section_type == 'modbus')


def test_live_round_trip_is_lossless_and_yaml_persists(tmp_path):
    project = import_project('', SERVER)
    assert project.tcp_server.custom_enabled
    assert project.tcp_server.custom_file == '/tmp/icounter_modbus'
    assert project.tcp_server.custom_count == 10
    assert generate_uci(project).modbus_server == SERVER
    path = tmp_path / 'project.yaml'
    path.write_text(dump_project(project))
    loaded = load_project(path)
    assert loaded.tcp_server == project.tcp_server
    assert generate_uci(loaded).modbus_server == SERVER


def test_edit_and_disable_preserve_other_server_options_and_tags():
    project = import_project('', SERVER)
    project.tcp_server.custom_start = 1100
    project.tcp_server.custom_count = 20
    project.tcp_server.custom_file = '/tmp/new_counter'
    generated = generate_uci(project).modbus_server
    assert options(generated)['regfilestart'] == '1100'
    assert options(generated)['regfilesize'] == '20'
    assert options(generated)['regfile'] == '/tmp/new_counter'
    assert options(generated)['broadcasts'] == '0'
    assert generated[generated.index("config tag"):].strip() == SERVER[SERVER.index("config tag"):].strip()
    project.tcp_server.custom_enabled = False
    assert options(generate_uci(project).modbus_server)['clientregs'] == '0'


@pytest.mark.parametrize('enabled', [True, False])
def test_old_yaml_recovers_custom_block_from_source(tmp_path, enabled):
    project = import_project('', SERVER.replace("clientregs '1'", f"clientregs '{int(enabled)}'"))
    data = yaml.safe_load(dump_project(project))
    for key in list(data['tcp_server']):
        if key.startswith('custom_'):
            del data['tcp_server'][key]
    path = tmp_path / 'legacy.yaml'
    path.write_text(yaml.safe_dump(data))
    loaded = load_project(path)
    assert loaded.tcp_server.custom_enabled is enabled
    assert loaded.tcp_server.custom_file == '/tmp/icounter_modbus'
    loaded.tcp_server.port = 1502
    assert options(generate_uci(loaded).modbus_server)['clientregs'] == str(int(enabled))


def test_new_project_generates_custom_block_and_default_remains_disabled():
    project = Project(tcp_server=TcpServerSettings(custom_enabled=True, custom_file='/tmp/icounter_modbus', custom_count=10))
    regenerated = import_project('', generate_uci(project).modbus_server)
    assert regenerated.tcp_server == project.tcp_server
    assert options(generate_uci(Project()).modbus_server)['clientregs'] == '0'


@pytest.mark.parametrize('changes', [
    {'custom_file': 'relative'}, {'custom_file': ''}, {'custom_file': '/tmp/bad\npath'},
    {'custom_start': 1024}, {'custom_count': 0}, {'custom_count': 64513},
    {'custom_start': 65536, 'custom_count': 2},
])
def test_invalid_custom_block_prevents_generation(changes):
    server = replace(TcpServerSettings(custom_enabled=True), **changes)
    with pytest.raises(ValueError, match='Custom register block'):
        generate_uci(Project(tcp_server=server))


def test_collision_accounts_for_32bit_width_but_not_disabled_or_alias():
    project = import_project('', SERVER)
    mapping = ServerMapping('CounterOverlap', 'unknown', 'unknown', 1024, 'holding_register', data_type='uint32')
    project.mappings = [mapping]
    assert any('Custom register block overlaps' in m.message for m in validate_project(project))
    mapping.enabled = False
    assert not any('Custom register block overlaps' in m.message for m in validate_project(project))
    mapping.enabled = True
    mapping.deploy = False
    assert not any('Custom register block overlaps' in m.message for m in validate_project(project))


def test_allocator_reserves_enabled_custom_block_only_in_holding_area():
    project = import_project('', SERVER)
    assert first_free_register_range(project, register_type='holding_register', width=2) == 1035
    assert next_free_register(project, register_type='holding_register', default=1025) == 1035
    assert first_free_register_range(project, register_type='input_register', width=2) == 1025
    project.tcp_server.custom_enabled = False
    assert first_free_register_range(project, register_type='holding_register') == 1025
