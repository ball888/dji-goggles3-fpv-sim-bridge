"""Pure stdout parsing for the upstream launcher.

Two public functions, both import-safe (NO subprocess / USB / network / file I/O
at import or call time):

    parse_stats_line(line)  -> dict | None   -- the per-second "send ... Mbit/s"
                                                stats line, or a "[goggles] rx"
                                                receiver line.
    classify_line(line)     -> dict | None   -- a status / connection / log event
                                                for milestone, connection and
                                                error lines.

Design rules (CONTRACT "Backend: stdout lines to parse"):
  * Regex PER FIELD, never a positional split.  Fields may be missing, reordered
    or truncated across launcher versions; tolerate all of it and never raise.
  * parse_stats_line always returns the full stats payload shape (every contract
    key present, missing ones ``None``) so the frontend can merge partial lines,
    or ``None`` when the line is not a stats line / carries no numeric field.
  * classify_line returns ``{"event": <name>, "payload": {...}}`` or ``None``.
    ``event`` is one of "status", "connection", "log".  It returns ``None`` for
    stats / rx lines (those belong to parse_stats_line) so a caller can try
    parse_stats_line first, then classify_line.
"""

from __future__ import annotations

import re
from typing import Optional

__all__ = ["parse_stats_line", "classify_line", "STATS_KEYS"]

# Every key of the `stats` event payload (CONTRACT "Events").  Always present.
STATS_KEYS = (
    "send_fps",
    "shown_fps",
    "bitrate_mbps",
    "keys",
    "dropped",
    "late_dropped",
    "decode_us",
    "lat_p50_ms",
    "lat_p95_ms",
    "rx_fps",
)

# --- per-field patterns (applied independently, order-insensitive) -----------
_NUM = r"[-+]?\d+(?:\.\d+)?"

# "send 45.0 fps" (instantaneous), NOT "send  41.6 fps avg".
_RE_SEND_FPS = re.compile(r"send\s+(" + _NUM + r")\s*fps(?!\s*avg)", re.I)
_RE_SEND_FPS_AVG = re.compile(r"send\s+(" + _NUM + r")\s*fps\s*avg", re.I)
# "shown 45.3 fps" (fps form, not the "shown 1244 dropped" frame count).
_RE_SHOWN_FPS = re.compile(r"shown\s+(" + _NUM + r")\s*fps", re.I)
# "[goggles] rx 44.9 fps" (also plain "rx 44.9 fps").
_RE_RX_FPS = re.compile(r"\brx\s+(" + _NUM + r")\s*fps", re.I)
_RE_BITRATE = re.compile(r"(" + _NUM + r")\s*Mbit/s", re.I)
_RE_KEYS = re.compile(r"\bkeys\s+(\d+)", re.I)
_RE_LATE_DROPPED = re.compile(r"late-dropped\s+(\d+)", re.I)
# "dropped 0" but NOT the "dropped" inside "late-dropped".
_RE_DROPPED = re.compile(r"(?<!late-)\bdropped\s+(\d+)", re.I)
_RE_DECODE_US = re.compile(r"decode\s+(\d+)\s*us", re.I)
_RE_LAT = re.compile(r"lat\s+p50\s+(" + _NUM + r")\s+p95\s+(" + _NUM + r")\s*ms", re.I)

# A line is a candidate stats line if it mentions the bitrate unit.
_RE_HAS_MBIT = re.compile(r"Mbit/s", re.I)


def _f(match) -> Optional[float]:
    if not match:
        return None
    try:
        return float(match.group(1))
    except (TypeError, ValueError):
        return None


def _i(match) -> Optional[int]:
    if not match:
        return None
    try:
        return int(match.group(1))
    except (TypeError, ValueError):
        return None


def parse_stats_line(line: str) -> Optional[dict]:
    """Parse a stats line (``send ... Mbit/s ...``) or receiver line
    (``[goggles] rx ...``).

    Returns a dict with every key in :data:`STATS_KEYS` (missing fields
    ``None``) plus ``send_fps_avg`` (the rolling average, informational), or
    ``None`` when ``line`` is not a stats line or no numeric field could be
    extracted.  Never raises.
    """
    if not isinstance(line, str):
        return None
    if not _RE_HAS_MBIT.search(line):
        return None

    out = {k: None for k in STATS_KEYS}
    out["send_fps"] = _f(_RE_SEND_FPS.search(line))
    out["send_fps_avg"] = _f(_RE_SEND_FPS_AVG.search(line))
    out["shown_fps"] = _f(_RE_SHOWN_FPS.search(line))
    out["rx_fps"] = _f(_RE_RX_FPS.search(line))
    out["bitrate_mbps"] = _f(_RE_BITRATE.search(line))
    out["keys"] = _i(_RE_KEYS.search(line))
    out["late_dropped"] = _i(_RE_LATE_DROPPED.search(line))
    out["dropped"] = _i(_RE_DROPPED.search(line))
    out["decode_us"] = _i(_RE_DECODE_US.search(line))
    lat = _RE_LAT.search(line)
    if lat:
        try:
            out["lat_p50_ms"] = float(lat.group(1))
            out["lat_p95_ms"] = float(lat.group(2))
        except (TypeError, ValueError):
            pass

    # Reject a line that matched "Mbit/s" but carried no usable number
    # (e.g. the corrupted "send  garbage fps avg | x Mbit/s").
    if all(out.get(k) is None for k in STATS_KEYS) and out.get("send_fps_avg") is None:
        return None
    return out


# --- milestone / connection / error classification --------------------------
_RE_ERROR = re.compile(r"\b(?:error|problem:|refused|permission denied|failed|traceback)\b", re.I)
_RE_WARN = re.compile(r"\b(?:warn|warning|retry|restarting|step-down|step-up|stopped showing|no new frame)\b", re.I)

# "Goggles on USB: adb Goggles3" / "stock Goggles3" / "absent".
_RE_GOGGLES_ON_USB = re.compile(r"Goggles on USB:\s*(.+?)\s*$", re.I)


def _goggles_name(rest: str) -> Optional[str]:
    """Extract a goggles model name from the tail of a 'Goggles on USB:' line.

    "adb Goggles3" -> "Goggles3", "stock Goggles3" -> "Goggles3",
    "absent" -> None.
    """
    rest = (rest or "").strip()
    if not rest or rest.lower().startswith("absent"):
        return None
    # Drop a leading transport word ("adb"/"stock"/...) if a model token follows.
    parts = rest.split()
    for p in reversed(parts):
        if p:
            return p
    return rest or None


def classify_line(line: str) -> Optional[dict]:
    """Classify a non-stats stdout line into a single event.

    Returns ``{"event": "status"|"connection"|"log", "payload": {...}}`` or
    ``None`` when the line carries no event of interest.  Never raises.

    Priority: connection lines, then status milestones, then error/warn logs.
    Stats / rx lines return ``None`` (handled by :func:`parse_stats_line`).
    """
    if not isinstance(line, str):
        return None
    s = line.strip()
    if not s:
        return None

    low = s.lower()

    # Stats / rx lines are not our job here.
    if _RE_HAS_MBIT.search(s) and (_RE_KEYS.search(s) or low.startswith("[goggles] rx") or "rx " in low):
        return None

    # --- connection ---------------------------------------------------------
    m = _RE_GOGGLES_ON_USB.search(s)
    if m:
        rest = m.group(1)
        if rest.strip().lower().startswith("absent"):
            return {"event": "connection", "payload": {"state": "disconnected", "goggles": None}}
        return {"event": "connection", "payload": {"state": "connected", "goggles": _goggles_name(rest)}}

    if "client connected" in low:
        return {"event": "connection", "payload": {"state": "connected", "goggles": None}}
    if "the goggles are back on usb" in low:
        return {"event": "connection", "payload": {"state": "connected", "goggles": None}}
    if "connected but not answering" in low:
        return {"event": "connection", "payload": {"state": "detecting", "goggles": None}}
    if low.startswith("waiting for the goggles"):
        return {"event": "connection", "payload": {"state": "detecting", "goggles": None}}

    # --- error / problem ----------------------------------------------------
    if _RE_ERROR.search(s):
        return {"event": "log", "payload": {"level": "error", "line": s}}

    # --- status milestones --------------------------------------------------
    if "installing the receiver" in low or low.startswith("service mode is on"):
        return {"event": "status", "payload": {"state": "installing", "step": None, "text": s}}
    if "receiver is running" in low:
        return {"event": "status", "payload": {"state": "starting", "step": "starting-picture", "text": s}}
    if low.startswith("choosing how to grab"):
        return {"event": "status", "payload": {"state": "starting", "step": "choosing-encoder", "text": s}}
    if low.startswith("streaming with"):
        return {"event": "status", "payload": {"state": "streaming", "step": "capture-up", "text": s}}
    if low.startswith("picture confirmed"):
        return {"event": "status", "payload": {"state": "streaming", "step": "confirmed", "text": s}}
    if low.startswith("picture back"):
        return {"event": "status", "payload": {"state": "streaming", "step": "reconnected", "text": s}}
    if low.startswith("ready:"):
        return {"event": "status", "payload": {"state": "streaming", "step": "ready", "text": s}}
    if low.startswith("picture stopped") or "stopped showing the picture" in low:
        return {"event": "status", "payload": {"state": "waiting", "step": "reconnecting", "text": s}}
    if low == "stopped." or low.startswith("stopped."):
        return {"event": "status", "payload": {"state": "stopping", "step": None, "text": s}}

    # --- noteworthy warnings ------------------------------------------------
    if _RE_WARN.search(s):
        return {"event": "log", "payload": {"level": "warn", "line": s}}

    return None
