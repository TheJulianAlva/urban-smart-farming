from uuid import UUID
from typing import Optional

from app.core.db import fetch_one
from app.core.supabase import supabase_client
from app.models.crop import CropCreate, CropUpdate

# Nota: Los comentarios y docstrings van en Español


async def list_crops(user: dict) -> list:
    """Devuelve todos los cultivos del usuario autenticado."""
    response = (
        supabase_client.table("Crop")
        .select("*")
        .eq("user_id", user["sub"])
        .order("created_at", desc=True)
        .execute()
    )
    return response.data or []


async def create_crop(data: CropCreate, user: dict) -> dict:
    """Crea un nuevo cultivo asociado al usuario autenticado."""
    row = {
        "user_id": user["sub"],
        "custom_name": data.custom_name,
        "profile_id": str(data.profile_id),
        "location": data.location,
    }
    if data.planting_date:
        row["planting_date"] = data.planting_date.isoformat()

    response = supabase_client.table("Crop").insert(row).execute()
    return response.data[0]


async def get_crop(crop_id: UUID, user: dict) -> Optional[dict]:
    """Devuelve un cultivo específico si pertenece al usuario autenticado."""
    return fetch_one(
        supabase_client.table("Crop")
        .select("*")
        .eq("id", str(crop_id))
        .eq("user_id", user["sub"])
    )


async def update_crop(crop_id: UUID, data: CropUpdate, user: dict) -> Optional[dict]:
    """Actualiza los campos indicados de un cultivo del usuario autenticado."""
    update_data = {k: v for k, v in data.model_dump().items() if v is not None}
    if not update_data:
        # Nada que actualizar: devolver el cultivo sin cambios
        return await get_crop(crop_id, user)
    if "profile_id" in update_data:
        update_data["profile_id"] = str(update_data["profile_id"])
    response = (
        supabase_client.table("Crop")
        .update(update_data)
        .eq("id", str(crop_id))
        .eq("user_id", user["sub"])
        .execute()
    )
    return response.data[0] if response.data else None


async def delete_crop(crop_id: UUID, user: dict) -> None:
    """Elimina un cultivo del usuario autenticado junto con su dispositivo."""
    if not await get_crop(crop_id, user):
        return
    # La FK usa ON DELETE SET NULL: sin esto el dispositivo quedaría huérfano
    supabase_client.table("Device").delete().eq("crop_id", str(crop_id)).execute()
    supabase_client.table("Crop").delete().eq("id", str(crop_id)).eq("user_id", user["sub"]).execute()
