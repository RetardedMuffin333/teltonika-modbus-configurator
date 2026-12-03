"""Serialize a Project into an explicit, canonical YAML representation."""

from __future__ import annotations

import yaml

from .models import Project


def _request_dict(r) -> dict:
    return {
        "name": r.name,
        "function": int(r.function),
        "register": r.register,
        "count": r.count,
        "data_type": r.data_type,
        "byte_order": r.byte_order,
        "enabled": r.enabled,
        **({"values": r.values} if r.values is not None else {}),
        **({"raw_data_type": r.raw_data_type} if r.raw_data_type is not None else {}),
        **({"source_id": r.source_id} if r.source_id is not None else {}),
    }


def project_to_dict(project: Project) -> dict:
    data = {
        "connections": [
            {
                "name": c.name,
                "type": "serial",
                "device": c.device,
                "baudrate": c.baudrate,
                "databits": c.databits,
                "parity": c.parity,
                "stopbits": c.stopbits,
                **({"source_id": c.source_id} if c.source_id is not None else {}),
            }
            for c in project.connections
        ],
        "tcp_server": {
            "port": project.tcp_server.port,
            "device_id": project.tcp_server.device_id,
            "enabled": project.tcp_server.enabled,
            "keep_connection": project.tcp_server.keep_connection,
            "custom_enabled": project.tcp_server.custom_enabled,
            "custom_file": project.tcp_server.custom_file,
            "custom_start": project.tcp_server.custom_start,
            "custom_count": project.tcp_server.custom_count,
        },
        "devices": [
            {
                "name": d.name,
                "connection": d.connection,
                "slave_id": d.slave_id,
                "period": d.period,
                "timeout": d.timeout,
                "enabled": d.enabled,
                **({"symbol_group": d.symbol_group} if d.symbol_group else {}),
                **({"source_id": d.source_id} if d.source_id is not None else {}),
                "requests": [_request_dict(r) for r in d.requests],
            }
            for d in project.devices
        ],
        "tcp_clients": [
            {
                "name": d.name,
                "server_id": d.server_id,
                "host": d.host,
                "port": d.port,
                "period": d.period,
                "timeout": d.timeout,
                "enabled": d.enabled,
                **({"symbol_group": d.symbol_group} if d.symbol_group else {}),
                **({"source_id": d.source_id} if d.source_id is not None else {}),
                **({"raw_options": dict(d.raw_options)} if d.raw_options else {}),
                "requests": [_request_dict(r) for r in d.requests],
            }
            for d in project.tcp_clients
        ],
        "mappings": [
            {
                "name": m.name,
                "device": m.device,
                "request": m.request,
                "register_type": m.register_type,
                "register": m.register,
                "enabled": m.enabled,
                "permissions": m.permissions,
                "data_type": m.data_type,
                "count": m.count,
                **({"source_offset": m.source_offset} if m.source_offset else {}),
                **({"symbol_data_type": m.symbol_data_type} if m.symbol_data_type else {}),
                **({"deploy": False} if not m.deploy else {}),
                **({"export_symbol": False} if not m.export_symbol else {}),
                **({"source_id": m.source_id} if m.source_id is not None else {}),
            }
            for m in project.mappings
        ],
    }
    if project.source_uci is not None:
        data["source_uci"] = {
            "modbus_client": project.source_uci.modbus_client,
            "modbus_server": project.source_uci.modbus_server,
        }
    return data


def dump_project(project: Project) -> str:
    return yaml.safe_dump(project_to_dict(project), sort_keys=False, allow_unicode=True, default_flow_style=False)
