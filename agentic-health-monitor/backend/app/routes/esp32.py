"""
app/routes/esp32.py
ESP32 IoT integration endpoints.

POST /esp32/vitals           ← ESP32 pushes readings here
GET  /esp32/vitals/latest    ← Frontend polls for most recent reading
GET  /esp32/vitals/history   ← Frontend polls for recent history
GET  /esp32/vitals/status    ← Device connectivity status + last-seen timestamp
GET  /esp32/vitals/device/{device_id}  ← Readings for a specific device

Data-source labelling
─────────────────────
Every record carries a "source" field that must be one of:
  "simulated"  — HR and SpO2 are random values generated in firmware.
                 Temperature may still be real (DS18B20).
  "real"       — All three readings come from physical sensors.
  "unknown"    — Source not declared by firmware (legacy payloads).

Alerts are NEVER generated from simulated readings (source == "simulated")
because random values would produce meaningless warnings.
"""
import logging
from collections import deque, defaultdict
from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
router = APIRouter()

# ── In-memory stores ──────────────────────────────────────────
_latest_vitals: dict = {}
_vitals_history: deque = deque(maxlen=100)          # newest first

# Per-device last-seen tracker  {device_id: ISO timestamp}
_device_last_seen: Dict[str, str] = {}

# ── Alert thresholds (applied only to REAL readings) ─────────
ALERT_SPO2_LOW    = 92     # %
ALERT_HR_HIGH     = 120    # BPM
ALERT_HR_LOW      = 40     # BPM
ALERT_TEMP_HIGH_C = 38.5   # °C
ALERT_TEMP_HIGH_F = 101.0  # °F


# ── Schemas ───────────────────────────────────────────────────
class ESP32Vitals(BaseModel):
    temperature:    Optional[float] = Field(default=None, description="Body temperature °C or °F.")
    heartRate:      Optional[int]   = Field(default=None, description="Heart rate BPM.")
    spo2:           Optional[int]   = Field(default=None, description="SpO2 %.")
    deviceId:       Optional[str]   = Field(default="ESP32_DEFAULT", description="Device identifier.")
    # Data source — declared by firmware
    source:         Optional[str]   = Field(
        default="unknown",
        description=(
            "'simulated' = HR/SpO2 are random (software test); "
            "'real' = all readings from physical sensors; "
            "'unknown' = not declared (legacy firmware)."
        ),
    )
    # Quality flags
    fingerDetected: Optional[bool]  = Field(default=None)
    spo2Valid:      Optional[bool]  = Field(default=None)
    tempValid:      Optional[bool]  = Field(default=None)


def _build_alerts(v: ESP32Vitals) -> List[str]:
    """
    Build alert strings for out-of-range readings.

    IMPORTANT: Alerts are only generated when source is "real" or unknown.
    Simulated HR/SpO2 must NEVER trigger clinical alerts — random values
    have no medical meaning and would create false alarms.
    """
    alerts: List[str] = []
    is_simulated = (v.source == "simulated")

    # Temperature alert is always evaluated (DS18B20 is real even when
    # source == "simulated") unless tempValid is explicitly False.
    if v.temperature is not None and v.tempValid is not False:
        if v.temperature > 50:        # treat as °F
            if v.temperature > ALERT_TEMP_HIGH_F:
                alerts.append(f"⚠️ High Temperature: {v.temperature}°F (threshold > {ALERT_TEMP_HIGH_F}°F)")
        else:
            if v.temperature > ALERT_TEMP_HIGH_C:
                alerts.append(f"⚠️ High Temperature: {v.temperature:.1f}°C (threshold > {ALERT_TEMP_HIGH_C}°C)")

    # HR and SpO2 alerts — skipped entirely for simulated data
    if not is_simulated:
        if v.spo2 is not None and v.spo2 < ALERT_SPO2_LOW:
            alerts.append(f"⚠️ Low SpO2: {v.spo2}% (threshold < {ALERT_SPO2_LOW}%)")
        if v.heartRate is not None and v.heartRate > ALERT_HR_HIGH:
            alerts.append(f"⚠️ High Heart Rate: {v.heartRate} BPM (threshold > {ALERT_HR_HIGH})")
        if v.heartRate is not None and v.heartRate < ALERT_HR_LOW:
            alerts.append(f"⚠️ Low Heart Rate: {v.heartRate} BPM (threshold < {ALERT_HR_LOW})")

    return alerts


def _persist_to_supabase(record: dict) -> None:
    """
    Persist the vital reading to Supabase.
    Non-fatal — the backend works without Supabase.
    """
    try:
        from app.core.supabase_client import get_supabase
        sb = get_supabase()
        row = {
            "device_id":      record.get("deviceId",       "UNKNOWN"),
            "heart_rate":     record.get("heartRate"),
            "spo2":           record.get("spo2"),
            "temperature":    record.get("temperature"),
            "source":         record.get("source",         "unknown"),
            "alerts":         record.get("alerts",         []),
            "finger_detected": record.get("fingerDetected"),
            "spo2_valid":     record.get("spo2Valid"),
            "temp_valid":     record.get("tempValid"),
            "recorded_at":    record.get("timestamp"),
        }
        sb.table("vitals").insert(row).execute()
        logger.debug("[ESP32] Persisted to Supabase: device=%s source=%s",
                     row["device_id"], row["source"])
    except Exception as exc:
        logger.warning("[ESP32] Supabase persist skipped: %s", exc)


# ── Routes ────────────────────────────────────────────────────

@router.post("/esp32/vitals", status_code=200)
def receive_esp32_vitals(payload: ESP32Vitals):
    """
    Receive a vital reading from an ESP32 device.
    Returns a success response with any active alerts.
    Alerts for HR/SpO2 are suppressed when source == 'simulated'.
    """
    global _latest_vitals

    alerts    = _build_alerts(payload)
    timestamp = datetime.now(timezone.utc).isoformat()
    source    = payload.source or "unknown"

    record = {
        **payload.model_dump(exclude_none=True),
        "timestamp": timestamp,
        "alerts":    alerts,
        "source":    source,   # always present in stored record
    }

    _latest_vitals = record
    _vitals_history.appendleft(record)

    # Update per-device last-seen
    device_id = payload.deviceId or "ESP32_DEFAULT"
    _device_last_seen[device_id] = timestamp

    # Persist to Supabase (non-blocking, non-fatal)
    _persist_to_supabase(record)

    # Console log
    sim_label = " [SIMULATED HR/SpO2]" if source == "simulated" else ""
    if alerts:
        logger.warning("[ESP32] ALERTS for %s: %s", device_id, alerts)
        for a in alerts:
            print(f"[ESP32 ALERT] {a}")
    else:
        print(
            f"[ESP32] OK{sim_label} → "
            f"temp={payload.temperature} | "
            f"HR={payload.heartRate} | "
            f"SpO2={payload.spo2}% | "
            f"finger={payload.fingerDetected} | "
            f"device={device_id}"
        )

    return {
        "success":  True,
        "message":  "Vitals received.",
        "deviceId": device_id,
        "source":   source,
        "alerts":   alerts,
        "data":     record,
    }


@router.get("/esp32/vitals/latest")
def get_latest_esp32_vitals():
    """
    Return the most recent vital reading.
    Also returns `stale: true` and `secondsOld` when the last reading
    is more than 10 seconds old, so the frontend can show a staleness warning.
    """
    if not _latest_vitals:
        return {"success": True, "data": {}, "stale": True, "secondsOld": None}

    now_ts   = datetime.now(timezone.utc)
    ts_str   = _latest_vitals.get("timestamp")
    stale    = True
    secs_old = None

    if ts_str:
        try:
            last_dt  = datetime.fromisoformat(ts_str)
            secs_old = round((now_ts - last_dt).total_seconds(), 1)
            stale    = secs_old > 10
        except Exception:
            pass

    return {
        "success":    True,
        "data":       _latest_vitals,
        "stale":      stale,
        "secondsOld": secs_old,
    }


@router.get("/esp32/vitals/history")
def get_vitals_history(limit: int = 20):
    """Return the last N vital readings (newest first)."""
    items = list(_vitals_history)[:min(limit, 100)]
    return {"success": True, "count": len(items), "data": items}


@router.get("/esp32/vitals/status")
def get_device_status():
    """
    Return connectivity status for all known devices.
    A device is considered 'connected' if it sent a reading in the last 10 seconds.
    """
    now_ts = datetime.now(timezone.utc)
    devices = []

    for dev_id, last_ts in _device_last_seen.items():
        try:
            last_dt = datetime.fromisoformat(last_ts)
            age_sec = (now_ts - last_dt).total_seconds()
            connected = age_sec <= 10
        except Exception:
            age_sec  = None
            connected = False

        devices.append({
            "deviceId":        dev_id,
            "connected":       connected,
            "lastSeen":        last_ts,
            "secondsAgo":      round(age_sec, 1) if age_sec is not None else None,
            "latestHeartRate": _latest_vitals.get("heartRate") if _latest_vitals.get("deviceId") == dev_id else None,
            "latestSpo2":      _latest_vitals.get("spo2")      if _latest_vitals.get("deviceId") == dev_id else None,
            "latestTemp":      _latest_vitals.get("temperature") if _latest_vitals.get("deviceId") == dev_id else None,
            "source":          _latest_vitals.get("source", "unknown") if _latest_vitals.get("deviceId") == dev_id else None,
        })

    overall = {
        "anyConnected":    any(d["connected"] for d in devices),
        "deviceCount":     len(devices),
        "lastReceived":    _latest_vitals.get("timestamp"),
        "latestDeviceId":  _latest_vitals.get("deviceId"),
        "latestSource":    _latest_vitals.get("source", "unknown"),
    }

    return {"success": True, "status": overall, "devices": devices}


@router.get("/esp32/vitals/device/{device_id}")
def get_device_readings(device_id: str, limit: int = 20):
    """
    Return recent readings for a specific device.
    Filters the in-memory history deque.
    """
    filtered = [
        r for r in _vitals_history
        if r.get("deviceId") == device_id
    ][:min(limit, 100)]

    if not filtered and device_id not in _device_last_seen:
        raise HTTPException(
            status_code=404,
            detail=f"No readings found for device '{device_id}'."
        )

    return {
        "success":  True,
        "deviceId": device_id,
        "count":    len(filtered),
        "data":     filtered,
        "lastSeen": _device_last_seen.get(device_id),
    }
