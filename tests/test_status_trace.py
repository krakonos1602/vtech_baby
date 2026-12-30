"""Privacy and bounds of the session control trace."""
import struct
import time

from custom_components.vtech_baby.vtech_lan.status_trace import StatusTrace


def test_trace_filters_replies_and_separates_pushes():
    trace = StatusTrace()
    now = time.monotonic()
    trace.record(0x331, b"private", started=now)
    trace.record(0x7F0, b"private", started=now)
    trace.record(0x734, struct.pack("<9i", 23, -1, 73, 900, 50, 3, 25, 42, 1), started=now)
    trace.record(0x714, struct.pack("<ii", 0, 1), started=now)
    trace.record(0x785, bytes(4))
    trace.record(0x714, b"private")
    trace.record(0x1FFF, b"private metadata" + struct.pack("<i", 21))
    rows = trace.snapshot()
    assert len(rows) == 5
    assert rows[0]["offsets"] == {"0": 23, "4": -1, "12": 900, "16": 50, "20": 3, "24": 25}
    assert rows[1]["elapsed_ms"] >= 0 and rows[1]["offsets"]["4"] == 1
    assert rows[2]["kind"] == "push" and rows[2]["offsets"] == {"0": 0}
    assert rows[3]["offsets"] == {}
    assert rows[4]["offsets"] == {"16": 21}
    assert "private" not in repr(rows)


def test_trace_bounds_and_copy():
    trace = StatusTrace()
    for _ in range(130):
        trace.record(0x74F, b"\x01")
    trace.record(0x785, struct.pack("<i", 999))
    rows = trace.snapshot()
    assert len(rows) == 128 and all(row["offsets"] == {} for row in rows)
    rows[-1]["offsets"]["0"] = 1
    assert trace.snapshot()[-1]["offsets"] == {}


def test_temperature_trace_requires_verified_build_and_complete_report():
    trace = StatusTrace()
    value = struct.pack("<3i", 19, 66, 0)
    trace.record(0x7D1, value)
    trace.record(0x7D1, value[:-1], rm5756v2_2218=True)
    trace.record(0x7D1, value, rm5756v2_2218=True)
    for subtype in (5, 12):
        trace.record(0x7AC, struct.pack("<ii", subtype, 123), rm5756v2_2218=True)
    assert [row["offsets"] for row in trace.snapshot()] == [
        {}, {}, {"0": 19, "4": 66, "8": 0}, {"0": 5}, {"0": 12}]
