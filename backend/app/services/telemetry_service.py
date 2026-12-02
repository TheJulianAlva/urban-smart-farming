"""
Ingesta de telemetría y reglas de automatización.
La usan tanto el listener MQTT como el simulador.
"""

import logging
from datetime import datetime, timedelta, timezone

from app.core.db import fetch_one
from app.core.supabase import supabase_client
from app.services.device_link import send_command

logger = logging.getLogger(__name__)

# Tiempo mínimo antes de reactivar un actuador apagado mientras sigue la condición crítica
RETRY_AFTER = timedelta(seconds=60)

# Margen sobre el mínimo del perfil para dar la condición por resuelta (histéresis).
# En luz es amplio porque el propio LED eleva la lectura del sensor.
MOISTURE_MARGIN = 10
LIGHT_MARGIN = 40


def ingest(device: dict, moisture: float, temperature: float, light: float) -> None:
    """Guarda la lectura, marca el heartbeat y evalúa las reglas."""
    now = datetime.now(timezone.utc).isoformat()
    supabase_client.table("SensorReading").insert({
        "device_id": device["id"],
        "avg_soil_moisture": moisture,
        "avg_temperature": temperature,
        "avg_light": light,
    }).execute()
    supabase_client.table("Device").update({"last_heartbeat": now}).eq("id", device["id"]).execute()
    evaluate_rules(device, moisture, light)


def evaluate_rules(device: dict, moisture: float, light: float) -> None:
    crop = fetch_one(supabase_client.table("Crop").select("user_id, profile_id").eq("id", device["crop_id"]))
    if not crop or not crop.get("profile_id"):
        return
    profile = fetch_one(supabase_client.table("CropProfile").select("*").eq("id", crop["profile_id"]))
    if not profile:
        return

    min_moisture = profile["min_moisture"]
    _apply_rule(
        device, crop, "DROUGHT", "pump", "Humedad baja: riego automático activado",
        value=moisture, minimum=min_moisture,
        recovered_at=min(min_moisture + MOISTURE_MARGIN, profile["max_moisture"]),
    )
    min_light = profile.get("min_light_percentage")
    if min_light is not None:
        _apply_rule(
            device, crop, "LOW_LIGHT", "light", "Poca luz: LED activado automáticamente",
            value=light, minimum=min_light, recovered_at=min_light + LIGHT_MARGIN,
        )


def _apply_rule(device, crop, alert_type, actuator, message, *, value, minimum, recovered_at):
    open_alerts = (
        supabase_client.table("Alert")
        .select("id")
        .eq("device_id", device["id"])
        .eq("alert_type", alert_type)
        .eq("is_resolved", False)
        .execute()
    ).data

    if value < minimum:
        if not open_alerts:
            supabase_client.table("Alert").insert({
                "user_id": crop["user_id"],
                "device_id": device["id"],
                "alert_type": alert_type,
                "message": message,
                "is_resolved": False,
            }).execute()
            _actuate(device, actuator, "on")
        elif _is_off_for_a_while(device["id"], actuator):
            _actuate(device, actuator, "on")
    elif value >= recovered_at and open_alerts:
        supabase_client.table("Alert").update({
            "is_resolved": True,
            "resolved_at": datetime.now(timezone.utc).isoformat(),
        }).eq("device_id", device["id"]).eq("alert_type", alert_type).eq("is_resolved", False).execute()
        _actuate(device, actuator, "off")


def _is_off_for_a_while(device_id: str, actuator: str) -> bool:
    events = (
        supabase_client.table("ActuationEvent")
        .select("action, started_at")
        .eq("device_id", device_id)
        .eq("actuator_type", actuator)
        .order("started_at", desc=True)
        .limit(1)
        .execute()
    ).data
    if not events:
        return True
    if events[0]["action"] == "on":
        return False
    started = datetime.fromisoformat(events[0]["started_at"].replace("Z", "+00:00"))
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - started >= RETRY_AFTER


def _actuate(device: dict, actuator: str, action: str) -> None:
    send_command(device, actuator, action)
    supabase_client.table("ActuationEvent").insert({
        "device_id": device["id"],
        "crop_id": device["crop_id"],
        "actuator_type": actuator,
        "action": action,
        "triggered_by": "automatic",
    }).execute()
    logger.info("Actuación automática: %s %s en %s", actuator, action, device["id"])
