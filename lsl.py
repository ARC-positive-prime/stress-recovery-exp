"""
Shared Lab Streaming Layer (LSL) trigger sender.

Every task module (mist.py, mist_l5.py, task_switch.py, image_viewing.py,
vas.py, baseline_arithmetic.py) sends integer trigger codes on its own named
outlet. Whether a missing `pylsl` / recorder is fatal is controlled by
config.REQUIRE_LSL:

  - True  (default): raise immediately, naming the stream — a session should
    never silently run without markers being captured.
  - False: warn and continue with triggers dropped, for local development
    without a recorder attached.
"""

from __future__ import annotations

import logging

from config import REQUIRE_LSL


class LSLUnavailableError(RuntimeError):
    pass


class TriggerSender:
    def __init__(self, stream_name: str) -> None:
        self.stream_name = stream_name
        self._outlet = None
        try:
            from pylsl import StreamInfo, StreamOutlet
            info = StreamInfo(stream_name, "Markers", 1, 0, "int32", stream_name)
            self._outlet = StreamOutlet(info)
            logging.info("LSL outlet created: %s", stream_name)
        except Exception as exc:
            if REQUIRE_LSL:
                raise LSLUnavailableError(
                    f"LSL outlet '{stream_name}' could not be created ({exc}). "
                    f"Start your LSL recorder / install pylsl, or set "
                    f"hardware.require_lsl to false in config.json to run "
                    f"without EEG marker capture."
                ) from exc
            logging.warning("LSL unavailable for %s (%s) — triggers will not be sent.", stream_name, exc)

    def send(self, code: int) -> None:
        if self._outlet is not None:
            self._outlet.push_sample([code])
        logging.debug("TRIGGER %s: %d", self.stream_name, code)

    # Alias used with win.callOnFlip elsewhere in the codebase.
    def _send_raw(self, code: int) -> None:
        self.send(code)
