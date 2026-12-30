"""Bounded status observations from the authenticated control channel."""
from __future__ import annotations

import threading
import time
from collections import deque

# (offset in bytes, width, minimum, maximum). Never copy opaque fields, text,
# identifiers, event timestamps, requests or complete payloads.
_FLAG = (0, 4, 0, 1)
_BYTE_ACK = (0, 1, 0, 1)
_REPLIES = {
    0x323: ((4, 1, 0, 3),),
    0x710: ((4, 4, 0, 1),),
    0x714: (_FLAG, (4, 4, 0, 2)),
    0x734: ((0, 4, -50, 100), (4, 4, -1, 9), (12, 4, 0, 3600),
            (16, 4, 0, 100), (20, 4, 0, 5), (24, 4, 0, 100)),
    0x74C: (_FLAG, (4, 4, -500, 1000), (8, 4, -500, 1000)),
    0x75B: (_FLAG,),
    0x793: ((4, 4, 0, 6),),
    0x7A1: ((0, 1, 0, 3),),
    0x7A5: ((0, 4, 0, 100), (4, 4, 0, 1)),
    0x7A9: ((0, 4, 0, 100), (4, 4, 0, 1), (8, 4, 0, 1)),
    0x7B1: (_FLAG,),
    0x7C7: tuple((i, 1, 0, 255) for i in range(4)),
    **dict.fromkeys((0x712, 0x716, 0x732, 0x736, 0x74E, 0x7B3), (_FLAG,)),
    **dict.fromkeys((0x7A3, 0x7A7, 0x7D5), (_BYTE_ACK,)),
}
_PUSHES = {
    0x738: ((0, 4, -50, 100), (8, 4, 0, 2)),
    0x74F: (_FLAG,),
    0x785: (_FLAG,),
    0x7AC: ((0, 4, 0, 21), (4, 4, -1, 3600)),
    0x1FFF: ((16, 4, 0, 255),),
}


class StatusTrace:
    """One per session. Elapsed times include local scheduling and transport."""

    def __init__(self) -> None:
        self._start = time.monotonic()
        self._rows: deque[dict] = deque(maxlen=128)
        self._lock = threading.Lock()

    def record(self, code: int, payload: bytes, *, started: float | None = None,
               rm5756v2_2218: bool = False) -> None:
        push = started is None
        fields = (_PUSHES if push else _REPLIES).get(code)
        if push and code == 0x7D1 and rm5756v2_2218 and len(payload) == 12:
            fields = ((0, 4, -50, 100), (4, 4, -58, 212), (8, 4, 0, 2))
        if push and code == 0x7AC and int.from_bytes(payload[:4], "little") in (5, 12):
            fields = (_PUSHES[0x7AC][0],)  # Only the subtype is known.
        if fields is None and not push:
            return
        values = {}
        for offset, width, low, high in fields or ():
            if offset + width <= len(payload):
                value = int.from_bytes(payload[offset:offset + width], "little", signed=width == 4)
                if low <= value <= high:
                    values[str(offset)] = value
        with self._lock:
            now = time.monotonic()
            row = {"ms": round((now - self._start) * 1000), "kind": "push" if push else "reply",
                   "code": hex(code), "size": len(payload), "offsets": values}
            if started is not None:
                row["elapsed_ms"] = round((now - started) * 1000)
            self._rows.append(row)

    def snapshot(self) -> list[dict]:
        """Rows are immutable after insertion. Return detached copies."""
        with self._lock:
            return [dict(row, offsets=row["offsets"].copy()) for row in self._rows]
