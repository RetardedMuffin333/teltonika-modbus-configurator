# Teltonika Modbus Configurator

**Current stable version: 0.8.0 (2026-09-30).** This is the completed baseline for daily internal use. The workflow is documented below; see [v0.8.0 release notes](RELEASE_NOTES_0.8.0.md) for the release summary. Further improvements will be planned from field feedback after one to two months of use.

> **Unofficial project.** This is an independent open-source tool and is not affiliated with, endorsed by, or maintained by Teltonika Networks.

Teltonika Modbus Configurator is a desktop application for building, validating, testing, and deploying larger RutOS Modbus configurations. It is intended for installations where manually creating hundreds of Modbus requests, TCP Server mappings, and atvise Connect symbols would be slow and error-prone.

The application can combine Modbus RTU and Modbus TCP devices behind one Teltonika gateway and expose them through one Modbus TCP Server connection to atvise Connect or another SCADA system.

```text
RTU devices ---- RS485 ----\
                            \
                             Teltonika RutOS
                            / Modbus Client
TCP devices --- Ethernet -/       |
                                   v
                          Modbus TCP Server :502
                                   |
                                   v
                         atvise Connect / SCADA
```

## TL;DR — daily workflow

1. **Open/create the project:** open your saved YAML, use **File → First Project Wizard...** for a new setup, or **File → Import live TRB...** for an existing gateway. Save a YAML copy before editing.
2. **Check the gateway:** run **Deployment → Gateway preflight...** before the first live session or after firmware/package changes; resolve errors and review warnings.
3. **Prepare requests and mappings:** import a Carel table or atvise `.Symbol` file, select the correct RTU/TCP device, check addressing and datatypes, and **Build import plan**. Prefer **Batched**; review conflicts and run **Scan proposed batches** before importing.
4. **Check and save:** inspect batch contents and server mappings, run **Validate**, resolve errors, and save the finished YAML. Keep generated SCADA write requests **disabled** to prevent cyclic writes.
5. **Review and deploy:** use **Preview UCI**, then **Deployment → Preview live diff...**. When the changes are correct, use **Apply to live TRB...**, review the final diff, and click **Confirm and apply to TRB**.
6. **Verify live communication:** open **Tools → Live Modbus Tester...**, run **Scan Device** or **Configured Read**, and test required writes with feedback/readback.
7. **Export and hand over:** use **Export → atvise Connect Symbol file...**, import it into atvise Connect, and verify SCADA values. Archive the final YAML, `.Symbol`, **Project Report**, and recovery snapshot information.

For later changes, start from the saved YAML and repeat the relevant steps.

## What the configurator provides

- Modbus RTU and Modbus TCP Client devices in the same project.
- FC01, FC02, FC03, FC04, FC05, FC06, FC15, and FC16.
- Coil, Discrete Input, Holding Register, and Input Register server areas.
- 8/16-bit types and hardware-verified 32-bit INT, UINT, and FLOAT variants.
- Width-aware address allocation and collision detection.
- Automatic batching for compatible read and write lists.
- Separate feedback and SCADA command paths.
- Carel cDesign XLS/XLSX/CSV register-table import.
- atvise Connect `.Symbol` import and export.
- Bulk generation of repeated RTU or TCP devices.
- YAML project save/load.
- Live RutOS configuration import over SSH.
- UCI preview, validation, live diff, guarded deployment, backups, and rollback.
- Read-only gateway preflight for RutOS model/firmware, Modbus configuration, services, runtime objects, and listeners.
- Live read diagnostics, device scans, and guarded write tests through the RutOS Web API.
- Guided first-project wizard, structured validation results, import previews, and conflict handling.
- A shareable project report with batching, workload, address-block, validation, and safety summaries.

## Windows portable ZIP (no installation)

Download the ZIP from the latest successful **Windows portable** run under
[GitHub Actions](https://github.com/RetardedMuffin333/teltonika-modbus-configurator/actions/workflows/windows-portable.yml).
Open the run, then download **TeltonikaModbusConfigurator-windows-x64-portable** under **Artifacts**
(GitHub sign-in may be required). Extract the artifact, then extract the contained portable ZIP.
Open the application folder and run **TeltonikaModbusConfigurator.exe**.
Keep the complete folder, including `_internal`; Python and Git are not required.
Read `START_HERE.txt` for the short guide. This package targets Windows x64.

Settings and logs live in `%LOCALAPPDATA%\Teltonika Modbus Configurator`.
Save site YAML projects outside the application folder. To upgrade, close the app,
extract the new package to a new folder, and reopen the saved YAML.
The ZIP includes a SHA-256 checksum, examples, and the full operating guide.
The first packaged build still requires the Windows/real-gateway checks listed in `START_HERE.txt`.

### Building the portable package

On Windows x64 with Python 3.12, from the repository root:

```powershell
py -3.12 -m venv .venv-build
.\.venv-build\Scripts\python.exe -m pip install -r packaging/requirements-windows.txt
.\.venv-build\Scripts\python.exe -m pip install --no-deps -e .
.\.venv-build\Scripts\python.exe -m pytest -q
.\.venv-build\Scripts\python.exe scripts/build_windows_portable.py
```

The build smoke-tests the frozen GUI and creates the ZIP and checksum in `dist/`.
GitHub Actions runs the same process on Windows when **Windows portable → Run workflow** is requested. Portable ZIPs are not built automatically for pushes or pull requests. No installer is produced.

## Installation from source (development)

Python 3.11 or newer and Git are required.

On Windows PowerShell:

```powershell
git clone https://github.com/RetardedMuffin333/teltonika-modbus-configurator.git
cd teltonika-modbus-configurator
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\tmc-gui.exe
```

To update an existing installation:

```powershell
git switch main
git pull
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\tmc-gui.exe
```

Close the application before updating and start it again afterward.

## Recommended workflow

For a gateway that already contains a configuration:

1. Select **File → Import live TRB...** and enter the gateway SSH details.
2. Immediately select **File → Save As...** and save the imported project as YAML.
3. Make changes or import a register list.
4. Select **Validate** and resolve every error.
5. Select **Preview UCI** for a local preview.
6. Select **Deployment → Preview live diff...** and review the exact changes.
7. Select **Deployment → Apply to live TRB...** only when the diff is correct.
8. Re-import the live configuration or use the Live Modbus Tester to verify it.
9. Export the atvise `.Symbol` file and import it into atvise Connect.

For a new project, select **File → First Project Wizard...**. The wizard creates the initial RTU/TCP structure and can continue directly to a Carel table or atvise Symbol import. Connections and devices can also be created manually or with the Bulk Device Generator. Passwords are requested when needed and are not stored in YAML.

The most recently entered gateway IP/hostname is reused by live import, diagnostics, preview, deployment, and rollback. The initial default is `10.33.22.1`. Only the address is stored locally; usernames and passwords are never saved by the application.

### Commissioning checklist for colleagues

Before handing a project over or applying it to a production gateway:

1. Confirm that the required Modbus packages and client/server services are installed and enabled in RutOS.
2. Save the editable project as YAML before making changes.
3. Build the import plan and resolve conflicts or unsupported datatypes.
4. For batched imports, run **Scan proposed batches** and split every block that returns a Modbus exception.
5. Run **Validate** and resolve every error; review warnings.
6. Save a **Project Report** with the commissioning documentation.
7. Run **Preview live diff** and check that unrelated UCI sections are unchanged.
8. Apply only after reviewing the complete diff and confirming the operation.
9. Run **Scan Device** and test required writes with feedback/readback.
10. Export the atvise `.Symbol` file and archive the final YAML project plus recovery snapshot information.

## Main window

The tabs follow the data path through the gateway:

| Tab | Purpose |
| --- | --- |
| **Serial Connections** | RS485/RS232 interfaces: baud rate, parity, data bits, and stop bits. |
| **RTU Devices** | Modbus RTU slave devices and grouped read/write requests. |
| **TCP Devices** | Ethernet Modbus endpoints, unit IDs, timing, and grouped requests. |
| **TCP Server** | Upstream server port and Device ID used by SCADA. |
| **Server Mappings** | Physical RutOS blocks and their individual atvise symbol aliases. |

- **Save** stores the complete editable project as YAML.
- **Preview UCI** shows the RutOS configuration that would be generated.
- **Validate** checks references, functions, addresses, widths, collisions, and write requirements.

The header also shows live project totals for RTU/TCP devices, requests, physical mappings, and symbol aliases.

UI conventions:

- `☑` means enabled and `☐` means disabled.
- Read requests/mappings are blue; write requests/mappings are purple.
- Expand **Read requests** or **Write requests** to inspect one direction only.
- Expand a physical batch to inspect the individual symbol names preserved inside it.
- Use Ctrl/Shift for multi-selection and Ctrl+A to select all rows in the focused project or Bulk Generator table.
- Delete handles all selected RTU devices, TCP clients, serial connections, requests, or mappings; multiple deletion asks for confirmation.
- Referenced devices/requests/connections must have their dependencies removed first. If any selected item is blocked, the entire selection is left unchanged.
- Select one device to see its requests or edit it; multiple selected devices clear the request list. Double-click a normal request or mapping row to edit it.

## Core concepts

### Client request versus TCP Server mapping

A **client request** tells the Teltonika what to read from or write to on a field device. A **TCP Server mapping** exposes that value at an address read or written by SCADA. These addresses are independent:

```text
Carel holding register 241
        ↓ FC03 client request
Teltonika internal value
        ↓ TCP Server mapping
SCADA holding register 1025
```

Changing the server mapping address does not change the physical source register.

### Read and write paths

RutOS derives mapping access from the request function. Read requests create read-only mappings and write requests create write-only mappings. A writable SCADA value normally needs two paths.

| Value | Feedback request | Command request |
| --- | --- | --- |
| Coil / BOOL | FC01, enabled | FC05, disabled |
| 16-bit Holding Register | FC03, enabled | FC06, disabled |
| 32-bit INT/UINT/FLOAT | FC03, enabled | FC16, disabled |

Write requests must remain **disabled**. If an FC05/FC06/FC15/FC16 request is enabled, RutOS may periodically transmit its placeholder value without a SCADA command.

Select readable requests and use **Create write request(s)**. Selecting a complete
FC03 raw 16-bit batch creates one disabled FC16 request for the same source range;
selecting an FC01 BOOL batch creates FC15. Typed INT32/UINT32/FLOAT32 FC03
blocks are supported too: a read count of 14 registers creates FC16 with seven
typed write values, preserving datatype and byte order. Odd 32-bit register
counts are rejected (apart from the legacy single-value count of 1).
Confirm the displayed full range and
check that every address supports writing. Values are initialized to zero placeholders,
but the request remains disabled and creation sends no live commands.

Use **Create mapping(s)** on the new write request as a separate step. When its
read batch has symbol aliases, the mapping action copies their names with `_w`,
semantic datatypes, and offsets into the write block; it does not duplicate physical
mappings. IR/DI read requests cannot become write requests. Whole-block manual
requests without semantic aliases remain raw blocks and cannot be exported as
individual atvise symbols.

Generated command mappings use a separate range starting at `20000`, away from the normal read area starting at `1025`.

FC06 can write one 16-bit register only. The validator rejects FC06 with `int32`, `uint32`, or `float32`; those values require FC16 even though they represent one logical SCADA value.

## Read and write batching

### Why batching is recommended

One RutOS request and one deployed server mapping per symbol works for small projects but scales poorly. Large projects create excessive polling and slow atvise updates.

The recommended import mode groups compatible reads into bounded blocks:

- FC03/FC04: up to **100 registers** per request.
- FC01/FC02: up to **1000 bits** per request.
- A 32-bit value always remains entirely inside one block.
- Each function/address space is batched separately.
- Automatic batching stops at every gap in the imported source addresses. It never fills a hole with undocumented registers or bits.

Source registers `225–242`, for example, become one request named `Batch_HR_225_242`.
Batch names use the Modbus area (`DA`, `DI`, `HR`, `IR`) instead of function-code numbers.

Only the physical batch request and block mapping are deployed to RutOS. Individual variable names, datatypes, and offsets remain as symbol aliases used for atvise export.

```text
One deployed batch mapping: Holding Registers 1025 ... 1042
        ├── AI_U9_Temperature .......... offset 0, FLOAT32
        ├── AI_U6_Temperature .......... offset 2, FLOAT32
        └── AI_U5_Outside_Temperature .. offset 16, FLOAT32
```

This is why the mapping view shows batches while the exported atvise file still contains individually named symbols.

Expand a physical batch in **Devices & Requests** to inspect every logical symbol inside it, including its original source register and datatype. The TCP Server Mappings page shows the corresponding server-side address and symbol name.

Writable Coil and Holding Register values can also be grouped into FC15/FC16 blocks. Individual command names remain symbol aliases and are exported under the device's write group. Batch writes should always be confirmed on the target hardware with readback.

### Batched versus register-by-register

Both register-table and Symbol imports offer:

- **Batched (recommended):** normal installations and large projects.
- **Register by register:** focused diagnostics, unusual devices, or very small lists.

Do not manually add individual mappings for symbols already represented by a batch. That duplicates the address path and removes the performance benefit.

## Carel cDesign import

Open **Import → Carel cDesign table (XLS/XLSX/CSV)...**:

1. Select the existing target Modbus RTU device or TCP client.
2. Keep **Carel Index + 1 for RutOS request address** enabled for the tested Carel export.
3. Set the TCP Server mapping start; `1025` is the normal read default.
4. Select **Batched (recommended)**.
5. Build the import plan.
6. Review skipped/invalid rows, datatypes, directions, and addresses.
7. With batched mode selected, use **Scan proposed batches** to test the physical read blocks through the RutOS API before importing them.
8. Select the required rows and import them.
9. Create write companions only for variables that genuinely need SCADA write access.
9. Validate the project.

Recognized columns include:

```text
Types | Index | Size | Variable Name | DataType | Direction
```

Common supported types include `Bool`, `USInt`, `SInt`, `UInt`, `Int`, `UDInt`, `DInt`, and `Real/FLOAT32`. Unknown types are skipped rather than guessed.

The `Index + 1` rule is a Carel profile default, not a global Modbus rule. Confirm it for other Carel exports or firmware.

The import preview never changes the project until **Import selected ready rows** is confirmed. Existing names can be handled with:

- **Skip existing** — safe default for repeated imports;
- **Replace matching on selected device** — replaces only matching data belonging to the chosen source device.

Preview colors are green for ready rows, orange for replacements, red for conflicts, and gray for skipped rows. The footer summarizes ready, replacement, conflict, and skipped counts. For a write-only follow-up import, enable **Write requests only** so existing read paths are not duplicated.

## atvise Connect Symbol import

Open **Import → atvise Connect Symbol file...**.

A `.Symbol` file contains register metadata, not the device connection. First create/import the target RTU or TCP device with the correct IP, unit/slave ID, serial settings, timeout, and period.

1. Select the target device.
2. Set a source offset only when address bases differ.
3. Choose the server mapping start.
4. Select **Batched (recommended)**.
5. Build the plan and inspect conflicts/unrecognized lines.
6. With batched mode selected, use **Scan proposed batches** to test the physical read blocks through the RutOS API before importing them.
7. Import the selected ready rows.
8. Validate and export a fresh `.Symbol` file from the finished project.

The pre-import scan does not change the project or deploy anything. It tests the same proposed FC01–FC04 block requests that the importer would create and reports response time, `OK`, or the device's Modbus error such as `Illegal Data Address`. With no row selection it scans all ready rows; with selected rows it scans only batches built from that selection.

Verified prefixes:

| Prefix | Meaning |
| --- | --- |
| `IR` | FC04 Input Register integer |
| `IRR` | FC04 Input Register FLOAT32 |
| `HR` | FC03 Holding Register integer |
| `HRR` | FC03 Holding Register FLOAT32 |
| `HRD` | FC03 Holding Register signed INT32 |
| `HRDW` | FC03 Holding Register unsigned UINT32 |
| `IRD` | FC04 Input Register signed INT32 |
| `IRDW` | FC04 Input Register unsigned UINT32 |
| `DI` | FC02 Discrete Input BOOL |
| `DA` | FC01 Coil BOOL |

`HRD`/`IRD` represent signed INT32; `HRDW`/`IRDW` represent unsigned UINT32. All occupy two 16-bit registers. Re-export existing UINT32 symbols to replace earlier incorrect `HRD` prefixes.

Hardware-verified Carel scheduler `HRD` values use signed INT32, byte order `1234`, and two registers per value.

## Exporting symbols to atvise

Use:

```text
Export
└── atvise Connect Symbol file...
```

The export contains all individual logical symbols, including disabled mappings and aliases inside batches. Disabled-only filtering is intentionally left to project editing so there is one predictable export path.

Symbols are grouped by the editable atvise group of their source device. Read symbols use the base group and write symbols use the `_w` suffix:

```ini
[TP]
sym-Outside_Temperature=HRR1025,

[TP_w]
sym-Setpoint_TC=HRR20000,
```

Recommended starting settings for the hardware-tested large batched project:

- Protocol: Modbus TCP.
- Slave address: Teltonika TCP Server Device ID, for example `101`.
- Start Address: match the exported-symbol addressing convention.
- Poll interval: start around `2000–5000 ms` and tune.
- Maximum read gap: `0` worked reliably.
- If a large configuration updates slowly or destabilizes the server, test **Disable optimizer completely**. With server-side batching enabled, the additional Connect optimizer was counterproductive on the tested RUT956.

Settings still depend on network latency, gateway model/firmware, and project size. Use the Live Modbus Tester to distinguish a gateway/request issue from Connect polling behavior.

## Custom TCP Server register block (impulse counter)

In **TCP Server → Custom register block (file-backed)**, edit **Enable custom register block**,
**Register file path**, **First register number**, and **Register count**. Click
**Apply settings to project**, save YAML, validate, and review the live diff before deployment.
These are the RutOS `clientregs`, `regfile`, `regfilestart`, and `regfilesize` settings.
The supported server configuration has one file-backed custom block, separate from normal client mappings.

For example, a counter file `/tmp/icounter_modbus` with start `1025` and count `10`
occupies holding registers `1025–1034` (20 bytes). Count is in 16-bit registers,
not bytes or number of counters. Use the existing working file layout and addressing.
The configurator does not infer counter types/offsets or automatically export symbols for this block.

Live import reads the custom settings; YAML preserves them, including recovery from older
projects that retained them only in imported UCI. Editing the block preserves unrelated
server options and mappings. Validation rejects invalid paths/ranges and overlaps with
enabled physical holding-register mappings; shared first-fit allocation reserves the block.

An existing script/service on the gateway must create and update the register file.
Deploying these settings does not install, edit, start, or reset the counter script or its
persistence files. Configurator rollback restores UCI settings, not counter totals or scripts.

## Bulk Device Generator

Open **Bulk → Bulk Device Generator...** when many devices share one structure, such as room thermostats with sequential slave IDs.

It can clone RTU/TCP templates, use sequential or explicit IDs, preserve physical batches and their symbol aliases, preserve relative offsets, allocate datatype-aware widths and separate read/write blocks, and detect collisions. Symbol aliases remain export-only; they are not deployed as duplicate TCP Server mappings. Preview the generated devices and validate afterward.

## Live Modbus Tester

Open **Tools → Live Modbus Tester...**. It uses the gateway's RutOS Web API `test_request` path, so RTU tests still pass through the configured Teltonika RS485 interface.

| Mode | Use |
| --- | --- |
| **Configured Read** | Runs one configured FC01–FC04 request and shows timing, decoded value, and raw response. |
| **Manual Read** | Reuses a configured device as transport while allowing FC/register/count/datatype overrides. |
| **Write Request** | Runs an existing or manually entered FC05/FC06/FC15/FC16 command after an explicit safety confirmation. |
| **Scan Device** | Sequentially tests every enabled FC01–FC04 request; one failure does not stop the scan. |

RutOS-style request terminology is used throughout the editor:

- **Read count (registers/bits)** is the number of consecutive source addresses read by FC01–FC04.
- **Write values (space-separated)** is the payload sent by FC05/FC06/FC15/FC16. Single writes contain one value; multiple writes may contain several values.

Write tests send real commands to field equipment. The tester shows the device, Unit ID, function, register, value, datatype, and byte order in a final confirmation dialog. Review them, select **OK**, then verify the result through the normal feedback/readback request.

## Project Report

Open **Tools → Project Report...** to generate a read-only commissioning and support summary. The report includes device and request totals, physical batches, logical symbols, estimated requests avoided by batching, occupied TCP Server blocks, workload per source device, validation results, and enabled-write safety checks.

Use **Save as TXT...** to archive it with commissioning documentation or **Copy to clipboard** when requesting support. Generating a report does not modify the project or contact the gateway. Reported workload is a configured-request count, not a measured cycle time; use the Live Modbus Tester for actual response timing.

## Validation

Run **Validate** before every deployment. Deployment is blocked while errors exist.

Validation always opens a structured result table. A clean project shows a green `PASS` row; otherwise every result is split into **Severity**, **Object**, and **Problem** for quicker troubleshooting.

Checks include:

- existing connections, devices, requests, and mapping references;
- valid function/register combinations;
- values required by write requests;
- FC06 versus FC16 for 16-bit and 32-bit values;
- mapping permissions derived from request direction;
- datatype width and server-address collisions;
- generated mapping/alias dependencies.

Review warnings even when they do not block deployment.

## Deployment and rollback

### Gateway preflight

Run **Deployment → Gateway preflight...** before the first import/test/deployment on a gateway or after a firmware/package change. The read-only SSH check reports:

- RutOS model and firmware;
- presence of `modbus_client` and `modbus_server` UCI configurations;
- presence of both Modbus init scripts;
- whether Client and TCP Server are enabled when required by the current project;
- Modbus runtime objects;
- the configured Modbus TCP listening port;
- an HTTP/HTTPS listener for WebUI/API diagnostics;
- Modbus packages reported by `opkg`.

`ERROR` means a required component is missing or inconsistent and should be resolved before deployment. `WARNING` indicates a runtime/API condition that needs checking. `INFO` is informational or describes a service the current project does not require. Preflight does not install packages, change UCI, enable services, or restart the gateway.

### Preview UCI

Generates the local RutOS configuration without contacting a gateway.

### Preview live diff

**Deployment → Preview live diff...** reads the gateway over SSH and compares it with the project. Nothing is written.

### Apply

**Deployment → Apply to live TRB...** validates, reads the current configuration, and shows the complete diff. After review, select **Confirm and apply to TRB**. The configurator creates recovery data, writes the configuration, restarts the Modbus service, and verifies the result.

Network work runs in the background. Do not close the application or power off the gateway during apply/verification.

### Rollback

Use **Deployment → Rollback snapshot...** to restore a configurator snapshot. Confirm live communication afterward.

## Troubleshooting

### TCP Server is Up, but atvise shows Config err

- Confirm IP, port, slave address, and start-address convention.
- Confirm the symbol exists and its mapping is enabled.
- Allow Connect to rebuild its request cycle after a large change.
- Test the same request in **Live Modbus Tester → Configured Read**.
- If the tester is immediate but Connect is slow, investigate Connect polling/optimization.

### Values update only every 30–60 seconds

- Use batched import instead of individual deployed mappings.
- Keep Maximum read gap at `0` as the first baseline.
- Test **Disable optimizer completely** in Connect.
- Monitor one symbol temporarily; if it becomes fast, total cycle size causes the delay.
- Use **Scan Device** timings to estimate gateway response time.

### Illegal Data Address on a batch

Modbus reads are contiguous. A request such as FC03 HR1–HR50 asks the field device for every address in that interval, even if the project only names HR1–HR19 and HR31–HR50. Many devices reject the complete request with `Illegal Data Address` when any address in the interval is unsupported.

- Automatic read and write batching therefore splits at every known source-address gap and always separates HR, IR, DI, and DA areas.
- If a documented range still contains a device-specific unsupported address, split it into smaller requests manually and locate the boundary with **Manual Read**.
- RutOS **custom register block** controls the gateway's server-side register layout. It cannot make a downstream RDF/RTU/TCP device accept an invalid FC03/FC04 address.
- A gap that is valid and readable may safely be combined manually, but conservative splitting is the reliable default.

### Device failure on only some symbols

- Check whether a request crosses an unsupported register.
- Verify source address, datatype width, byte order, and any `Index + 1`/offset.
- Confirm both registers of a 32-bit value are readable.
- Confirm the field device supports the selected function.

### Cannot delete a request

A request cannot be removed while mappings or symbol aliases reference it. Delete corresponding TCP Server mapping entries first. Generated aliases are cleaned with their mapping lifecycle; save/reopen and validate if a warning remains.

### Wrong FLOAT32 value

Use the byte/word order documented by the device. Supported verified permutations are `1234`, `2143`, `3412`, and `4321`.

## Addressing notes

- Documentation may call the same item offset `0`, register `1`, or `40001`. The configurator uses the numeric address required by RutOS.
- Read mappings normally start at `1025`; generated writes start at `20000`.
- The four server areas are separate and may use the same numeric address.
- Sparse source addresses may be exposed as compact server blocks without changing physical source addresses.
- A FLOAT32 is one logical value but occupies two 16-bit registers.

## Supported 32-bit RutOS tokens

```text
FLOAT32: 32bit_float1234, 32bit_float2143, 32bit_float3412, 32bit_float4321
INT32:   32bit_int1234,   32bit_int2143,   32bit_int3412,   32bit_int4321
UINT32:  32bit_uint1234,  32bit_uint2143,  32bit_uint3412,  32bit_uint4321
```

## CLI

The GUI is recommended for normal use. Command-line operations are also available:

```bash
tmc validate project.yaml
tmc preview project.yaml
tmc export project.yaml -o output
tmc export-symbols project.yaml -o Conn-Teltonika.Symbol
tmc import-live --host <DEVICE-IP> -o imported.yaml
tmc remote-preview project.yaml --host <DEVICE-IP>
tmc apply project.yaml --host <DEVICE-IP>
tmc rollback <snapshot> --host <DEVICE-IP>
```

## Tested deployment

The current workflow has been tested on a real RUT956 with:

- Siemens RDF400MB devices over RTU/RS485;
- a Carel controller over Modbus TCP;
- one upstream Modbus TCP connection to atvise Connect;
- hundreds of holding registers plus coils/inputs;
- batched reads;
- BOOL, 16-bit, and FLOAT32 writes with readback;
- gateway/service restarts and automatic reconnection;
- continuous operation of the test system.

Earlier versions were also tested on a TRB145 running RutOS 7.24.2.

## Safety

- Review the complete live diff before apply.
- Treat the final confirmation button as authorization to write immediately; it does not introduce a delay or second password prompt.
- Expose only write targets SCADA genuinely needs.
- Before confirming a live write, verify device, Unit ID, function, register, value, datatype, and byte order in the summary.
- Never enable generated write requests for cyclic execution.
- Keep a known-good YAML project and RutOS backup.
- Do not commit site UCI exports, backups, passwords, keys, or production project files.
- Test new datatype/function combinations on a test controller first.

## Known limitations

- No Windows installer; use the portable ZIP or install from source with Python/pip.
- 64-bit RutOS datatypes are deferred until exact tokens are verified.
- Unknown vendor datatypes are skipped rather than guessed.
- Carel `Direction` metadata alone does not authorize a write path; select writable targets deliberately.

See `CHANGELOG.md` and the release notes for implementation history.
