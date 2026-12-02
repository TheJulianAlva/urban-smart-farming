from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from uuid import UUID
from app.core.security import get_current_user
from app.services import devices_service, telemetry_service
from app.services.simulator import is_virtual, simulator
from app.models.device import DeviceCreate, DeviceResponse, SimulationRequest

router = APIRouter(
    prefix="/api/v1/devices",
    tags=["Devices"]
)

@router.post(
    "/register",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un dispositivo",
    description="Asocia un dispositivo físico (maceta/ESP32) al usuario autenticado."
)
async def register_device(device_data: DeviceCreate, user: dict = Depends(get_current_user)):
    try:
        device = await devices_service.register_device(device_data, user)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    if is_virtual(device["mac_address"]):
        # Primera lectura inmediata para que la app no espere al siguiente ciclo
        telemetry_service.ingest(device, *simulator.read(device["id"]))
    return device

@router.get(
    "",
    response_model=List[DeviceResponse],
    summary="Listar dispositivos del usuario",
    description="Obtiene todos los dispositivos asociados al usuario autenticado."
)
async def list_devices(user: dict = Depends(get_current_user)):
    return await devices_service.list_devices(user)

@router.delete(
    "/{device_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar un dispositivo",
    description="Desvincula un dispositivo del usuario autenticado."
)
async def delete_device(device_id: UUID, user: dict = Depends(get_current_user)):
    try:
        await devices_service.delete_device(device_id, user)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return None


@router.post(
    "/{device_id}/simulate",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Forzar un escenario en una maceta virtual",
)
async def simulate_scenario(
    device_id: UUID,
    request: SimulationRequest,
    user: dict = Depends(get_current_user),
):
    device = devices_service.get_owned_device(device_id, user["sub"])
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dispositivo no encontrado")
    if not is_virtual(device["mac_address"]):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El dispositivo no es una maceta virtual")
    simulator.apply_scenario(device["id"], request.scenario)
    # Lectura inmediata para que la app lo refleje sin esperar al siguiente ciclo
    telemetry_service.ingest(device, *simulator.read(device["id"]))
    return None
