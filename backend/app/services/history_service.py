import builtins
from uuid import UUID
from typing import Optional
from datetime import datetime, timedelta

from app.core.db import fetch_one
from app.core.supabase import supabase_client

# Nota: Los comentarios y docstrings van en Español

_RANGE_DELTA = {
    "day": timedelta(days=1),
    "week": timedelta(weeks=1),
    "month": timedelta(days=30),
}
_PAGE_SIZE = 1000
_MAX_PAGES = 30
_MAX_POINTS = 300


def _get_device_id_for_crop(crop_id: str, user_sub: str) -> Optional[str]:
    """
    Devuelve el device_id del dispositivo asociado a un cultivo del usuario.
    Retorna None si el cultivo no existe, no es del usuario, o no tiene dispositivo.
    """
    if not fetch_one(
        supabase_client.table("Crop").select("id").eq("id", crop_id).eq("user_id", user_sub)
    ):
        return None

    device = fetch_one(supabase_client.table("Device").select("id").eq("crop_id", crop_id))
    return device["id"] if device else None


async def get_sensor_readings(crop_id: UUID, range: str, user: dict) -> list:
    """
    Devuelve lecturas de sensores del cultivo en el rango de tiempo indicado.
    range: 'day' | 'week' | 'month' (nombre público del query param; oculta al builtin)
    """
    device_id = _get_device_id_for_crop(str(crop_id), user["sub"])
    if not device_id:
        return []

    start = datetime.utcnow() - _RANGE_DELTA.get(range, timedelta(days=1))

    # PostgREST devuelve como máximo 1000 filas por petición: se pagina
    rows: list = []
    for page in builtins.range(_MAX_PAGES):
        data = (
            supabase_client.table("SensorReading")
            .select("*")
            .eq("device_id", device_id)
            .gte("recorded_at", start.isoformat())
            .order("recorded_at", desc=True)
            .range(page * _PAGE_SIZE, (page + 1) * _PAGE_SIZE - 1)
            .execute()
        ).data or []
        rows.extend(data)
        if len(data) < _PAGE_SIZE:
            break
    return _downsample(rows[::-1])


def _downsample(rows: list) -> list:
    """Reduce la serie para las gráficas conservando la lectura más reciente."""
    if len(rows) <= _MAX_POINTS:
        return rows
    step = -(-len(rows) // _MAX_POINTS)
    return rows[::-1][::step][::-1]


async def get_latest_reading(crop_id: UUID, user: dict) -> Optional[dict]:
    """
    Devuelve la lectura de sensores más reciente del cultivo.
    Usado por el DashboardScreen para mostrar datos en tiempo real.
    Retorna None si el cultivo no tiene dispositivo registrado.
    """
    device_id = _get_device_id_for_crop(str(crop_id), user["sub"])
    if not device_id:
        return None

    return fetch_one(
        supabase_client.table("SensorReading")
        .select("avg_temperature, avg_soil_moisture, avg_light, recorded_at")
        .eq("device_id", device_id)
        .order("recorded_at", desc=True)
        .limit(1)
    )
