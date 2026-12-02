from datetime import datetime
from uuid import UUID

from app.models.actuator import ActuatorCommand, ActuationResponse
from app.core.db import fetch_one
from app.services.device_link import send_command
from app.services.devices_service import get_owned_device
from app.core.supabase import supabase_client

# Nota: Los comentarios y docstrings van en Español


async def actuate_device(device_id: UUID, command: ActuatorCommand, user: dict) -> ActuationResponse:
    """
    Ejecuta un comando manual sobre un actuador.
    - Valida que el dispositivo pertenezca al usuario (via Device → Crop).
    - Envía el comando a la maceta.
    - Registra el ActuationEvent en Supabase.
    - Genera o resuelve una alerta asociada.
    """

    # 1. Verificar que el dispositivo pertenece al usuario
    device = get_owned_device(device_id, user["sub"])
    if not device:
        raise ValueError("Dispositivo no encontrado o no pertenece al usuario")
    crop_id = device["crop_id"]

    # 2. Enviar el comando (simulador o MQTT)
    send_command(device, command.actuator_type, command.action, command.duration_seconds)

    # 3. Registrar ActuationEvent en Supabase
    event_data = {
        "device_id": str(device_id),
        "crop_id": crop_id,
        "actuator_type": command.actuator_type,
        "action": command.action,
        "duration_seconds": command.duration_seconds,
        "triggered_by": "manual",
        "started_at": datetime.utcnow().isoformat(),
    }
    supabase_client.table("ActuationEvent").insert(event_data).execute()

    # 4. Gestionar alerta asociada
    if command.action == "on":
        alert_data = {
            "user_id": user["sub"],
            "device_id": str(device_id),
            "alert_type": "ACTUATOR_TRIGGERED",
            "message": f"Actuador '{command.actuator_type}' encendido manualmente",
            "is_resolved": False,
            "notification_sent": False,
            "created_at": datetime.utcnow().isoformat(),
        }
        supabase_client.table("Alert").insert(alert_data).execute()
    else:
        # Resolver alerta activa del mismo actuador
        active_alert = fetch_one(
            supabase_client.table("Alert")
            .select("id")
            .eq("user_id", user["sub"])
            .eq("device_id", str(device_id))
            .eq("alert_type", "ACTUATOR_TRIGGERED")
            .eq("is_resolved", False)
            .order("created_at", desc=True)
            .limit(1)
        )
        if active_alert:
            supabase_client.table("Alert").update({
                "is_resolved": True,
                "resolved_at": datetime.utcnow().isoformat(),
            }).eq("id", active_alert["id"]).execute()

    # 5. Respuesta al frontend
    return ActuationResponse(
        message="Comando de actuador ejecutado correctamente",
        actuator_type=command.actuator_type,
        action=command.action,
        started_at=datetime.utcnow().isoformat(),
    )
