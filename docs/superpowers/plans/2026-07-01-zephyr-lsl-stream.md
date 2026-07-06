# Zephyr BioHarness LSL Streaming Script Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `zephyr_stream.py`, a standalone script that connects to a Zephyr BioHarness over Bluetooth and streams its physiological data (ECG, respiration, accelerometer, R-to-R, events, summary, general) as LSL outlets.

**Architecture:** A new `zephyr/` package vendors the BioHarness message-framing/parsing logic from `labstreaminglayer/App-Zephyr` (GPL-2.0) almost unchanged (`utilities.py`, `protocol.py`, `interface.py`), but replaces the transport layer (`bluetooth.py`) with Python's stdlib `socket.AF_BTH` (Windows-native Bluetooth Classic RFCOMM) instead of the unmaintained `PyBluez`. A top-level `zephyr_stream.py` CLI script (adapted from upstream's `main.py`) wires the package to `pylsl`.

**Tech Stack:** Python 3.10, `pylsl` (already a project dependency), `cbitstruct` (new dependency, needed by the vendored protocol parser), stdlib `socket`/`asyncio`, `pytest` (new dev dependency, for unit tests).

## Global Constraints

- Windows-only transport (`socket.AF_BTH`); no POSIX/Linux/macOS fallback.
- No device auto-discovery — `--address <MAC>` is required; the device must already be paired in Windows Bluetooth settings (OS-level pairing is required before a native RFCOMM socket can connect, independent of knowing the MAC address).
- All streaming modalities enabled by default (`ecg,respiration,accel100mg,accel,rtor,events,summary,general`), overridable via `--stream`.
- Vendored files (`zephyr/utilities.py`, `zephyr/protocol.py`, `zephyr/interface.py`) carry a header crediting `labstreaminglayer/App-Zephyr` (GPL-2.0) as the source; content is otherwise unchanged from upstream.
- No physical BioHarness is available in this environment — testing is limited to what can be verified offline (protocol unit tests with known byte vectors, CLI argument-parsing smoke tests). Full hardware validation is left to the user.
- This project has no git repository (`git` is not initialized here). Skip any `git commit` steps below — each task's completion gate is its tests passing, not a commit.
- Project uses `uv` for dependency management (`uv add <pkg>`, `uv run <cmd>`), not conda/pip directly.

---

## File Structure

```
pyproject.toml        # Modify: add cbitstruct + pytest dependencies, pytest pythonpath config
zephyr/
  __init__.py          # Create: exposes BioHarness
  utilities.py          # Create: vendored (CRC8, bit reversal, timestamp helpers)
  protocol.py            # Create: vendored (message framing/parsing; needs cbitstruct)
  bluetooth.py            # Create: rewritten native socket.AF_BTH RFCOMM transport
  interface.py              # Create: vendored (BioHarness async wrapper class)
zephyr_stream.py       # Create: CLI entry point, streams to LSL
tests/
  test_zephyr_utilities.py    # Create: CRC8 / bit-reversal unit tests
  test_zephyr_protocol.py      # Create: message encode/decode + ECG waveform decode tests
  test_zephyr_bluetooth.py      # Create: address-required validation test
  test_zephyr_package.py         # Create: import smoke test
  test_zephyr_stream_cli.py       # Create: --help / missing-address CLI tests
doc/zephyr.md          # Create: setup, usage, troubleshooting, attribution
```

---

### Task 1: Add dependencies (`cbitstruct`, `pytest`) and pytest config

**Files:**
- Modify: `pyproject.toml`

**Interfaces:**
- Produces: `cbitstruct` importable as `import cbitstruct`; `pytest` runnable via `uv run pytest`; pytest configured so `tests/*.py` can `import zephyr` (a top-level package at the repo root) regardless of how pytest is invoked.

- [ ] **Step 1: Add `cbitstruct` as a runtime dependency and `pytest` as a dev dependency**

Run:
```bash
uv add cbitstruct
uv add --dev pytest
```

Expected: both commands succeed; `pyproject.toml`'s `[project.dependencies]` gains `cbitstruct`, and `[dependency-groups].dev` gains `pytest`. `uv.lock` is updated automatically.

- [ ] **Step 2: Add pytest `pythonpath` config so `tests/` can import the top-level `zephyr` package**

Open `pyproject.toml` and add this section (anywhere after `[project]`, e.g. at the end of the file):

```toml
[tool.pytest.ini_options]
pythonpath = ["."]
```

- [ ] **Step 3: Verify the dependency installs and imports cleanly**

Run: `uv run python -c "import cbitstruct; print('cbitstruct OK')"`
Expected output: `cbitstruct OK`

- [ ] **Step 4: Verify pytest runs (no tests exist yet, should report 0 collected without error)**

Run: `uv run pytest tests/ -v`
Expected: exits with `no tests ran` / collected 0 items (not an import or config error). If `tests/` doesn't exist yet, create an empty `tests/` directory first so pytest doesn't error on a missing path — this will be populated in Task 2.

---

### Task 2: Vendor `zephyr/utilities.py` + unit tests

**Files:**
- Create: `zephyr/__init__.py` (empty placeholder for now — populated fully in Task 5)
- Create: `zephyr/utilities.py`
- Test: `tests/test_zephyr_utilities.py`

**Interfaces:**
- Produces: `zephyr.utilities.crc8(payload: Sequence[int]) -> int`, `zephyr.utilities.reverse_bits8(seq: Sequence[int]) -> list[int]`, `zephyr.utilities.date2stamp_cached(year: int, month: int, day: int) -> float`. These are consumed by `zephyr/protocol.py` in Task 3.

- [ ] **Step 1: Create the `zephyr` package directory with a placeholder `__init__.py`**

Create `zephyr/__init__.py`:

```python
"""BioHarness interface — adapted from labstreaminglayer/App-Zephyr (GPL-2.0).

Source: https://github.com/labstreaminglayer/App-Zephyr
"""
```

(This file is extended in Task 5 once `interface.py` exists. Leaving it minimal for now lets `zephyr.utilities` be imported standalone without pulling in files that don't exist yet.)

- [ ] **Step 2: Write the failing tests**

Create `tests/test_zephyr_utilities.py`:

```python
from zephyr.utilities import crc8, reverse_bits8


def test_crc8_empty_payload():
    assert crc8([]) == 0


def test_crc8_single_byte():
    assert crc8([0x0B]) == 32
    assert crc8([1]) == 94


def test_crc8_multi_byte():
    assert crc8([1, 2, 3]) == 216


def test_reverse_bits8():
    assert reverse_bits8([0b10000000, 0b00001111, 0xFF, 0x00]) == [1, 240, 255, 0]
```

- [ ] **Step 3: Run tests to verify they fail (module doesn't exist yet)**

Run: `uv run pytest tests/test_zephyr_utilities.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'zephyr.utilities'`

- [ ] **Step 4: Create `zephyr/utilities.py`**

Vendored from `labstreaminglayer/App-Zephyr`, `core/utilities.py`, unchanged except for the added header comment:

```python
"""Small utilities needed to implement the BHT protocol.

Vendored from labstreaminglayer/App-Zephyr (GPL-2.0), core/utilities.py,
unchanged except for this header.
Source: https://github.com/labstreaminglayer/App-Zephyr
"""

import time
import datetime
import functools

__all__ = ['crc8', 'reverse_bits8', 'date2stamp_cached', 'debug_unpacker']


def crc8_slow(payload):
    """Calculate CRC8 for the given payload sequence (slow method).  This is
    not a standard CRC8 but BHT-specific."""
    crc = 0
    for b in payload:
        crc ^= int(b)
        for bit in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0x8C
            else:
                crc = (crc >> 1)
    return crc


def reverse_bits8_slow(n):
    """Reverse the bits in a byte."""
    return int('{:08b}'.format(n)[::-1], 2)


# pre-calculated lookup table for the fast CRC8 function below
CRC_LUT = [crc8_slow([b]) for b in range(256)]

# pre-calculated lookup table to reverse the bits of a byte
REVERSE_BITS_LUT = [reverse_bits8_slow(b) for b in range(256)]


def crc8(payload):
    """Calc a CRC8 of the given payload sequence (using a lookup table, i.e.,
    fast). This is not a standard CRC8 but BHT-specific."""
    accum = 0
    for b in payload:
        accum = CRC_LUT[accum ^ b]
    return accum


def reverse_bits8(seq):
    """Reverse bits in a sequence of bytes using a lookup table."""
    return [REVERSE_BITS_LUT[b] for b in seq]



@functools.lru_cache(maxsize=5)
def date2stamp_cached(year, month, day):
    """Convert year, month, and day into a unix timestamp."""
    dt = datetime.datetime(year=year, month=month, day=day)
    stamp = time.mktime(dt.timetuple())
    return stamp


def debug_unpacker(unpacker, datadict):
    """Helper function to debug the bit patterns read by a cbitstruct unpacker.
    Use an unpacker (e.g., accelerometry), and stick in a data dict, then compare
    the resulting bit pattern vs the table in the spec. Use values such as 0xFFFF
    or 0xFFFF-2 to see where the different bits of a value land.
    """
    # use an unpacker put your bits here
    packed = reverse_bits8(unpacker.pack(datadict))
    # print the bytes
    print(' '.join([f'{k:02d} {v:08b}\n' for k, v in enumerate(packed)]))
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_zephyr_utilities.py -v`
Expected: 4 passed

---

### Task 3: Vendor `zephyr/protocol.py` + unit tests

**Files:**
- Create: `zephyr/protocol.py`
- Test: `tests/test_zephyr_protocol.py`

**Interfaces:**
- Consumes: `zephyr.utilities.crc8`, `zephyr.utilities.reverse_bits8`, `zephyr.utilities.date2stamp_cached` (from Task 2).
- Produces: `zephyr.protocol.Message`, `MC` (MessageConstants), `MI` (MessageIDs), `encode_message(msg) -> bytes`, `decode_bytestream(stream) -> Generator[Message]`, `decode_message(msgid, payload, fin) -> Message`, `periodic_messages`, `transmit_state2data_packet`, `get_unit(param) -> str | None`, and the per-modality message classes (`ECGWaveformMessage`, `BreathingWaveformMessage`, `Accelerometer100MgWaveformMessage`, `AccelerometerWaveformMessage`, `RtoRMessage`, `EventMessage`, `GeneralDataMessage`, `SummaryDataMessageV2`, `SummaryDataMessageV3`). These are consumed by `zephyr/interface.py` (Task 5) and `zephyr_stream.py` (Task 6).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_zephyr_protocol.py`. The test vectors below (encoded bytes, CRC values, and the 88-byte ECG payload) were generated and verified by actually running the vendored encode/decode logic — they are not hand-derived guesses.

```python
import time
import datetime

import pytest

from zephyr.protocol import Message, MC, MI, encode_message, decode_bytestream, decode_message


def _byte_iter(data: bytes):
    for b in data:
        yield b


def test_encode_message_no_payload():
    msg = Message(MI.GetSerialNumber, [])
    raw = encode_message(msg)
    assert list(raw) == [MC.STX, MI.GetSerialNumber, 0, 0, MC.ETX]


def test_encode_message_with_payload():
    msg = Message(MI.SetECGWaveformPacketTransmitState, [1])
    raw = encode_message(msg)
    assert list(raw) == [MC.STX, MI.SetECGWaveformPacketTransmitState, 1, 1, 94, MC.ETX]


def test_round_trip_no_payload():
    msg = Message(MI.GetSerialNumber, [])
    raw = encode_message(msg)
    decoded = next(decode_bytestream(_byte_iter(raw)))
    assert decoded.msgid == MI.GetSerialNumber
    assert decoded.payload == []
    assert decoded.fin == MC.ETX


def test_round_trip_with_payload():
    msg = Message(MI.SetECGWaveformPacketTransmitState, [1])
    raw = encode_message(msg)
    decoded = next(decode_bytestream(_byte_iter(raw)))
    assert decoded.msgid == MI.SetECGWaveformPacketTransmitState
    assert decoded.payload == [1]


def test_round_trip_ack_fin():
    msg = Message(MI.GetSerialNumber, [], fin=MC.ACK)
    raw = encode_message(msg)
    decoded = next(decode_bytestream(_byte_iter(raw)))
    assert decoded.fin == MC.ACK


def test_corrupted_crc_is_dropped():
    """decode_bytestream silently discards messages with a bad CRC instead
    of raising -- important because a flaky Bluetooth link will produce
    corrupted bytes in practice, and the caller should keep going, not crash."""
    msg = Message(MI.GetSerialNumber, [])
    raw = bytearray(encode_message(msg))
    raw[-2] = (raw[-2] + 1) % 256  # corrupt the CRC byte
    decoded = list(decode_bytestream(_byte_iter(bytes(raw))))
    assert decoded == []


# --- ECG waveform decoding: the hard part (bit-packed 10-bit samples) ---
# This 88-byte payload was constructed and verified against the real
# vendored bit-packing logic: seq_no=7, date=2024-06-15, msec=123456,
# and 63 waveform samples built from two sources: 15 full 4-value chunks
# with raw (pre-shift) values 512..618-ish, and one partial 3-value tail
# chunk with raw values [512, 550, 600].
ECG_PAYLOAD_HEX = (
    "07e807060f40e20100000628e080041668e0810826a8e0820c36e8e083104628e18414"
    "5668e1851866a8e1861c76e8e187208628e288249668e28928a6a8e28a2cb6e8e28b30"
    "c6086080020e486081061e886082009a8825"
)


def test_decode_ecg_waveform_message():
    payload = bytes.fromhex(ECG_PAYLOAD_HEX)
    assert len(payload) == 88

    msg = decode_message(MI.ECGWaveformPacket, list(payload), fin=MC.ETX)

    assert msg.seq_no == 7
    assert len(msg.waveform) == 63

    # stamp reconstructs the encoded date/time using the same local-time
    # convention parse_timestamp() uses, so this is deterministic across
    # machines/timezones (both sides use the same local mktime() call).
    expected_date = datetime.datetime(2024, 6, 15)
    expected_stamp = time.mktime(expected_date.timetuple()) + 123456 * 0.001
    assert msg.stamp == pytest.approx(expected_stamp)

    # first 8 waveform samples: raw shifted 10-bit values 512..519 ->
    # (raw - 512) * 0.025 mV
    expected_first8 = [round((v - 512) * 0.025, 6) for v in range(512, 520)]
    assert [round(v, 6) for v in msg.waveform[:8]] == expected_first8

    # last 3 (partial-chunk tail) samples: raw [512, 550, 600]
    expected_tail = [round((v - 512) * 0.025, 6) for v in (512, 550, 600)]
    assert [round(v, 6) for v in msg.waveform[-3:]] == expected_tail
```

- [ ] **Step 2: Run tests to verify they fail (module doesn't exist yet)**

Run: `uv run pytest tests/test_zephyr_protocol.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'zephyr.protocol'`

- [ ] **Step 3: Create `zephyr/protocol.py`**

Vendored from `labstreaminglayer/App-Zephyr`, `core/protocol.py`, unchanged except for the added header comment (only the docstring/import block differs from upstream; everything below `import cbitstruct as bitstruct` is byte-for-byte identical to upstream):

```python
"""Protocol definitions for Zephyr BioHarness and byte stream encoding/decoding
logic. This implements only a fraction of the device functionality as needed for
data streaming.

Vendored from labstreaminglayer/App-Zephyr (GPL-2.0), core/protocol.py,
unchanged except for this header.
Source: https://github.com/labstreaminglayer/App-Zephyr
"""

import enum
import math
import functools
import logging
import cbitstruct as bitstruct

from .utilities import crc8, reverse_bits8, date2stamp_cached

__all__ = ['MessageConstants', 'Message', 'MC', 'MI', 'encode_message',
           'decode_bytestream', 'periodic_messages', 'transmit_state2data_packet',
           'StreamingMessage', 'GeneralDataMessage', 'SummaryDataMessageV2',
           'SummaryDataMessageV3', 'WaveformMessage', 'ECGWaveformMessage',
           'BreathingWaveformMessage', 'Accelerometer100MgWaveformMessage',
           'AccelerometerWaveformMessage', 'RtoRMessage', 'EventMessage',
           'get_unit']

logger = logging.getLogger(__name__)


class MessageConstants(enum.IntEnum):
    """Generic constants used in BHT framing protocol."""

    # start of text (first byte in a msg)
    STX = 0x02
    # end of text (last byte in a msg)
    ETX = 0x03
    # acknowledged
    ACK = 0x06
    # not acknowledged
    NAK = 0x15


class MessageIDs(enum.IntEnum):
    """Various message IDs needed to implement functionality of this interface."""

    # --- periodic data packets sent by the device (once enabled) ---

    GeneralDataPacket = 0x20
    BreathingWaveformPacket = 0x21
    ECGWaveformPacket = 0x22
    RtoRPacket = 0x24
    AccelerometerPacket = 0x25
    BluetoothDeviceDataPacket = 0x27
    ExtendedDataPacket = 0x28
    Accelerometer100MgPacket = 0x2A
    SummaryDataPacket = 0x2B
    EventPacket = 0x2C
    LoggingDataPacket = 0x3F
    LiveLogAccessDataPacket = 0x60

    # keepalive message
    Lifesign = 0x23

    # --- commands ---

    # toggling various data streams
    SetGeneralDataPacketTransmitState = 0x14
    SetBreathingWaveformPacketTransmitState = 0x15
    SetECGWaveformPacketTransmitState = 0x16
    SetRtoRDataPacketTransmitState = 0x19
    SetAccelerometerPacketTransmitState = 0x1E
    SetAccelerometer100mgPacketTransmitState = 0xBC
    SetExtendedDataPacketTransmitState = 0xB8
    SetSummaryDataPacketUpdateRate = 0xBD

    # queries
    GetRTCDateTime = 0x08
    GetBootSoftwareVersion = 0x09
    GetApplicationSoftwareVersion = 0x0A
    GetSerialNumber = 0x0B
    GetHardwarePartNumber = 0x0C
    GetBootloaderPartNumber = 0x0D
    GetApplicationPartNumber = 0x0E
    GetUnitMACAddress = 0x12
    GetUnitBluetoothFriendlyName = 0x17
    GetBluetoothUserConfig = 0xA3
    GetBTLinkConfig = 0xA5
    GetBioHarnessUserConfig = 0xA7
    GetBatteryStatus = 0xAC
    GetAccelerometerAxisMapping = 0xB5
    GetAlgorithmConfig = 0xB7
    GetROGSettings = 0x9C
    GetSubjectInfoSettings = 0xBF
    GetRemoteMACAddressAndPIN = 0xD1
    GetNetworkID = 0x11
    GetRemoteDeviceDescription = 0xD4

    # (other device commands not implemented here)


# shorthands
MC = MessageConstants
MI = MessageIDs

# message types that correspond to periodically send (streaming) data
periodic_messages = (
    MI.GeneralDataPacket, MI.BreathingWaveformPacket, MI.ECGWaveformPacket,
    MI.RtoRPacket, MI.AccelerometerPacket, MI.BluetoothDeviceDataPacket,
    MI.ExtendedDataPacket, MI.Accelerometer100MgPacket, MI.SummaryDataPacket,
    MI.EventPacket, MI.LoggingDataPacket, MI.LiveLogAccessDataPacket
)

# a table that maps transmit state change messages to data packet messages
transmit_state2data_packet = {
    MI.SetGeneralDataPacketTransmitState: MI.GeneralDataPacket,
    MI.SetBreathingWaveformPacketTransmitState: MI.BreathingWaveformPacket,
    MI.SetECGWaveformPacketTransmitState: MI.ECGWaveformPacket,
    MI.SetRtoRDataPacketTransmitState: MI.RtoRPacket,
    MI.SetAccelerometerPacketTransmitState: MI.AccelerometerPacket,
    MI.SetAccelerometer100mgPacketTransmitState: MI.Accelerometer100MgPacket,
    MI.SetExtendedDataPacketTransmitState: MI.ExtendedDataPacket,
    MI.SetSummaryDataPacketUpdateRate: MI.SummaryDataPacket
}

# unit map needed for LSL metadata
parameter_units = {
    'activity': 'g',
    'activity_unreliable': 'binary',
    'avg_rate_of_force_development': 'N/s',
    'avg_step_impulse': 'Ns',
    'avg_step_period': 'seconds',
    'battery_percent': 'percent',
    'battery_voltage': 'Volts',
    'bound_count': 'count',
    'br_amplitude_high': 'binary',
    'br_amplitude_low': 'binary',
    'br_amplitude_variance_high': 'binary',
    'breathing_rate_confidence': 'percent',
    'breathing_wave_amplitude': 'unnormalized',
    'breathing_wave_noise': 'unnormalized',
    'button_pressed': 'binary',
    'device_internal_temp': 'degrees C',
    'device_worn_confidence': 'normalized',
    'ecg_amplitude': 'Volts',
    'ecg_noise': 'Volts',
    'estimated_core_temp_unreliable': 'binary',
    'estimated_core_temperature': 'degrees C',
    'external_sensors_connected': 'binary',
    'gsr': 'nanosiemens',
    'heart_rate': 'BPM',
    'heart_rate_confidence': 'percent',
    'heart_rate_is_low_quality': 'binary',
    'heart_rate_unreliable': 'binary',
    'heart_rate_variability': 'ms',
    'hrv_unreliable': 'binary',
    'impact_count3g': 'count',
    'impact_count7g': 'count',
    'impulse_load': 'Ns',
    'jump_count': 'count',
    'last_jump_flight_time': 'seconds',
    'lat_degrees': 'degrees',
    'lat_minutes': 'minutes',
    'lateral_accel_min': 'g',
    'lateral_accel_peak': 'g',
    'link_quality': 'percent',
    'long_degrees': 'degrees',
    'long_minutes': 'minutes',
    'not_fitted_to_garment': 'binary',
    'peak_accel_phi': 'degrees',
    'peak_accel_theta': 'degrees',
    'peak_acceleration': 'g',
    'physio_monitor_worn': 'binary',
    'posture': 'degrees',
    'posture_unreliable': 'binary',
    'qual_indication': 'binary',
    'resp_rate_high': 'binary',
    'resp_rate_low': 'binary',
    'respiration_rate': 'BPM',
    'respiration_rate_unreliable': 'binary',
    'resting_state_detected': 'binary',
    'rssi': 'dB',
    'run_step_count': 'count',
    'sagittal_accel_min': 'g',
    'sagittal_accel_peak': 'g',
    'skin_temperature': 'degrees C',
    'skin_temperature_unreliable': 'binary',
    'system_confidence': 'percent',
    'tx_power': 'dBm',
    'ui_button_pressed': 'binary',
    'usb_power_connected': 'binary',
    'vertical_accel_min': 'g',
    'vertical_accel_peak': 'g',
    'walk_step_count': 'count'
}


def get_unit(param):
    """Get the unit for a named parameter."""
    return parameter_units.get(param, None)


@functools.lru_cache(10)
def make_sequence_unpacker(vals_per_chunk, is_signed=False, bits_per_val=10):
    """Create a callable that can be used to unpack bits that are packed using
    the BHT bit-packing scheme into a seequence of ints.

    Args:
        vals_per_chunk: number of values in a data chunk
        is_signed: whether the values are stored as 2's complement signed integers
          (or the special value 'shift', which uses a shift by 1/2 the range)
        bits_per_val: the number of bits used to store each successive value

    Returns: a list of decoded numbers
    """
    bitfmt = f'<{"s" if is_signed == True else "u"}{bits_per_val}' * vals_per_chunk
    unpacker = bitstruct.compile(bitfmt)
    if is_signed == 'shift':
        return lambda seq: [v - 2**(bits_per_val - 1) if v != 0 else math.nan
                            for v in unpacker.unpack(bytes(reverse_bits8(seq)))]
    else:
        return lambda seq: unpacker.unpack(bytes(reverse_bits8(seq)))


def make_gps_pos_unpacker():
    """Create a callable that can be used to unpack a GPS position data structure
    from its compressed representation."""
    layout = {
        'lat_degrees': 'u7',
        'lat_minutes': 'u6',
        'lat_decimal_minutes': 'u14',
        'lat_dir': 's1',
        'long_degrees': 'u8',
        'long_minutes': 'u6',
        'long_decimal_minutes': 'u14',
        'long_dir': 's1',
        'qual_indication': 'u1',
        'altitude': 'u15',
        'horz_dilution_of_precision': 'u6'
    }
    fmt = '<' + ''.join(layout.values())
    names = list(layout.keys())
    unpacker = bitstruct.compile(fmt, names=names)
    # bits for each byte need to be reversed since the bit-packing scheme shifts
    # in remaining bits from the previous value starting from the least-significant
    # bit
    return lambda seq: unpacker.unpack(bytes(reverse_bits8(seq)))


def make_accelerometry_unpacker():
    """Create a callable that can be used to unpack an accelerometry data
    structure from its compressed representation."""
    mapping = {
        'impulse_load': 'u20',  # Ns
        'walk_step_count': 'u18',
        'run_step_count': 'u18',
        'bound_count': 'u10',
        'jump_count': 'u10',
        'impact_count3g': 'u10',
        'impact_count7g': 'u10',
        'avg_rate_of_force_development': 'u12',
        'avg_step_impulse': 'u10',
        'avg_step_period': 'u10',
        'last_jump_flight_time': 'u8',
        'peak_accel_phi': 'u8',  # 0...180
        'peak_accel_theta': 's10',  # -179...180
    }
    fmt = '<' + ''.join(mapping.values())
    names = list(mapping.keys())
    unpacker = bitstruct.compile(fmt, names=names)
    # decode with bit reversal
    return lambda seq: unpacker.unpack(bytes(reverse_bits8(seq)))


def parse_num(encoded, signed, *, inval=None, num_bytes=None):
    """Parse a sequence of bytes into a number

    Args:
        encoded: sequence of ints or bytes
        signed: whether this is a signed value or not
        inval: optionally a number that represents invalid data
        num_bytes: number of bytes to extract from encoded (if not provided,
          all is used)

    Returns:
        the value or NaN if matching the invalid code
    """
    # optionally deduce num_bytes
    if num_bytes is None:
        num_bytes = len(encoded)
        if num_bytes > 4:
            raise ValueError("num_bytes not specified")
    # extract from bytes
    num = 0
    for val in reversed(encoded[:num_bytes]):
        num = num*256 + int(val)
    # replace by nan if matching invalid
    if inval is not None and num == inval:
        num = math.nan
    # convert to two's complement
    if signed and encoded[num_bytes-1] > 127:
        num -= 2**(8*num_bytes)
    return num


def parse_timestamp(encoded):
    """Parse a bytes-encoded UNIX timestamp."""
    year = parse_num(encoded[0:2], False)
    month, day = encoded[2:4]
    msec = parse_num(encoded[4:8], False)
    stamp = date2stamp_cached(year, month, day) + msec * 0.001
    return stamp


class Message:
    """A message that can be exchanged with the device (sent or received)."""
    def __init__(self, msgid, payload=(), fin=MC.ETX):
        self.msgid = msgid
        if not isinstance(payload, (list, tuple, bytes)):
            raise TypeError("payload must be a list, tuple, or bytes.")
        self.payload = payload
        self.fin = fin

    @classmethod
    def assert_length(cls, payload, expected_len, at_least=False):
        """Check if the length matches (or exceeds) the given expected length."""
        if (at_least and len(payload) < expected_len) or (not at_least and len(payload) != expected_len):
            raise AssertionError(f"{cls.__name__} requires at least {expected_len} "
                                 f"bytes of payload, but got {len(payload)}.")

    def payload_str(self, encoding='utf-8'):
        """Get the payload as a string."""
        return bytes(self.payload).decode(encoding)

    def ensure_fin_ok(self):
        """Checks if fin was OK, and otherwise raises an error"""
        if self.fin not in (MC.ACK, MC.ETX):
            raise RuntimeError(f"Error invoking {MI(self.msgid).name}: {self}")

    def as_dict(self):
        """Get the content as a dictionary."""
        return {k: v for k, v in self.__dict__.items()
                if not k.startswith('_') and k not in ('msgid', 'payload', 'fin')}

    def __str__(self):
        """Render a human-readable string."""
        content = ', '.join([f'{k}={v}' for k, v in self.__dict__.items() if not k.startswith('_')])
        return f'{self.__class__.__name__}({content})'


class StreamingMessage(Message):
    """Base class for messages that have a sequence num and time stamp."""
    def __init__(self, msgid, payload, fin=MC.ETX):
        self.assert_length(payload, 9, at_least=True)
        super().__init__(msgid, payload, fin)
        self.seq_no = payload[0]
        self.stamp = parse_timestamp(payload[1:])


class GeneralDataMessage(StreamingMessage):
    """A general data packet with various slow-changing state."""

    srate = 1.0

    def __init__(self, msgid, payload, fin=MC.ETX):
        self.assert_length(payload, 53)
        super().__init__(msgid, payload, fin)
        self.heart_rate = parse_num(payload[9:11], False, inval=0xFFFF)
        self.respiration_rate = parse_num(payload[11:13], False, inval=0xFFFF) * 0.1
        self.skin_temperature = parse_num(payload[13:15], True, inval=0x8000) * 0.1
        self.posture = parse_num(payload[15:17], True, inval=0x8000)
        self.vmu_activity = parse_num(payload[17:19], False, inval=0xFFFF) * 0.01
        self.peak_acceleration = parse_num(payload[19:21], False, inval=0xFFFF) * 0.01
        self.battery_voltage = parse_num(payload[21:23], False, inval=0xFFFF) * 0.001
        self.breathing_wave_amplitude = parse_num(payload[23:25], False, inval=0xFFFF)
        self.ecg_amplitude = parse_num(payload[25:27], False, inval=0xFFFF) * 0.000001
        self.ecg_noise = parse_num(payload[27:29], False, inval=0xFFFF) * 0.000001
        self.vertical_accel_min = parse_num(payload[29:31], True, inval=0x8000) * 0.01
        self.vertical_accel_peak = parse_num(payload[31:33], True, inval=0x8000) * 0.01
        self.lateral_accel_min = parse_num(payload[33:35], True, inval=0x8000) * 0.01
        self.lateral_accel_peak = parse_num(payload[35:37], True, inval=0x8000) * 0.01
        self.sagittal_accel_min = parse_num(payload[37:39], True, inval=0x8000) * 0.01
        self.sagittal_accel_peak = parse_num(payload[39:41], True, inval=0x8000) * 0.01
        self.system_channel = parse_num(payload[41:43], False)
        self.gsr = parse_num(payload[43:45], False, inval=0xFFFF)
        self.unused1 = parse_num(payload[45:47], False, inval=0xFFFF)
        self.unused2 = parse_num(payload[47:49], False, inval=0xFFFF)
        self.rog = parse_num(payload[49:51], False, inval=0xFFFF)
        self.alarm = parse_num(payload[49:51], False, inval=0xFFFF)
        status = parse_num(payload[51:53], False)
        self.physio_monitor_worn = status & (2**15) > 0
        self.ui_button_pressed = status & (2 ** 14) > 0
        self.heart_rate_is_low_quality = status & (2 ** 13) > 0
        self.external_sensors_connected = status & (2 ** 12) > 0
        self.battery_percent = status & 127


class SummaryDataMessage(StreamingMessage):
    """Common base class for the two versions of the summary data packet."""

    def _decode_status_info(self, status_info):
        """Parse status info word and write into state."""
        self.device_worn_confidence = 1 - (status_info & 3)/3
        self.button_pressed = (status_info & 2**2) > 0
        self.not_fitted_to_garment = (status_info & 2**3) > 0
        self.heart_rate_unreliable = (status_info & 2**4) > 0
        self.respiration_rate_unreliable = (status_info & 2**5) > 0
        self.skin_temperature_unreliable = (status_info & 2**6) > 0
        self.posture_unreliable = (status_info & 2**7) > 0
        self.activity_unreliable = (status_info & 2**8) > 0
        self.hrv_unreliable = (status_info & 2**9) > 0
        self.estimated_core_temp_unreliable = (status_info & 2**10) > 0
        self.usb_power_connected = (status_info & 2**11) > 0
        self.resting_state_detected = (status_info & 2**14) > 0
        self.external_sensors_connected = (status_info & 2**15) > 0


class SummaryDataMessageV2(SummaryDataMessage):
    """A summary data packet with various slow-changing state."""

    srate = 1.0

    def __init__(self, msgid, payload, fin=MC.ETX):
        self.assert_length(payload, 71)
        super().__init__(msgid, payload, fin)
        ver = payload[9]
        assert ver == 2, """Version must be 2."""
        self.heart_rate = parse_num(payload[10:12], False, inval=0xFFFF)
        self.respiration_rate = parse_num(payload[12:14], False, inval=0xFFFF) * 0.1
        self.skin_temperature = parse_num(payload[14:16], True, inval=0x8000) * 0.1
        self.posture = parse_num(payload[16:18], True, inval=0x8000)
        self.activity = parse_num(payload[18:20], False, inval=0xFFFF) * 0.01
        self.peak_acceleration = parse_num(payload[20:22], False, inval=0xFFFF) * 0.01
        self.battery_voltage = parse_num(payload[22:24], False, inval=0xFFFF) * 0.001
        self.battery_percent = parse_num(payload[24:25], False, inval=0xFF)
        self.breathing_wave_amplitude = parse_num(payload[25:27], False, inval=0xFFFF)
        self.breathing_wave_noise = parse_num(payload[27:29], False, inval=0xFFFF)
        self.breathing_rate_confidence = parse_num(payload[29:30], False, inval=0xFF)
        self.ecg_amplitude = parse_num(payload[30:32], False, inval=0xFFFF) * 0.000001
        self.ecg_noise = parse_num(payload[32:34], False, inval=0xFFFF) * 0.000001
        self.heart_rate_confidence = parse_num(payload[34:35], False, inval=0xFF)
        self.heart_rate_variability = parse_num(payload[35:37], False, inval=0xFFFF)
        self.system_confidence = parse_num(payload[37:38], False, inval=0xFF)
        self.gsr = parse_num(payload[38:40], False, inval=0xFFFF)
        self.rog = parse_num(payload[40:42], False, inval=0)
        self.vertical_accel_min = parse_num(payload[42:44], True, inval=0x8000) * 0.01
        self.vertical_accel_peak = parse_num(payload[44:46], True, inval=0x8000) * 0.01
        self.lateral_accel_min = parse_num(payload[46:48], True, inval=0x8000) * 0.01
        self.lateral_accel_peak = parse_num(payload[48:50], True, inval=0x8000) * 0.01
        self.sagittal_accel_min = parse_num(payload[50:52], True, inval=0x8000) * 0.01
        self.sagittal_accel_peak = parse_num(payload[52:54], True, inval=0x8000) * 0.01
        self.device_internal_temp = parse_num(payload[54:56], True, inval=0x8000) * 0.1
        status_info = parse_num(payload[56:58], False, inval=0)
        self._decode_status_info(status_info)
        self.link_quality = parse_num(payload[58:59], False, inval=0xFF)*100/254
        self.rssi = parse_num(payload[59:60], False, inval=0x80)
        self.tx_power = parse_num(payload[60:61], False, inval=0x80)
        self.estimated_core_temperature = parse_num(payload[61:63], False, inval=0xFFFF) * 0.1
        self.aux_adc_chan1 = parse_num(payload[63:65], False, inval=0xFFFF)
        self.aux_adc_chan2 = parse_num(payload[65:67], False, inval=0xFFFF)
        self.aux_adc_chan3 = parse_num(payload[67:69], False, inval=0xFFFF)
        ext_status_info = parse_num(payload[69:71], False, inval=0xFFFF)
        flags_valid = 0 if (ext_status_info & 2**15) > 0 else math.nan
        self.resp_rate_low = (ext_status_info & 2 ** 0) > 0 + flags_valid
        self.resp_rate_high = (ext_status_info & 2 ** 1) > 0 + flags_valid
        self.br_amplitude_low = (ext_status_info & 2 ** 2) > 0 + flags_valid
        self.br_amplitude_high = (ext_status_info & 2 ** 3) > 0 + flags_valid
        self.br_amplitude_variance_high = (ext_status_info & 2 ** 4) > 0 + flags_valid
        self.br_signal_eval_state = (ext_status_info >> 5) & 3 + flags_valid


class SummaryDataMessageV3(SummaryDataMessage):
    """A general data packet with various slow-changing state."""

    srate = 1.0

    # unpacker function for GPS position data
    gps_pos_unpacker = make_gps_pos_unpacker()
    # unpacker for accelerometry data
    accelerometry_unpacker = make_accelerometry_unpacker()

    # noinspection PyUnresolvedReferences
    def __init__(self, msgid, payload, fin=MC.ETX):
        self.assert_length(payload, 71)
        super().__init__(msgid, payload, fin)
        ver = payload[9]
        assert ver == 3, """Version must be 3."""
        self.heart_rate = parse_num(payload[10:12], False, inval=0xFFFF)
        self.respiration_rate = parse_num(payload[12:14], False, inval=0xFFFF) * 0.1
        self.posture = parse_num(payload[14:16], True, inval=0x8000)
        self.activity = parse_num(payload[16:18], False, inval=0xFFFF) * 0.01
        self.peak_acceleration = parse_num(payload[18:20], False, inval=0xFFFF) * 0.01
        self.battery_percent = parse_num(payload[20:21], False)
        self.breathing_wave_amplitude = parse_num(payload[21:23], False, inval=0xFFFF)
        self.ecg_amplitude = parse_num(payload[23:25], False, inval=0xFFFF) * 0.000001
        self.ecg_noise = parse_num(payload[25:27], False, inval=0xFFFF) * 0.000001
        self.heart_rate_confidence = parse_num(payload[27:28], False)
        self.heart_rate_variability = parse_num(payload[28:30], False, inval=0xFFFF)
        self.rog = parse_num(payload[30:32], False, inval=0)
        status_info = parse_num(payload[32:34], False, inval=0)
        self._decode_status_info(status_info)
        self.link_quality = parse_num(payload[34:35], False, inval=0xFF)*100/254
        self.rssi = parse_num(payload[35:36], False, inval=0x80)
        self.tx_power = parse_num(payload[36:37], False, inval=0x80)
        self.estimated_core_temperature = parse_num(payload[37:39], False, inval=0xFFFF) * 0.1
        self.__dict__.update(SummaryDataMessageV3.gps_pos_unpacker(payload[39:49]))
        self.gps_speed = parse_num(payload[49:51], False) & 0x3FFF
        self.__dict__.update(SummaryDataMessageV3.accelerometry_unpacker(payload[51:71]))
        self.avg_rate_of_force_development *= 0.01
        self.avg_step_impulse *= 0.01
        self.avg_step_period *= 0.001
        self.last_jump_flight_time *= 0.01


class WaveformMessage(StreamingMessage):
    """A message that holds a waveform."""

    def __init__(self, msgid, payload, fin, bytes_per_chunk, vals_per_packet, signed):
        """
        Create a new WaveformMessage.

        Args:
            msgid: the message id
            payload: payload bytes
            fin: the finalizer of the message
            bytes_per_chunk: number of bytes per repeating "chunk" in the payload
              (each chunk has the same bit-packing pattern)
            vals_per_packet: total values encoded in packet (needed to identify
              truncated chunks at end of payload)
            signed: whether the values are 2's complement signed (True) or
              unsigned (False), or unsigned but range-shifted ('shift')

        """
        super().__init__(msgid, payload, fin)
        # extract waveform, skipping the seq no & timestamp
        waveform = []
        vals_per_chunk = bytes_per_chunk*4//5  # here: 10-bit values
        unpacker = make_sequence_unpacker(vals_per_chunk, is_signed=signed)
        for ofs in range(9, len(payload), bytes_per_chunk):
            packed = payload[ofs:ofs+bytes_per_chunk]
            # at the end we may have a truncated packet, need to decode fewer
            # values
            if vals_per_packet < vals_per_chunk:
                unpacker = make_sequence_unpacker(vals_per_packet, is_signed=signed)
            vals = unpacker(packed)
            vals_per_packet -= vals_per_chunk
            waveform.extend(vals)
        self.waveform = waveform


class ECGWaveformMessage(WaveformMessage):
    """ECG waveform message."""
    srate = 250

    def __init__(self, msgid, payload, fin):
        self.assert_length(payload, 88)
        super().__init__(msgid, payload, fin, bytes_per_chunk=5,
                         vals_per_packet=63, signed='shift')
        self.waveform = [w*0.025 for w in self.waveform]  # to mV


class BreathingWaveformMessage(WaveformMessage):
    """Breathing (respiration) waveform message."""
    srate = 1000.0/56

    def __init__(self, msgid, payload, fin):
        self.assert_length(payload, 32)
        super().__init__(msgid, payload, fin, bytes_per_chunk=5,
                         vals_per_packet=18, signed='shift')


class AccelerometerWaveformMessage(WaveformMessage):
    """Accelerometer waveform message."""
    srate = 50

    def __init__(self, msgid, payload, fin):
        self.assert_length(payload, 84)
        super().__init__(msgid, payload, fin, bytes_per_chunk=15,
                         vals_per_packet=3*20, signed='shift')
        self.accel_x = self.waveform[::3]
        self.accel_y = self.waveform[1::3]
        self.accel_z = self.waveform[2::3]
        del self.waveform


class Accelerometer100MgWaveformMessage(WaveformMessage):
    """Accelerometer waveform message in units of 0.1g."""
    srate = 50

    def __init__(self, msgid, payload, fin):
        self.assert_length(payload, 84)
        super().__init__(msgid, payload, fin, bytes_per_chunk=15,
                         vals_per_packet=3*20, signed=True)
        waveform = [w*0.1 for w in self.waveform]  # to g
        self.accel_x = waveform[::3]
        self.accel_y = waveform[1::3]
        self.accel_z = waveform[2::3]
        del self.waveform


class RtoRMessage(StreamingMessage):
    srate = 1000.0 / 56

    def __init__(self, msgid, payload, fin):
        self.assert_length(payload, 45)
        super().__init__(msgid, payload, fin)
        # 16-bit values of alternating sign
        self.waveform = [parse_num(payload[ofs:ofs+2], True)
                         for ofs in range(9, len(payload), 2)]


class EventMessage(StreamingMessage):

    # map of known event codes
    event_map = {
        0x0040: 'button press',
        0x0041: 'emergency button press',
        0x0080: 'battery level low',
        0x00C0: 'self test result',
        0x1000: 'ROG change',
        0x1040: 'worn status change',
        0x1080: 'HR reliability change',
        0x10C0: 'fall detected',
        0x1100: 'jump detected',
        0x1140: 'dash detected'
    }

    """A message that holds event codes."""
    def __init__(self, msgid, payload, fin):
        super().__init__(msgid, payload, fin)
        self.event_code = parse_num(payload[9:11], False)
        self.event_string = EventMessage.event_map.get(self.event_code, f'unknown:{self.event_code}')
        # event-specific data (we just store the bytes; see vendor SDK manual
        # for the interpretation)
        self.event_data = payload[11:]


def decode_message(msgid, payload=(), fin=MC.ETX):
    """Decode raw message data into a message object of appropriate type."""
    msgid = MI(msgid)
    if msgid == MI.ECGWaveformPacket:
        return ECGWaveformMessage(msgid, payload, fin)
    elif msgid == MI.Accelerometer100MgPacket:
        return Accelerometer100MgWaveformMessage(msgid, payload, fin)
    elif msgid == MI.AccelerometerPacket:
        return AccelerometerWaveformMessage(msgid, payload, fin)
    elif msgid == MI.BreathingWaveformPacket:
        return BreathingWaveformMessage(msgid, payload, fin)
    elif msgid == MI.EventPacket:
        return EventMessage(msgid, payload, fin)
    elif msgid == MI.GeneralDataPacket:
        return GeneralDataMessage(msgid, payload, fin)
    elif msgid == MI.SummaryDataPacket:
        ver = payload[9]
        if ver == 3:
            return SummaryDataMessageV3(msgid, payload, fin)
        elif ver == 2:
            return SummaryDataMessageV2(msgid, payload, fin)
        else:
            logger.warning("Unsupported summary data packet version.")
    elif msgid == MI.RtoRPacket:
        return RtoRMessage(msgid, payload, fin)
    elif msgid in MI:
        return Message(msgid, payload, fin)
    else:
        raise ValueError("Invalid message id.")


def encode_message(msg):
    """Encode a given message into a bytes object for transmission."""
    msg = bytes([MC.STX, msg.msgid,
                 len(msg.payload), *msg.payload, crc8(msg.payload),
                 msg.fin])
    return msg


def decode_bytestream(stream):
    """Decode a provided bytestream into Message objects; implemented as a
    Generator that yields messages when iterated over."""
    valid_fins = (MC.ETX, MC.ACK, MC.NAK)
    # for each message...
    while True:
        good = True

        # scan for the start of the next message
        while next(stream) != MC.STX:
            pass

        # read and verify message ID
        msgid = next(stream)
        known = msgid in MI.__members__.values()
        if not known:
            logger.info(f"Unknown message ID encountered ({hex(msgid)})")
            good = False

        # read payload length
        payload_len = next(stream)
        if payload_len > 128:
            logger.error(f"Invalid payload length > 128 encountered ({payload_len})")
            # scan to the end of the message
            # (we do this so that we don't lose unnecessary data by skipping
            # a bogus amount of data)
            logger.info("Skipping rest of message.")
            while next(stream) not in valid_fins:
                pass
            continue

        # read payload
        payload = [next(stream) for _ in range(payload_len)]

        # read CRC code
        crc = next(stream)

        # check payload CRC
        valid = crc == crc8(bytes(payload))
        if not valid:
            logger.error("Payload CRC does not match. Discarding message.")
            good = False

        # check for ETX, ACK, or NAK
        fin = next(stream)
        if fin not in valid_fins:
            logger.error(f"Message was not termiated by a valid byte (got: "
                         f"{fin}, expected one of {valid_fins}).")
            good = False

        # parse and emit message
        if good:
            try:
                msg = decode_message(msgid, payload, fin)
                if msg:
                    yield msg
            except Exception as e:
                logger.exception(f"Message with id {msgid} was corrupted: {e}")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_zephyr_protocol.py -v`
Expected: 7 passed

---

### Task 4: Rewrite `zephyr/bluetooth.py` (native Windows RFCOMM transport)

**Files:**
- Create: `zephyr/bluetooth.py`
- Test: `tests/test_zephyr_bluetooth.py`

**Interfaces:**
- Consumes: `zephyr.protocol.encode_message`, `MC`, `MI`, `Message`, `decode_bytestream` (from Task 3).
- Produces: `zephyr.bluetooth.BioharnessIO(address, port=1, lifesign_interval=2, reconnect=True, daemon=False)` — raises `ValueError` if `address` is falsy; otherwise starts a background thread. Has `.shutdown()`, `.enqueue_message(msg)`, `.received_messages` (a `Queue`), and settable `._handle_message` callback (used by `zephyr/interface.py` in Task 5, matching upstream's `self.io._handle_message = self._dispatch_message` pattern).

- [ ] **Step 1: Write the failing test**

Create `tests/test_zephyr_bluetooth.py`:

```python
import pytest

from zephyr.bluetooth import BioharnessIO


def test_requires_address():
    """No device auto-discovery is implemented (see design doc) -- an empty
    address must raise immediately, before any thread/socket is created."""
    with pytest.raises(ValueError):
        BioharnessIO('')
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_zephyr_bluetooth.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'zephyr.bluetooth'`

- [ ] **Step 3: Create `zephyr/bluetooth.py`**

This is a rewrite of upstream's `core/bluetooth.py`. The reconnect loop, message queueing, and life-sign logic are preserved unchanged from upstream (including the `last_lifesign_sent_at = 0` reset after sending, which is upstream's own behavior — not a bug introduced here). What changes: `import bluetooth` (PyBluez) → `import socket` using `socket.AF_BTH`/`socket.BTPROTO_RFCOMM` (Windows-native RFCOMM, no third-party dependency); the `_discover()` method is removed entirely, and `__init__` now requires a non-empty `address` (raises `ValueError` otherwise) instead of falling back to discovery.

```python
"""Bluetooth IO subsystem for the BioHarness (native Windows RFCOMM transport).

Adapted from labstreaminglayer/App-Zephyr (GPL-2.0), core/bluetooth.py.
Source: https://github.com/labstreaminglayer/App-Zephyr

Unlike upstream, which uses PyBluez (unmaintained, no Python 3.10 Windows
wheel), this uses Python's stdlib `socket` module with `socket.AF_BTH`,
which Windows supports natively for Bluetooth Classic RFCOMM sockets. This
requires the device to already be paired in Windows (Settings > Bluetooth
& devices) -- an OS-level pairing/bonding requirement that knowing the MAC
address alone does not satisfy. Device auto-discovery is not implemented;
the caller must supply the device's Bluetooth MAC address.
"""

import time
import logging
import socket
import threading
from queue import Queue

from .protocol import encode_message, MC, MI, Message, decode_bytestream

logger = logging.getLogger(__name__)

__all__ = ['BioharnessIO']


class BioharnessIO:

    def __init__(self, address, port=1, lifesign_interval=2, reconnect=True,
                 daemon=False):
        """Handle message-level communication with a Bioharness device via
        Bluetooth Classic RFCOMM, using Windows' native socket.AF_BTH.

        Args:
            address: the Bluetooth MAC address of the device (required). The
              device must already be paired in Windows Bluetooth settings --
              auto-discovery is not supported.
            port: bluetooth port (typically 1)
            lifesign_interval: life-sign interval in seconds to keep connection
              up
            reconnect: attempt to reconnect on connection failure
            daemon: use a daemon thread
        """
        if not address:
            raise ValueError(
                "A Bluetooth MAC address is required (e.g. "
                "'12:34:56:78:9A:BC'). Auto-discovery is not supported -- "
                "pair the device in Windows Settings > Bluetooth & devices "
                "first, then look up its address there."
            )
        # BT MAC address of device
        self._address = address
        self._port = port
        # whether we want to auto reconnect (eg after out of range)
        self._reconnect = reconnect
        # send "life signs" every this many seconds
        self._lifesign_interval = lifesign_interval
        # queue of Message objects to send to device
        self._send_queue = Queue()
        # queue of Message objects that we got from the device
        self._recv_queue = Queue()
        # set of reply messages that we're awaiting
        self._awaited_replies = {}
        # setting this to True causes the thread to eventually finish
        self._shutdown = False
        # transmission thread
        self._thread = threading.Thread(target=self._run, name='BHT-Xfer')
        self._thread.daemon = daemon
        self._thread.start()

    def shutdown(self):
        """Shut down the service (closes the socket and exits the thread)."""
        if not self._thread.is_alive():
            logger.warning("Already shut down.")
        else:
            logger.info("Shutting down BioHarness link...")
            self._shutdown = True
            self._thread.join()
            logger.info('Done.')

    def enqueue_message(self, msg):
        """Enqueue a new message to be sent to the device."""
        if isinstance(msg, MC) and msg in MC:
            # may pass in just the message identifier if no payload
            msg = Message(msgid=msg)
        self._send_queue.put(msg)

    @property
    def received_messages(self):
        """A queue of received messages that one can read from."""
        return self._recv_queue

    def _run(self):
        """Run function for internal service thread."""
        # reconnect loop
        while not self._shutdown:
            logger.info(f'Connecting to device {self._address}...')
            sock = socket.socket(socket.AF_BTH, socket.SOCK_STREAM,
                                 socket.BTPROTO_RFCOMM)
            try:
                sock.connect((self._address, self._port))
            except IOError as e:
                if self._reconnect:
                    logger.warning("Connection attempt failed (%s), "
                                   "attempting reconnect...", e)
                    time.sleep(1)
                    continue
                else:
                    logger.error("Connection attempt failed (%s), stopping...", e)
                    self._shutdown = True
                    break
            logger.info('Connected; now transferring...')
            try:
                # run transmission loop and decode the resulting byte stream
                for msg in decode_bytestream(self._transmit_loop(sock)):
                    self._handle_message(msg)
            except RuntimeError:
                logger.info(f"Byte stream ended")
            except IOError as e:
                logger.error(f"Encountered IO error {e}")
                logger.info("Attempting to reconnect...")
            finally:
                logger.info('Transmission stopped; closing socket...')
                sock.close()
                logger.info('Socket closed.')

    def _handle_message(self, msg):
        """Handle a received message."""
        logger.debug("Decoded: %s", msg)
        self._recv_queue.put(msg)

    def _transmit_loop(self, sock):
        """Main data transmission loop. This function sends messages that have
        been enqueued via enqueue_msg()."""
        last_lifesign_sent_at = 0
        while not self._shutdown:
            # ensure that we're sending life signs at the appropriate interval
            t = time.time()
            if t - last_lifesign_sent_at > self._lifesign_interval:
                logger.debug("Sending life sign...")
                self._send_message(sock, Message(MI.Lifesign))
                last_lifesign_sent_at = 0

            # send off any new messages from the queue
            while not self._send_queue.empty():
                msg = self._send_queue.get()
                self._send_message(sock, msg)

            # get next data packet
            data = sock.recv(256)
            if data:
                logger.debug('received %d bytes of data (%s)', len(data), data)
            else:
                logger.debug('recv() returned no data.')

            # yield that in form of bytes
            for b in data:
                yield b

    # noinspection PyMethodMayBeStatic
    def _send_message(self, sock, msg):
        """Send a message and optional payload over the given socket."""
        raw = encode_message(msg)
        logger.debug('Sending %s (bytes %s).', msg, raw)
        sock.send(raw)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_zephyr_bluetooth.py -v`
Expected: 1 passed

(This test only exercises the fast validation path before any thread/socket is created — it does not require Bluetooth hardware. There is no automated test for the actual connection logic since no physical BioHarness is available in this environment; see `doc/zephyr.md`, Task 7, for the manual verification steps a user with hardware should run.)

---

### Task 5: Vendor `zephyr/interface.py`, finalize `zephyr/__init__.py`

**Files:**
- Create: `zephyr/interface.py`
- Modify: `zephyr/__init__.py`
- Test: `tests/test_zephyr_package.py`

**Interfaces:**
- Consumes: `zephyr.bluetooth.BioharnessIO` (Task 4), `zephyr.protocol.Message`, `MI`, `periodic_messages`, `transmit_state2data_packet` (Task 3).
- Produces: `zephyr.BioHarness` (re-exported from `zephyr.interface.BioHarness`), the class consumed by `zephyr_stream.py` in Task 6. Public async API: `get_infos()`, `toggle_ecg(handler)`, `toggle_breathing(handler)`, `toggle_accel100mg(handler)`, `toggle_accel(handler)`, `toggle_rtor(handler)`, `toggle_summary(handler, ival=1)`, `toggle_general(handler)`, `toggle_events(handler)`, `shutdown()`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_zephyr_package.py`:

```python
def test_bioharness_importable_from_package_root():
    from zephyr import BioHarness
    assert BioHarness is not None
    assert BioHarness.__name__ == "BioHarness"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_zephyr_package.py -v`
Expected: FAIL with `ImportError: cannot import name 'BioHarness' from 'zephyr'`

- [ ] **Step 3: Create `zephyr/interface.py`**

Vendored from `labstreaminglayer/App-Zephyr`, `core/interface.py`, unchanged except for the added header comment:

```python
"""Main class to interact with the BHT device.

Vendored from labstreaminglayer/App-Zephyr (GPL-2.0), core/interface.py,
unchanged except for this header.
Source: https://github.com/labstreaminglayer/App-Zephyr
"""

import logging
import queue
import asyncio
from concurrent import futures

from .bluetooth import BioharnessIO
from .protocol import Message, MI, periodic_messages, transmit_state2data_packet

logger = logging.getLogger(__name__)


class BioHarness:
    """Main class to interact with a BioHarness device."""

    def __init__(self, address='', *, port=1, timeout=20, loop=None):
        """Create a new BioHarness interface.

        Args:
            address: the bluetooth MAC address of the device, or empty if a
              device should be auto-discovered
            port: optionally the bluetooth port (usually 1)
            timeout: optionally a time out after which async commands expire
            loop: optionally override the event loop from which calls to this
              class are to be made (otherwise the currently running loop is used)

        """
        # dictionary that maps message types to queues of futures that will hold
        # the eventual result (the dictionary itself is immutable)
        self._awaited_messages = {mi: queue.Queue() for mi in MI}
        # dictionary of handlers that are invoked on streaming data packets
        self._streaming_handlers = {mi: None for mi in periodic_messages}
        self._timeout = timeout
        # get the event loop that we're interacting with
        self._loop = loop or asyncio.get_running_loop()
        # the module that does the actual data I/O
        self.io = BioharnessIO(address, port, daemon=True)
        self.io._handle_message = self._dispatch_message

    def shutdown(self):
        """Shut down the link."""
        self.io.shutdown()

    # --- various getters ---

    async def get_serial_number(self):
        """Retrieve the serial number of the device."""
        return (await self._call(MI.GetSerialNumber)).payload_str().strip()

    async def get_boot_software_version(self):
        """Retrieve the boot software version of the device."""
        return (await self._call(MI.GetBootSoftwareVersion)).payload

    async def get_application_software_version(self):
        """Retrieve the application software version of the device."""
        return (await self._call(MI.GetApplicationSoftwareVersion)).payload

    async def get_hardware_part_number(self):
        """Retrieve the hardware part number of the device."""
        return (await self._call(MI.GetHardwarePartNumber)).payload_str()

    async def get_bootloader_part_number(self):
        """Retrieve the bootloader part number of the device."""
        return (await self._call(MI.GetBootloaderPartNumber)).payload_str().strip()

    async def get_application_part_number(self):
        """Retrieve the application part number of the device."""
        return (await self._call(MI.GetApplicationPartNumber)).payload_str()

    async def get_unit_mac_address(self):
        """Retrieve the MAC address of the device."""
        return (await self._call(MI.GetUnitMACAddress)).payload_str()

    async def get_bluetooth_friendly_name(self):
        """Retrieve the friendly name of the device."""
        return (await self._call(MI.GetUnitBluetoothFriendlyName)).payload_str()

    async def get_network_id(self):
        """Retrieve the network ID of the device."""
        return (await self._call(MI.GetNetworkID)).payload_str()

    async def get_infos(self):
        """Get various pieces of queryable information as a dictionary."""
        infos = {
            'serial': self.get_serial_number(),
            'net_id': self.get_network_id(),
            'hw_part_no': self.get_hardware_part_number(),
            'mac_addr': self.get_unit_mac_address(),
            'app_part_no': self.get_application_part_number(),
            'app_sw_version': self.get_application_software_version(),
            'bt_friendly_name': self.get_bluetooth_friendly_name(),
            'boot_sw_ver': self.get_boot_software_version(),
            'bootloader_part_no': self.get_bootloader_part_number(),
        }
        results = await asyncio.gather(*infos.values())
        return {k: v for k, v in zip(infos.keys(), results)}

    # --- switches to enable/disable various kinds of data streams ---

    async def toggle_general(self, handler):
        """Toggle the general data on or off."""
        return await self._toggle_handler(MI.SetGeneralDataPacketTransmitState, handler)

    async def toggle_accel(self, handler):
        """Toggle the accelerometer data on or off."""
        return await self._toggle_handler(MI.SetAccelerometerPacketTransmitState, handler)

    async def toggle_accel100mg(self, handler):
        """Toggle the accelerometer data in units of 100mg on or off."""
        return await self._toggle_handler(MI.SetAccelerometer100mgPacketTransmitState, handler)

    async def toggle_breathing(self, handler):
        """Toggle the breathing data in units on or off."""
        return await self._toggle_handler(MI.SetBreathingWaveformPacketTransmitState, handler)

    async def toggle_ecg(self, handler):
        """Toggle the ECG data on or off."""
        return await self._toggle_handler(MI.SetECGWaveformPacketTransmitState, handler)

    async def toggle_rtor(self, handler):
        """Toggle the R-to-R data on or off."""
        return await self._toggle_handler(MI.SetRtoRDataPacketTransmitState, handler)

    async def toggle_summary(self, handler, ival=1):
        """Toggle the summary data and/or set the transmit and integration interval (in seconds)."""
        # noinspection PyTypeChecker
        return await self._toggle_handler(MI.SetSummaryDataPacketUpdateRate, handler,
                                          payload_on=[ival, 0], payload_off=[0, 0])

    async def toggle_events(self, handler):
        """Toggle the event handler."""
        self._streaming_handlers[MI.EventPacket] = handler
        return True

    # --- internal ---

    async def _toggle_handler(self, msgid, handler=None, payload_on=1, payload_off=0):
        """Enable/disable a handler for a given message id.

        Args:
            msgid: message ID to which we'd like to respond
            handler: the handler to enable, or None to disable
            payload_on: the payload to send if the handler is installed
            payload_off: the payload to send if the handler is removed

        Returns:
            the response message
        """
        try:
            # attempt to enable/disable the data stream (may throw if unsuccessful)
            resp = await self._call(msgid, payload_on if handler else payload_off)
            # update the handler if success
            packet_msg_type = transmit_state2data_packet[msgid]
            self._streaming_handlers[packet_msg_type] = handler
            return resp
        except:
            raise

    async def _call(self, msgid, payload=()):
        """Invoke a remote procedure call asynchronously and return the resulting
        message, throw a RuntimeError if the op failed or a TimeoutError if the
        operation timed out."""
        fut = self._loop.create_future()
        self._awaited_messages[msgid].put(fut)
        self._send(msgid, payload)
        try:
            await asyncio.wait_for(fut, self._timeout)
        except futures.TimeoutError:
            raise TimeoutError(f"Waiting for device response to {MI(msgid).name} timed out.")
        msg = fut.result()
        msg.ensure_fin_ok()
        return msg

    def _send(self, msgid, payload=()):
        """Short-hand to a message with some payload."""
        if not isinstance(payload, (list, tuple, bytes)):
            payload = [payload]
        self.io.enqueue_message(Message(msgid, payload))

    def _dispatch_message(self, msg):
        """Function to dispatch returned messages."""
        logger.debug(f"Received message: %s", msg)
        if msg.msgid in self._streaming_handlers:
            # periodic / streaming data
            handler = self._streaming_handlers[msg.msgid]
            if handler:
                self._loop.call_soon_threadsafe(handler, msg)
            else:
                logger.debug(f'Got {msg.msgid} but no handler is installed; discarding...')
        elif msg.msgid == MI.Lifesign:
            # nothing to do in response to life-sign messages
            pass
        else:
            # assume that this is a response to some command
            queue = self._awaited_messages[msg.msgid]
            if not queue.empty():
                # mark the next result for that queue as done
                fut = queue.get()
                self._loop.call_soon_threadsafe(fut.set_result, msg)
                logger.debug(f'marked future {id(fut)} done.')
            else:
                logger.warning(f"Got unrequested {msg}; discarding.")
```

Note: `BioHarness.__init__`'s `address=''` default here is intentionally kept from upstream at this layer — the actual "address is required" enforcement lives in `zephyr/bluetooth.py`'s `BioharnessIO.__init__` (Task 4), which `BioHarness.__init__` calls into (`self.io = BioharnessIO(address, port, daemon=True)`). `zephyr_stream.py` (Task 6) additionally enforces it at the CLI/argparse level so the error surfaces immediately and clearly, before any connection attempt.

- [ ] **Step 4: Update `zephyr/__init__.py` to export `BioHarness`**

Replace the contents of `zephyr/__init__.py` with:

```python
"""BioHarness interface — adapted from labstreaminglayer/App-Zephyr (GPL-2.0).

Source: https://github.com/labstreaminglayer/App-Zephyr
"""

from .interface import BioHarness

__all__ = ['BioHarness']
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/test_zephyr_package.py -v`
Expected: 1 passed

- [ ] **Step 6: Run the full test suite so far to confirm nothing broke**

Run: `uv run pytest tests/ -v`
Expected: 13 passed (4 from Task 2 + 7 from Task 3 + 1 from Task 4 + 1 from Task 5)

---

### Task 6: `zephyr_stream.py` CLI entry point + doc

**Files:**
- Create: `zephyr_stream.py`
- Create: `doc/zephyr.md`
- Test: `tests/test_zephyr_stream_cli.py`

**Interfaces:**
- Consumes: `zephyr.BioHarness` (Task 5), `zephyr.protocol.*` (Task 3), `pylsl`.
- Produces: a runnable script `zephyr_stream.py` with CLI flags `--address` (required), `--port`, `--stream`, `--streamprefix`, `--loglevel`, `--timeout`, `--localtime`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_zephyr_stream_cli.py`:

```python
import subprocess
import sys
from pathlib import Path

SCRIPT = str(Path(__file__).resolve().parent.parent / "zephyr_stream.py")


def test_help_exits_cleanly_and_lists_address_flag():
    """--help must exit 0 and mention --address, without ever touching
    Bluetooth or pylsl connection logic (argument parsing happens before
    any of that)."""
    result = subprocess.run(
        [sys.executable, SCRIPT, "--help"],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0
    assert "--address" in result.stdout


def test_missing_address_fails_fast_with_nonzero_exit():
    """--address is required (no auto-discovery, see design doc) -- omitting
    it must fail immediately via argparse, not hang trying to connect."""
    result = subprocess.run(
        [sys.executable, SCRIPT, "--stream=ecg"],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode != 0
    assert "--address" in result.stderr
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_zephyr_stream_cli.py -v`
Expected: FAIL — `zephyr_stream.py` doesn't exist, so the subprocess exits nonzero for both tests (the first assertion `result.returncode == 0` fails for the `--help` test).

- [ ] **Step 3: Create `zephyr_stream.py`**

Adapted from upstream's `main.py`. Key differences from upstream, called out inline: (1) imports from `zephyr` instead of `core`; (2) `--address` is `required=True` with no default (upstream defaults to `''` and auto-discovers); (3) argument parsing is factored into `parse_args()` and called *before* the asyncio event loop starts, so `--help` and argument errors exit immediately via argparse's own `SystemExit` with the correct exit code, instead of being silently swallowed by the coroutine's exception handling (upstream's `except SystemExit: asyncio.get_event_loop().stop()` inside `init()` caused the process to always exit 0 regardless of whether argument parsing succeeded — not testable/correct behavior, so this plan does not carry that quirk forward); (4) log format includes a timestamp.

```python
"""Command line interface for streaming Zephyr BioHarness data over LSL.

Adapted from labstreaminglayer/App-Zephyr (GPL-2.0), main.py.
Source: https://github.com/labstreaminglayer/App-Zephyr

Differences from upstream:
  - Uses the `zephyr` package (this project's vendored/adapted BioHarness
    protocol + native Windows Bluetooth transport) instead of `core`.
  - `--address` is required; device auto-discovery is not supported (see
    zephyr/bluetooth.py). Pair the device in Windows Settings > Bluetooth
    & devices first, then look up its MAC address there.
  - Argument parsing happens before the asyncio event loop starts, so
    --help and argument errors exit immediately with the correct exit code.
"""

import argparse
import asyncio
import datetime
import logging

import pylsl

from zephyr import BioHarness
from zephyr.protocol import *

logger = logging.getLogger(__name__)


def add_manufacturer(desc):
    """Add manufacturer into to a stream's desc"""
    acq = desc.append_child('acquisition')
    acq.append_child_value('manufacturer', 'Medtronic')
    acq.append_child_value('model', 'Zephyr BioHarness')


# noinspection PyUnusedLocal
async def enable_ecg(link, nameprefix, idprefix, **kwargs):
    """Enable the ECG data stream. This is the raw ECG waveform."""
    info = pylsl.StreamInfo(nameprefix+'ECG', 'ECG', 1,
                            nominal_srate=ECGWaveformMessage.srate,
                            source_id=idprefix+'-ECG')
    desc = info.desc()
    chn = desc.append_child('channels').append_child('channel')
    chn.append_child_value('label', 'ECG1')
    chn.append_child_value('type', 'ECG')
    chn.append_child_value('unit', 'millivolts')
    add_manufacturer(desc)
    outlet = pylsl.StreamOutlet(info)

    def on_ecg(msg):
        outlet.push_chunk([[v] for v in msg.waveform])

    await link.toggle_ecg(on_ecg)


# noinspection PyUnusedLocal
async def enable_respiration(link, nameprefix, idprefix, **kwargs):
    """Enable the respiration data stream. This is the raw respiration (chest
    expansion) waveform."""
    info = pylsl.StreamInfo(nameprefix+'Resp', 'Respiration', 1,
                            nominal_srate=BreathingWaveformMessage.srate,
                            source_id=idprefix+'-Resp')
    desc = info.desc()
    chn = desc.append_child('channels').append_child('channel')
    chn.append_child_value('label', 'Respiration')
    chn.append_child_value('type', 'EXG')
    chn.append_child_value('unit', 'unnormalized')
    add_manufacturer(desc)
    outlet = pylsl.StreamOutlet(info)

    def on_breathing(msg):
        outlet.push_chunk([[v] for v in msg.waveform])

    await link.toggle_breathing(on_breathing)


# noinspection PyUnusedLocal
async def enable_accel100mg(link, nameprefix, idprefix, **kwargs):
    """Enable the accelerometer data stream. This is a 3-channel stream in units
    of 1 g (earth gravity)."""
    info = pylsl.StreamInfo(nameprefix+'Accel100mg', 'Mocap', 3,
                            nominal_srate=Accelerometer100MgWaveformMessage.srate,
                            source_id=idprefix+'-Accel100mg')
    desc = info.desc()
    chns = desc.append_child('channels')
    for lab in ['X', 'Y', 'Z']:
        chn = chns.append_child('channel')
        chn.append_child_value('label', lab)
        chn.append_child_value('unit', 'g')
        chn.append_child_value('type', 'Acceleration' + lab)
    add_manufacturer(desc)
    outlet = pylsl.StreamOutlet(info)

    def on_accel100mg(msg):
        outlet.push_chunk([[x, y, z] for x, y, z in zip(msg.accel_x, msg.accel_y, msg.accel_z)])

    await link.toggle_accel100mg(on_accel100mg)


# noinspection PyUnusedLocal
async def enable_accel(link, nameprefix, idprefix, **kwargs):
    """Enable the regular accelerometer data stream. This is a 3-channel stream
    with slightly higher res than accel100mg (roughly 2x)."""
    info = pylsl.StreamInfo(nameprefix+'Accel', 'Mocap', 3,
                            nominal_srate=AccelerometerWaveformMessage.srate,
                            source_id=idprefix+'-Accel')
    desc = info.desc()
    chns = desc.append_child('channels')
    for lab in ['X', 'Y', 'Z']:
        chn = chns.append_child('channel')
        chn.append_child_value('label', lab)
        chn.append_child_value('type', 'Acceleration' + lab)
        chn.append_child_value('unit', 'unnormalized')
    add_manufacturer(desc)
    outlet = pylsl.StreamOutlet(info)

    def on_accel(msg):
        outlet.push_chunk([[x, y, z] for x, y, z in zip(msg.accel_x, msg.accel_y, msg.accel_z)])

    await link.toggle_accel(on_accel)


# noinspection PyUnusedLocal
async def enable_rtor(link, nameprefix, idprefix, **kwargs):
    """Enable the RR interval data stream. This has the interval between the
    most recent two ECG R-waves, in ms (held constant until the next R-peak),
    and the sign of the reading alternates with each new R peak."""
    info = pylsl.StreamInfo(nameprefix+'RtoR', 'Misc', 1,
                            nominal_srate=RtoRMessage.srate,
                            source_id=idprefix+'-RtoR')
    desc = info.desc()
    chn = desc.append_child('channels').append_child('channel')
    chn.append_child_value('label', 'RtoR')
    chn.append_child_value('unit', 'milliseconds')
    chn.append_child_value('type', 'Misc')

    add_manufacturer(desc)
    outlet = pylsl.StreamOutlet(info)

    def on_rtor(msg):
        outlet.push_chunk([[v] for v in msg.waveform])

    await link.toggle_rtor(on_rtor)


async def enable_events(link, nameprefix, idprefix, **kwargs):
    """Enable the events data stream. This has a few system events like button
    pressed, battery low, worn status changed."""
    info = pylsl.StreamInfo(nameprefix+'Markers', 'Markers', 1,
                            nominal_srate=0,
                            channel_format=pylsl.cf_string,
                            source_id=idprefix+'-Markers')
    outlet = pylsl.StreamOutlet(info)

    def on_event(msg):
        if kwargs.get('localtime', '1') == '1':
            stamp = datetime.datetime.fromtimestamp(msg.stamp)
        else:
            stamp = datetime.datetime.utcfromtimestamp(msg.stamp)
        timestr = stamp.strftime('%Y-%m-%d %H:%M:%S')
        event_str = f'{msg.event_string}/{msg.event_data}@{timestr}'
        outlet.push_sample([event_str])
        logger.debug(f'event detected: {event_str}')

    await link.toggle_events(on_event)


# noinspection PyUnusedLocal
async def enable_summary(link, nameprefix, idprefix, **kwargs):
    """Enable the summary data stream. This has most of the derived data
    channels in it."""
    # we're delaying creation of these objects until we got data since we don't
    # know in advance if we're getting summary packet V2 or V3
    info, outlet = None, None

    def on_summary(msg):
        nonlocal info, outlet
        content = msg.as_dict()
        if info is None:
            info = pylsl.StreamInfo(nameprefix+'Summary', 'Misc', len(content),
                                    nominal_srate=1,
                                    channel_format=pylsl.cf_float32,
                                    source_id=idprefix+'-Summary')
            desc = info.desc()
            add_manufacturer(desc)
            chns = desc.append_child('channels')
            for key in content:
                chn = chns.append_child('channel')
                chn.append_child_value('label', key)
                unit = get_unit(key)
                if unit is not None:
                    chn.append_child_value('unit', unit)
            outlet = pylsl.StreamOutlet(info)
        outlet.push_sample(list(content.values()))

    await link.toggle_summary(on_summary)


# noinspection PyUnusedLocal
async def enable_general(link, nameprefix, idprefix, **kwargs):
    """Enable the general data stream. This has summary metrics, but fewer than
    the summary stream, plus a handful of less-useful channels."""
    # we're delaying creation of these objects until we got data since we're
    # deriving the channel count and channel labels from the data packet
    info, outlet = None, None

    def on_general(msg):
        nonlocal info, outlet
        content = msg.as_dict()
        if info is None:
            info = pylsl.StreamInfo(nameprefix+'General', 'Misc', len(content),
                                    nominal_srate=1,
                                    channel_format=pylsl.cf_float32,
                                    source_id=idprefix+'-General')
            desc = info.desc()
            add_manufacturer(desc)
            chns = desc.append_child('channels')
            for key in content:
                chn = chns.append_child('channel')
                chn.append_child_value('label', key)
                unit = get_unit(key)
                if unit is not None:
                    chn.append_child_value('unit', unit)
            outlet = pylsl.StreamOutlet(info)
        outlet.push_sample(list(content.values()))

    await link.toggle_general(on_general)


# map of functions that enable various streams and hook in the respective handlers
enablers = {
    'ecg': enable_ecg,
    'respiration': enable_respiration,
    'accel100mg': enable_accel100mg,
    'accel': enable_accel,
    'rtor': enable_rtor,
    'events': enable_events,
    'summary': enable_summary,
    'general': enable_general,
}

# our BioHarness link
link = None


def parse_args():
    """Parse command line arguments. Exits via argparse (correct exit code:
    0 for --help, 2 for a missing/bad argument) before any Bluetooth,
    pylsl, or asyncio setup happens."""
    p = argparse.ArgumentParser(
        description='Stream data from the Zephyr BioHarness over LSL.')
    p.add_argument('--address', required=True,
                   help="Bluetooth MAC address of the device, e.g. "
                        "12:34:56:78:9A:BC. The device must already be "
                        "paired in Windows Settings > Bluetooth & devices "
                        "-- auto-discovery is not supported.")
    p.add_argument('--port', help='Bluetooth port of the device (rarely '
                                  'used).',
                   default=1)
    p.add_argument('--stream', help='Comma-separated list of data to stream (no spaces).'
                                    'Note that using unnecessary streams will '
                                    'likely drain the battery faster.',
                   default=','.join(enablers.keys()))
    p.add_argument('--loglevel', help="Logging level (DEBUG, INFO, WARN, ERROR).",
                   default='INFO', choices=['DEBUG', 'INFO', 'WARN', 'ERROR'])
    p.add_argument('--streamprefix', help='Stream name prefix. This is pre-pended '
                                          'to the name of all LSL streams.',
                   default='Zephyr')
    p.add_argument('--timeout', help='Command timeout. If a command takes longer '
                                     'than this many seconds to succeed or fail, '
                                     'an error is raised and the app exits.',
                   default=20)
    p.add_argument('--localtime', help="Whether event time stamps are in "
                                       "local time (otherwise UTC is assumed).",
                   default='1', choices=['0', '1'])
    return p.parse_args()


async def init(args):
    global link
    try:
        # set up logging
        logging.basicConfig(level=logging.getLevelName(args.loglevel),
                            format='%(asctime)s %(levelname)s: %(message)s')
        logger.info("starting up...")

        # sanity checking
        modalities = args.stream.split(',')
        unknown = set(modalities) - set(enablers.keys())
        if unknown:
            raise ValueError(f"Unknown modalities to stream: {unknown}")

        # connect to bioharness
        link = BioHarness(args.address, port=int(args.port), timeout=int(args.timeout))
        infos = await link.get_infos()
        info_str = '\n'.join([f' * {k}: {v}' for k, v in infos.items()])
        logger.info(f"Device info is:\n{info_str}")
        id_prefix = infos['serial']

        # enable various kinds of streams and install handlers
        logger.info("Enabling streams...")
        for mod in modalities:
            logger.info(f"  enabling {mod}...")
            enabler = enablers[mod]
            await enabler(link, nameprefix=args.streamprefix,
                          idprefix=id_prefix, **vars(args))

        logger.info('Now streaming...')

    except TimeoutError as e:
        logger.error(f"Operation timed out: {e}")
        asyncio.get_event_loop().stop()
    except Exception as e:
        logger.exception(e)
        asyncio.get_event_loop().stop()


if __name__ == "__main__":
    cli_args = parse_args()
    asyncio.ensure_future(init(cli_args))
    loop = asyncio.get_event_loop()
    try:
        loop.run_forever()
    except KeyboardInterrupt:
        logger.info("Ctrl-C pressed.")
    finally:
        if link:
            # noinspection PyUnresolvedReferences
            link.shutdown()
        loop.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_zephyr_stream_cli.py -v`
Expected: 2 passed

- [ ] **Step 5: Create `doc/zephyr.md`**

```markdown
# Zephyr BioHarness — Live LSL Streaming

`zephyr_stream.py` connects to a Zephyr BioHarness over Bluetooth and
streams its physiological data as Lab Streaming Layer (LSL) outlets, so it
can be recorded alongside EEG and this project's task markers. It runs as
its own independent process — start it in a separate terminal before
running `experiment.py` or any of the individual task scripts.

## Setup (once per device)

1. Turn on the BioHarness (button press until the LED blinks/glows orange).
2. Pair it in Windows: **Settings → Bluetooth & devices → Add device →
   Bluetooth**, then select the device (its name starts with `BH`/`BHT`).
   You may be prompted for a PIN — check the device's manual/label (Zephyr
   units commonly use a fixed PIN, but this varies by unit).
3. Note the device's Bluetooth MAC address: **Settings → Bluetooth &
   devices →** click the device **→ More Bluetooth options → Devices**, or
   look it up in Device Manager.

> **Note:** if your BioHarness kit came with a USB cradle/driver (Zephyr's
> BioModule SDK), that connection is *not* used here — it's for offline
> firmware updates, device configuration, and log downloads via the
> vendor's own tools (Zephyr Config Tool, ZUSBUpdater, BioHarness Log
> Downloader), not live streaming. Live streaming always uses the Bluetooth
> Classic (RFCOMM) link that this script implements.

## Running

```bash
uv run python zephyr_stream.py --address=XX:XX:XX:XX:XX:XX
```

The script connects, queries the device, enables the requested streams, and
logs `Now streaming...`. LSL outlets are live at that point — any LSL
recorder (e.g. LabRecorder) can discover and record them. Press Ctrl-C to
stop and disconnect cleanly.

### Options

| Flag | Default | Description |
|---|---|---|
| `--address` | *(required)* | Bluetooth MAC address of the paired device. |
| `--stream` | all | Comma-separated list: `ecg,respiration,accel100mg,accel,rtor,events,summary,general`. |
| `--streamprefix` | `Zephyr` | Prefix for all LSL stream names. |
| `--loglevel` | `INFO` | `DEBUG`, `INFO`, `WARN`, or `ERROR`. |
| `--port` | `1` | Bluetooth RFCOMM port (rarely changed). |
| `--timeout` | `20` | Seconds to wait for a device command to succeed/fail. |
| `--localtime` | `1` | `1` to timestamp device events in local time, `0` for UTC. |

## Emitted LSL streams

* `<prefix>ECG` — raw ECG waveform, mV, 250 Hz, 1 channel.
* `<prefix>Resp` — raw respiration (chest expansion) waveform, ~17.8 Hz.
* `<prefix>Accel100mg` — 3-channel accelerometer, g, 50 Hz.
* `<prefix>Accel` — 3-channel accelerometer, higher precision, unscaled, 50 Hz.
* `<prefix>RtoR` — interval between consecutive ECG R-waves, ms, ~17.8 Hz.
* `<prefix>Markers` — device events (button press, battery low, worn status, etc.) as strings.
* `<prefix>Summary` — ~60-channel derived metrics (heart rate, HRV, respiration rate, etc.) at 1 Hz.
* `<prefix>General` — smaller alternative summary set at 1 Hz.

## Troubleshooting

- **Connection fails immediately or times out:** confirm the device is
  paired in Windows first (see Setup above). A native `socket.AF_BTH`
  RFCOMM connection requires OS-level pairing — the MAC address alone is
  not enough to connect.
- **Works from a phone app but not this laptop:** the BioHarness typically
  holds only one active Bluetooth connection at a time. Disconnect/close
  any phone app connected to the device before connecting from this
  script.
- **`ValueError: Unknown modalities to stream`:** check `--stream` for
  typos; valid values are `ecg,respiration,accel100mg,accel,rtor,events,summary,general`.

## Attribution

The protocol parsing in `zephyr/protocol.py`, `zephyr/utilities.py`, and
`zephyr/interface.py` is vendored with minimal changes from
[`labstreaminglayer/App-Zephyr`](https://github.com/labstreaminglayer/App-Zephyr)
(GPL-2.0). `zephyr/bluetooth.py` is a from-scratch rewrite of the transport
layer using Python's stdlib `socket.AF_BTH` (Windows-native Bluetooth
RFCOMM) instead of upstream's PyBluez dependency, and drops device
auto-discovery in favor of a required `--address` argument.
```

- [ ] **Step 6: Run the full test suite**

Run: `uv run pytest tests/ -v`
Expected: 15 passed (13 from Task 5's Step 6 + 2 from this task's Step 4)

---

### Task 7: Final integration check

**Files:**
- None created/modified — this task is a verification pass over everything built in Tasks 1–6.

**Interfaces:**
- None (verification only).

- [ ] **Step 1: Run the complete test suite one more time from a clean state**

Run: `uv run pytest tests/ -v`
Expected: 15 passed, 0 failed, 0 errors.

- [ ] **Step 2: Run ruff over the new files**

Run: `uv run ruff check zephyr/ zephyr_stream.py tests/`
Expected: `All checks passed!` (if ruff flags anything, fix it and re-run Step 1 to confirm tests still pass).

- [ ] **Step 3: Confirm `zephyr_stream.py --help` output is complete and readable**

Run: `uv run python zephyr_stream.py --help`
Expected: usage text listing `--address` (marked required), `--port`, `--stream`, `--loglevel`, `--streamprefix`, `--timeout`, `--localtime`, each with a description. Read through it once to confirm nothing looks truncated or wrong.

- [ ] **Step 4: Confirm a bad address fails clearly instead of hanging**

Run (replace with a MAC address you know is not paired/in range, or an obviously invalid one): `uv run python zephyr_stream.py --address=00:00:00:00:00:00 --timeout=5`
Expected: within a few seconds, a logged connection failure (`Connection attempt failed ...`) repeating on a reconnect loop — not a silent hang, and not a Python traceback. Press Ctrl-C to stop it.

- [ ] **Step 5: Manual hardware verification (user-performed, outside this plan's automated scope)**

This step cannot be completed in this environment (no physical BioHarness available). Once a real device is paired per `doc/zephyr.md`'s Setup section, the user should run:

```bash
uv run python zephyr_stream.py --address=<real MAC address>
```

and confirm: (a) the log shows device info and `Now streaming...`; (b) an LSL tool (e.g. LabRecorder, or `pylsl.resolve_streams()` from a Python shell) sees the expected outlets (`ZephyrECG`, `ZephyrResp`, etc.); (c) Ctrl-C disconnects cleanly without a traceback.
