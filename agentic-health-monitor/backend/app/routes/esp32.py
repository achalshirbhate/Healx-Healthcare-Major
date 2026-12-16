"""
app/routes/esp32.py
ESP32 IoT integration endpoints.

ESP32 sends:  POST /esp32/vitals
              {"temperature": 37.2, "heartRate": 88, "spo2": 97, "deviceId": "ESP32_ROOM_1"}

Frontend polls: GET /esp32/vitals/latest
                GET /esp32/vitals/history
"""
import logging
from collections import deque
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
router = APIRouter()

# ── In-memory stores ──────────────────────────────────────────────────────────
_latest_vitals: dict = {}
_vitals_history: deque = deque(maxlen=100)   # last 100 readings

# ── Alert thresholds ──────────────────────────────────────────────────────────
ALERT_SPO2_LOW        = 92      # %
ALERT_HR_HIGH         = 120     # BPM
ALERT_HR_LOW          = 40      # BPM
ALERT_TEMP_HIGH_C     = 38.5    # °C  (≈ 101.3 °F)
ALERT_TEMP_HIGH_F     = 101.0   # °F


# ── Schemas ───────────────────────────────────────────────────────────────────
class ESP32Vitals(BaseModel):
    temperature: Optional[float] = Field(default=None, description="Body temperature (°C or °F).")
    heartRate:   Optional[int]   = Field(default=None, description="Heart rate in BPM.")
    spo2:        Optional[int]   = Field(default=None, description="Oxygen saturation %.")
    deviceId:    Optional[str]   = Field(default="ESP32_DEFAULT", description="Device identifier.")


def _build_alerts(v: ESP32Vitals) -> list[str]:
    alerts = []
    if v.spo2 is not None and v.spo2 < ALERT_SPO2_LOW:
        alerts.append(f"⚠️ Low SpO2: {v.spo2}% (threshold < {ALERT_SPO2_LOW}%)")
    if v.heartRate is not None and v.heartRate > ALERT_HR_HIGH:
        alerts.append(f"⚠️ High Heart Rate: {v.heartRate} BPM (threshold > {ALERT_HR_HIGH})")
    if v.heartRate is not None and v.heartRate < ALERT_HR_LOW:
        alerts.append(f"⚠️ Low Heart Rate: {v.heartRate} BPM (threshold < {ALERT_HR_LOW})")
    if v.temperature is not None:
        # Accept both °C and °F — treat > 50 as °F
        if v.temperature > 50:
            if v.temperature > ALERT_TEMP_HIGH_F:
                alerts.append(f"⚠️ High Temperature: {v.temperature}°F (threshold > {ALERT_TEMP_HIGH_F}°F)")
        else:
            if v.temperature > ALERT_TEMP_HIGH_C:
                alerts.append(f"⚠️ High Temperature: {v.temperature}°C (threshold > {ALERT_TEMP_HIGH_C}°C)")
    return alerts


# ── Routes ────────────────────────────────────────────────────────────────────
@router.post("/esp32/vitals", status_code=200)
def receive_esp32_vitals(payload: ESP32Vitals):
    """Receive vitals pushed from an ESP32 sensor module."""
    global _latest_vitals

    alerts = _build_alerts(payload)
    timestamp = datetime.now(timezone.utc).isoformat()

    record = {
        **payload.model_dump(exclude_none=True),
        "timestamp": timestamp,
        "alerts": alerts,
    }

    _latest_vitals = record
    _vitals_history.appendleft(record)   # newest first

    if alerts:
        logger.warning("[ESP32] ALERTS: %s", alerts)
        for a in alerts:
            print(f"[ESP32 ALERT] {a}")
    else:
        print(f"[ESP32] OK → temp={payload.temperature} | HR={payload.heartRate} BPM | SpO2={payload.spo2}% | device={payload.deviceId}")

    return {
        "success": True,
        "message": "Vitals received.",
        "alerts": alerts,
        "data": record,
    }


@router.get("/esp32/vitals/latest")
def get_latest_esp32_vitals():
    """Returns the most recent vitals reading."""
    return {"success": True, "data": _latest_vitals}


@router.get("/esp32/vitals/history")
def get_vitals_history(limit: int = 20):
    """Returns the last N vitals readings (newest first)."""
    items = list(_vitals_history)[:limit]
    return {"success": True, "count": len(items), "data": items}
