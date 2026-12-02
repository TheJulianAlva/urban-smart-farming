"""Listener MQTT para macetas físicas (opcional)."""

import json
import logging
from uuid import UUID

from app.core.config import settings
from app.core.db import fetch_one
from app.core.mqtt import mqtt_client
from app.core.supabase import supabase_client
from app.services.telemetry_service import ingest

logger = logging.getLogger(__name__)


def _find_device(identifier: str) -> dict | None:
    """El último segmento del tópico puede ser el UUID del Device o su MAC."""
    try:
        UUID(identifier)
        column = "id"
    except ValueError:
        column = "mac_address"
    return fetch_one(
        supabase_client.table("Device").select("id, mac_address, crop_id").eq(column, identifier)
    )


def on_message(client, userdata, message):
    try:
        identifier = message.topic.split("/")[-1]
        payload = json.loads(message.payload.decode())
        values = [payload.get(k) for k in ("moisture", "temperature", "light")]
        if None in values:
            logger.warning("Datos incompletos de %s: %s", identifier, payload)
            return
        device = _find_device(identifier)
        if not device or not device.get("crop_id"):
            logger.warning("Dispositivo %s no encontrado o sin cultivo", identifier)
            return
        ingest(device, *values)
    except json.JSONDecodeError:
        logger.error("Mensaje no es JSON válido en %s", message.topic)
    except Exception:
        logger.exception("Error procesando telemetría")


def on_connect(client, userdata, flags, reason_code, properties=None):
    if reason_code == 0:
        client.subscribe("usf/telemetria/#")
        logger.info("MQTT conectado")
    else:
        logger.error("Error de conexión MQTT: %s", reason_code)


def start_mqtt_listener():
    if not settings.mqtt_broker_host:
        logger.info("MQTT sin configurar: solo macetas virtuales")
        return
    mqtt_client.on_connect = on_connect
    mqtt_client.on_message = on_message
    try:
        mqtt_client.connect(settings.mqtt_broker_host, settings.mqtt_broker_port)
        mqtt_client.loop_start()
    except Exception:
        logger.exception("No se pudo conectar al broker MQTT")
