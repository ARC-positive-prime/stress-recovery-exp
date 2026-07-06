# Zephyr BioHarness LSL Streaming Script — Design

## Purpose

Add a standalone script, `zephyr_stream.py`, that connects to a Zephyr BioHarness
device over Bluetooth and streams its physiological data (ECG, respiration,
accelerometer, heart-rate-derived summary metrics, device events) as Lab
Streaming Layer (LSL) outlets, so it can be recorded alongside EEG and the
`mist.py` / `task_switch.py` / `image_viewing.py` task markers during a
session.

This is a separate, independently-run process — it does not integrate into
the PsychoPy task scripts. A researcher runs it in its own terminal before
starting a task script; both processes push to LSL, and any LSL recorder
(e.g., LabRecorder) captures everything into one synchronized recording.

## Background / prior art

[`labstreaminglayer/App-Zephyr`](https://github.com/labstreaminglayer/App-Zephyr)
already implements this, but as a standalone app (`main.py` + `core/` package)
using `PyBluez` for the Bluetooth Classic (RFCOMM/SPP) transport. `PyBluez` is
unmaintained; its Windows wheel is built only for Python 3.7 and won't install
into this project's Python 3.10 / `uv`-managed environment.

The parts of `App-Zephyr` worth reusing as-is:
- `core/protocol.py` — BioHarness message framing, CRC8, and per-modality
  packet decoding (ECG, respiration, accelerometer, R-to-R, events, summary).
  This encodes a proprietary binary protocol; re-deriving it would be
  expensive and error-prone, so it is vendored with minimal changes.
- `core/utilities.py` — small helpers (CRC8, bit reversal, timestamp
  conversion) used by `protocol.py`. Vendored as-is.
- `core/interface.py` — the `BioHarness` async wrapper class that turns raw
  messages into request/response calls and streaming callbacks. It only
  depends on `.bluetooth` (I/O) and `.protocol` (parsing), so it is
  transport-agnostic and vendored as-is.

The one part that must change:
- `core/bluetooth.py` — the transport layer. It opens a
  `bluetooth.BluetoothSocket(bluetooth.RFCOMM)` via PyBluez and does
  discovery via `bluetooth.discover_devices()`. Both need Windows-native
  replacements (see below).

`App-Zephyr` is GPL-2.0 licensed (per its `COPYING` file). Vendored files
carry a header comment crediting the source repository and license.

## Design decisions (confirmed with user)

1. **Bluetooth transport:** Replace PyBluez with Python's stdlib `socket`
   module using `socket.AF_BTH` / `socket.BTPROTO_RFCOMM`, which Windows
   supports natively (no third-party dependency, no build step). This
   project only needs to run on Windows, so a POSIX (`bluetooth`/`bluez`)
   fallback is out of scope.
2. **Device discovery:** Dropped. The upstream app can auto-discover a
   device by scanning for BLE-advertised names starting with `BH`/`BHT`.
   Since PyBluez is gone, so is that scan. The script requires
   `--address <MAC>` to be passed explicitly (the address can be found once
   via Windows Settings > Bluetooth & devices, or the vendor's BioHarness
   configuration software). This keeps the transport rewrite small and
   avoids depending on a BLE scanning library for something used once per
   device setup.
3. **Streams:** All modalities are enabled by default, matching upstream:
   `ecg,respiration,accel100mg,accel,rtor,events,summary,general`. The
   `--stream` CLI flag can narrow this down, same as upstream.
4. **Dependency management:** `cbitstruct` (needed by `protocol.py` for
   bit-level unpacking) is added via `uv add cbitstruct`. Verified it builds
   cleanly against this project's Python 3.10 Windows environment.

## File layout

```
zephyr/
  __init__.py       # exposes BioHarness
  utilities.py       # vendored (CRC8, bit reversal, timestamp helpers)
  protocol.py         # vendored (message framing/parsing, needs cbitstruct)
  bluetooth.py         # rewritten: native socket.AF_BTH RFCOMM transport,
                        # no discovery, address is required
  interface.py          # vendored (BioHarness async wrapper)
zephyr_stream.py    # new top-level CLI script (LSL streaming entry point)
```

## `zephyr_stream.py` behavior

- CLI args: `--address` (required), `--port` (default 1), `--stream`
  (default: all modalities), `--streamprefix` (default `Zephyr`),
  `--loglevel`, `--timeout`. Mirrors upstream's `main.py` argument names for
  familiarity with existing App-Zephyr docs/users.
- For each enabled modality, creates one `pylsl.StreamOutlet` with the same
  stream naming, channel layout, and units as upstream (`<prefix>ECG`,
  `<prefix>Resp`, `<prefix>Accel100mg`, `<prefix>Accel`, `<prefix>RtoR`,
  `<prefix>Markers`, `<prefix>Summary`, `<prefix>General`), including LSL
  stream metadata (channel labels, units, manufacturer info).
- Async event loop (`asyncio`), same structure as upstream's `main.py`:
  connect, query device info, enable requested streams, then run forever
  until Ctrl-C, at which point the link is shut down cleanly.
- Logging via the standard `logging` module, consistent with `mist.py`'s
  style.

## Error handling

- If the device is unreachable or the address is wrong, the native RFCOMM
  `connect()` raises `OSError`; this is logged with a clear message and the
  process exits (no silent hang), matching upstream's timeout/exception
  handling in `init()`.
- If the connection drops mid-session, `bluetooth.py`'s existing reconnect
  loop (retry every 1s) is preserved unchanged from upstream — this logic is
  transport-independent.
- Unlike `mist.py`'s `TriggerSender`, this script does **not** need a
  "pylsl unavailable" fallback path: `pylsl` is already a hard dependency of
  this project, and this script is meaningless without LSL output.

## Testing approach

No physical BioHarness device is available in this environment, so hardware
integration testing is not possible here. Testing is scoped to what can be
verified offline:

- Unit tests for `zephyr/utilities.py` (`crc8`, `reverse_bits8`) and
  `zephyr/protocol.py` (`encode_message`/`decode_bytestream` round-trip,
  and decoding of synthetic byte sequences for each message type) using
  known-good byte sequences derived from the protocol spec / upstream
  behavior.
- Manual smoke test of `zephyr_stream.py --help` and argument parsing.
- Manual verification that connecting to a nonexistent address fails with a
  clear, logged error rather than hanging or crashing with a traceback.
- Full end-to-end validation against a real BioHarness device is left to the
  user, since it requires physical hardware.

## Out of scope

- Auto-discovery of the device address (see decision #2).
- POSIX/Linux/macOS support (Windows-only, per the native `AF_BTH` choice).
- Any changes to `mist.py`, `task_switch.py`, or `image_viewing.py` — this is
  an independent script.
- USB cradle connectivity. The user has the official Zephyr BioModule SDK's
  USB cradle/driver (Silicon Labs-based, enumerates under "Universal Serial
  Bus controllers", not as a COM port). Per the vendor's own
  `BioModule 3 Driver Install Instructions` manual, this is used with the
  `Zephyr Config tool`, `ZUSBUpdater`, and `BioHarness Log Downloader` for
  offline configuration, firmware updates, and downloading previously-logged
  data — not for live real-time streaming. Live streaming uses the separate
  Bluetooth Comms Link protocol (what this script implements). Should offline
  log-download/replay become a future need, that would be a separate script
  built around the USB cradle + Log Downloader tool, not part of this design.
