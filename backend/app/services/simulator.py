"""
Simulador de macetas virtuales.

No existe hardware físico: todo Device cuyo identificador empiece por uno de
los prefijos configurados se comporta como una maceta conectada. Genera
telemetría periódica y reacciona a la bomba y al LED.
"""

import logging
import random
import threading
import time
from dataclasses import dataclass

from app.core.config import settings
from app.core.supabase import supabase_client

logger = logging.getLogger(__name__)

NORMAL_MOISTURE = 70.0
NORMAL_LIGHT = 75.0
NORMAL_TEMPERATURE = 23.0
LED_BOOST = 30.0
SCENARIOS = ("normal", "drought", "low_light")


def is_virtual(mac_address: str) -> bool:
    prefixes = tuple(p.strip() for p in settings.simulator_prefixes.split(",") if p.strip())
    return mac_address.upper().startswith(prefixes)


@dataclass
class VirtualPot:
    moisture: float = NORMAL_MOISTURE
    ambient_light: float = NORMAL_LIGHT
    temperature: float = NORMAL_TEMPERATURE
    pump_on: bool = False
    light_on: bool = False
    pump_off_at: float | None = None
    light_off_at: float | None = None

    def step(self, now: float) -> tuple[float, float, float]:
        """Avanza un ciclo y devuelve (humedad, temperatura, luz)."""
        if self.pump_off_at and now >= self.pump_off_at:
            self.pump_on, self.pump_off_at = False, None
        if self.light_off_at and now >= self.light_off_at:
            self.light_on, self.light_off_at = False, None

        # El sustrato se seca solo; la bomba lo recupera
        self.moisture += 6.0 if self.pump_on else -0.4
        self.moisture = min(100.0, max(0.0, self.moisture + random.uniform(-0.2, 0.2)))
        # La luz ambiente vuelve poco a poco a su nivel normal
        self.ambient_light = min(NORMAL_LIGHT, self.ambient_light + 2.0)
        self.temperature += (NORMAL_TEMPERATURE - self.temperature) * 0.2 + random.uniform(-0.3, 0.3)

        light = self.ambient_light + (LED_BOOST if self.light_on else 0.0) + random.uniform(-1.0, 1.0)
        return round(self.moisture, 1), round(self.temperature, 1), round(min(100.0, max(0.0, light)), 1)


class Simulator:
    def __init__(self) -> None:
        self._pots: dict[str, VirtualPot] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # --- Estado ---

    def _pot(self, device_id: str) -> VirtualPot:
        if device_id not in self._pots:
            self._pots[device_id] = self._restore(device_id)
        return self._pots[device_id]

    def _restore(self, device_id: str) -> VirtualPot:
        """Recupera el último estado conocido para sobrevivir a reinicios."""
        pot = VirtualPot()
        try:
            last = (
                supabase_client.table("SensorReading")
                .select("avg_soil_moisture")
                .eq("device_id", device_id)
                .order("recorded_at", desc=True)
                .limit(1)
                .execute()
            ).data
            if last and last[0]["avg_soil_moisture"] is not None:
                pot.moisture = last[0]["avg_soil_moisture"]
            for actuator in ("pump", "light"):
                event = (
                    supabase_client.table("ActuationEvent")
                    .select("action")
                    .eq("device_id", device_id)
                    .eq("actuator_type", actuator)
                    .order("started_at", desc=True)
                    .limit(1)
                    .execute()
                ).data
                setattr(pot, f"{actuator}_on", bool(event) and event[0]["action"] == "on")
        except Exception:
            logger.exception("No se pudo recuperar el estado de %s", device_id)
        return pot

    def apply_command(self, device_id: str, actuator: str, action: str, duration_seconds: int | None = None) -> None:
        with self._lock:
            pot = self._pot(device_id)
            on = action == "on"
            setattr(pot, f"{actuator}_on", on)
            off_at = time.monotonic() + duration_seconds if on and duration_seconds else None
            setattr(pot, f"{actuator}_off_at", off_at)

    def apply_scenario(self, device_id: str, scenario: str) -> None:
        with self._lock:
            pot = self._pot(device_id)
            if scenario == "drought":
                pot.moisture = 15.0
            elif scenario == "low_light":
                pot.ambient_light = 1.0
            else:
                pot.moisture, pot.ambient_light = NORMAL_MOISTURE, NORMAL_LIGHT

    def read(self, device_id: str) -> tuple[float, float, float]:
        with self._lock:
            return self._pot(device_id).step(time.monotonic())

    # --- Bucle ---

    def tick(self) -> None:
        # Importación diferida: telemetry_service depende de este módulo
        from app.services.telemetry_service import ingest

        devices = supabase_client.table("Device").select("id, mac_address, crop_id").execute().data or []
        for device in devices:
            if not device.get("crop_id") or not is_virtual(device["mac_address"]):
                continue
            try:
                ingest(device, *self.read(device["id"]))
            except Exception:
                logger.exception("Error simulando el dispositivo %s", device["id"])

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                logger.exception("Error en el ciclo del simulador")
            self._stop.wait(settings.simulator_interval_seconds)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="pot-simulator", daemon=True)
        self._thread.start()
        logger.info("Simulador de macetas iniciado")

    def stop(self) -> None:
        self._stop.set()


simulator = Simulator()
