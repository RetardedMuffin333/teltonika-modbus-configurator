"""Helpers for creating Modbus write-request companions.

RutOS derives TCP Server tag permissions from the source Modbus Client request.
Polled read requests expose read-only server values, while disabled write
requests expose write-only values. Manual request creation is intentionally
separate from TCP Server mapping creation; import workflows may still opt into
creating both together.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import FunctionCode, Project, Request, ServerMapping
from .register_allocator import first_free_register_range, mapping_width, register_value_width


TCP_MAPPING_START = 1025
WRITE_MAPPING_START = 20000
CAREL_AUTO_WRITE_START = WRITE_MAPPING_START
_32BIT_TYPES = {"int32", "uint32", "float32"}


@dataclass(slots=True)
class ScadaWriteTarget:
    request: Request
    mapping: ServerMapping
    feedback_mapping: ServerMapping


def _source_device(project: Project, device_name: str):
    return next((d for d in [*project.devices, *project.tcp_clients] if d.name == device_name), None)


def _write_companion_details(read_request: Request) -> tuple[FunctionCode, str]:
    valid_counts = {1, 2} if read_request.data_type in _32BIT_TYPES else {1}
    if read_request.count not in valid_counts:
        raise ValueError("Write-request companions currently support one typed value per request.")
    if read_request.function == FunctionCode.READ_HOLDING_REGISTERS:
        function = FunctionCode.WRITE_MULTIPLE_HOLDING_REGISTERS if read_request.data_type in _32BIT_TYPES else FunctionCode.WRITE_SINGLE_HOLDING_REGISTER
        return function, "holding_register"
    if read_request.function == FunctionCode.READ_COILS:
        return FunctionCode.WRITE_SINGLE_COIL, "coil"
    raise ValueError("Write-request companions require FC03 holding-register or FC01 coil feedback.")


def manual_write_companion_details(read_request: Request) -> tuple[FunctionCode, int]:
    """Return the write function/value count for a typed value or register block.

    Read batches contain raw 16-bit words/bits; preserve their entire physical
    range rather than treating a raw block as one semantic value.
    """
    if read_request.raw_data_type:
        raise ValueError("Raw vendor datatypes cannot be converted to write requests automatically.")
    if read_request.function == FunctionCode.READ_HOLDING_REGISTERS and read_request.data_type in _32BIT_TYPES:
        from .read_batching import BATCH_LIMIT

        # RutOS read count is measured in 16-bit registers; FC16's values
        # payload contains typed values. Fourteen registers hold seven DINTs.
        register_count = max(2, read_request.count) if read_request.count == 1 else read_request.count
        if register_count < 2 or register_count % 2:
            raise ValueError("32-bit read blocks require an even register count (two registers per value).")
        if register_count > BATCH_LIMIT[read_request.function]:
            raise ValueError("Split this read block into smaller batches before creating a write request.")
        if read_request.register < 0 or read_request.register + register_count - 1 > 65535:
            raise ValueError("Write block must stay within source addresses 0..65535.")
        return FunctionCode.WRITE_MULTIPLE_HOLDING_REGISTERS, register_count // 2
    if read_request.count > 1 and read_request.data_type in {"int16", "uint16", "bool"}:
        from .read_batching import BATCH_LIMIT

        if read_request.function == FunctionCode.READ_HOLDING_REGISTERS and read_request.data_type in {"int16", "uint16"}:
            function = FunctionCode.WRITE_MULTIPLE_HOLDING_REGISTERS
        elif read_request.function == FunctionCode.READ_COILS and read_request.data_type == "bool":
            function = FunctionCode.WRITE_MULTIPLE_COILS
        else:
            raise ValueError("Write blocks require FC03 integer registers or FC01 BOOL coils.")
        if read_request.count > BATCH_LIMIT[read_request.function]:
            raise ValueError("Split this read block into smaller batches before creating a write request.")
        if read_request.register < 0 or read_request.register + read_request.count - 1 > 65535:
            raise ValueError("Write block must stay within source addresses 0..65535.")
        return function, read_request.count
    function, _ = _write_companion_details(read_request)
    return function, 1


def create_write_request_companion(
    project: Project,
    *,
    device_name: str,
    read_request_name: str,
) -> Request:
    """Create only the disabled FC05/06/15/16 write request companion.

    This does not create, change, or require any TCP Server mapping. Mapping the
    new request is a separate user action.
    """
    source = _source_device(project, device_name)
    if source is None:
        raise ValueError(f"Unknown source device {device_name!r}.")

    read_request = next((r for r in source.requests if r.name == read_request_name), None)
    if read_request is None:
        raise ValueError(f"Unknown request {device_name}/{read_request_name}.")

    write_function, value_count = manual_write_companion_details(read_request)
    write_name = f"{read_request.name}_w"
    if any(r.name == write_name for r in source.requests):
        raise ValueError(f"Request {write_name!r} already exists on {device_name}.")

    write_request = Request(
        name=write_name,
        function=write_function,
        register=read_request.register,
        count=value_count,
        data_type=read_request.data_type,
        byte_order=read_request.byte_order,
        enabled=False,
        values=" ".join("0" for _ in range(value_count)),
    )
    source.requests.append(write_request)
    return write_request


def allocate_scada_template_mapping_layout(project: Project, mappings: list[ServerMapping]) -> dict[str, tuple[int, int]]:
    """Allocate collision-free cloned mapping blocks by type and access."""
    result: dict[str, tuple[int, int]] = {}
    groups: dict[tuple[str, str], list[ServerMapping]] = {}
    for mapping in mappings:
        groups.setdefault((mapping.register_type, mapping.permissions), []).append(mapping)

    for (register_type, permissions), group in groups.items():
        source_min = min(m.register for m in group)
        block_width = max((m.register - source_min) + mapping_width(m) for m in group)
        floor = WRITE_MAPPING_START if permissions == "w" else TCP_MAPPING_START
        base = first_free_register_range(
            project,
            register_type=register_type,
            width=block_width,
            default=max(floor, source_min),
        )
        for mapping in group:
            result[mapping.name] = (base + (mapping.register - source_min), block_width)
    return result


def _feedback_mapping_for_request(
    project: Project,
    *,
    device_name: str,
    request: Request,
    register_type: str,
) -> ServerMapping:
    feedback = [m for m in project.mappings if m.device == device_name and m.request == request.name and m.enabled]
    if len(feedback) > 1:
        raise ValueError("Feedback request has more than one enabled TCP Server mapping; keep exactly one before creating a write mapping.")
    if feedback:
        mapping = feedback[0]
        if mapping.register_type != register_type:
            raise ValueError(f"Feedback must be mapped to TCP {register_type}.")
        return mapping

    width = register_value_width(request.data_type, register_type) * max(1, request.count)
    tcp_register = first_free_register_range(project, register_type=register_type, width=width, default=TCP_MAPPING_START)
    mapping = ServerMapping(
        name=request.name,
        device=device_name,
        request=request.name,
        register=tcp_register,
        register_type=register_type,
        enabled=True,
        permissions="r",
        data_type=request.data_type,
        count=request.count,
    )
    project.mappings.append(mapping)
    return mapping


def create_scada_write_target_from_definition(
    project: Project,
    *,
    device_name: str,
    read_request: Request,
    feedback_mapping: ServerMapping,
    write_block_start: int | None = None,
) -> ScadaWriteTarget:
    """Create a write target from a semantic read definition and its final alias.

    Import batching replaces individual read requests with one raw block, but
    the original typed request still contains everything required to build its
    independent FC05/FC06/FC16 write companion.
    """
    source = _source_device(project, device_name)
    if source is None:
        raise ValueError(f"Unknown source device {device_name!r}.")
    write_function, required_mapping_type = _write_companion_details(read_request)
    if feedback_mapping.register_type != required_mapping_type:
        raise ValueError(f"Feedback must be mapped to TCP {required_mapping_type}.")
    write_name = f"{read_request.name}_w"
    if any(request.name == write_name for request in source.requests):
        raise ValueError(f"Request {write_name!r} already exists on {device_name}.")
    if any(mapping.name == write_name for mapping in project.mappings):
        raise ValueError(f"TCP mapping {write_name!r} already exists.")

    semantic_type = feedback_mapping.symbol_data_type or read_request.data_type
    width = register_value_width(semantic_type, required_mapping_type)
    start = WRITE_MAPPING_START if write_block_start is None else max(WRITE_MAPPING_START, int(write_block_start))
    tcp_register = first_free_register_range(
        project, register_type=required_mapping_type, width=width, default=start
    )
    write_request = Request(
        name=write_name,
        function=write_function,
        register=read_request.register,
        count=1,
        data_type=read_request.data_type,
        byte_order=read_request.byte_order,
        enabled=False,
        values="0",
    )
    write_mapping = ServerMapping(
        name=write_name,
        device=device_name,
        request=write_name,
        register=tcp_register,
        register_type=required_mapping_type,
        enabled=True,
        permissions="w",
        data_type=semantic_type,
        count=1,
    )
    source.requests.append(write_request)
    project.mappings.append(write_mapping)
    return ScadaWriteTarget(write_request, write_mapping, feedback_mapping)


def create_scada_write_target(
    project: Project,
    *,
    device_name: str,
    read_request_name: str,
    write_block_start: int | None = None,
) -> ScadaWriteTarget:
    """Import-oriented helper that creates the request plus both TCP mappings.

    Manual GUI request creation uses ``create_write_request_companion`` instead.
    This combined helper remains for explicit import workflows that request
    automatic write mappings.
    """
    source = _source_device(project, device_name)
    if source is None:
        raise ValueError(f"Unknown source device {device_name!r}.")
    read_request = next((r for r in source.requests if r.name == read_request_name), None)
    if read_request is None:
        raise ValueError(f"Unknown request {device_name}/{read_request_name}.")

    _write_function, required_mapping_type = _write_companion_details(read_request)
    feedback_mapping = _feedback_mapping_for_request(
        project,
        device_name=device_name,
        request=read_request,
        register_type=required_mapping_type,
    )
    return create_scada_write_target_from_definition(
        project,
        device_name=device_name,
        read_request=read_request,
        feedback_mapping=feedback_mapping,
        write_block_start=write_block_start,
    )
