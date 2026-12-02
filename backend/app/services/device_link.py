"""
Canal de comandos hacia una maceta.

Las macetas virtuales reciben el comando en el simulador interno;
las físicas lo reciben por MQTT en usf/commands/{mac} como JSON.
"""

import json

from app.core.config import settings
from app.core.mqtt import mqtt_client
from app.services.simulator import is_virtual, simulator


def send_command(device: dict, actuator_type: str, action: str, duration_seconds: int | None = None) -> None:
    mac = device["mac_address"]
    if is_virtual(mac):
        simulator.apply_command(device["id"], actuator_type, action, duration_seconds)
    elif settings.mqtt_broker_host:
        mqtt_client.publish(f"usf/commands/{mac}", json.dumps({
            "actuator_type": actuator_type,
            "action": action,
            "duration_seconds": duration_seconds,
        }), qos=1)
