"""Local configuration capabilities, never a provider network call or job submission."""

from importlib.util import find_spec
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from typing import Literal
from app.auth.dependencies import ReadIdentity, get_read_identity, planning

router = APIRouter(tags=["Quantum capabilities"])


class QuantumCapabilities(BaseModel):
    simulator_available: bool
    qpu_configured: bool
    qpu_state: Literal["NOT_CONFIGURED", "CONFIGURED_NOT_VERIFIED"]
    qpu_message: str
    max_logical_qubits: int
    real_hardware_verified: bool


@router.get("/quantum/capabilities", response_model=QuantumCapabilities)
def capabilities(request: Request, p: ReadIdentity = Depends(get_read_identity)):
    planning(p)
    settings = request.app.state.settings
    simulator = bool(find_spec("qiskit") and find_spec("qiskit_aer"))
    configured = bool(
        settings.enable_qpu
        and settings.ibm_quantum_token
        and settings.ibm_quantum_backend
        and find_spec("qiskit_ibm_runtime")
    )
    return QuantumCapabilities(
        simulator_available=simulator,
        qpu_configured=configured,
        qpu_state="CONFIGURED_NOT_VERIFIED" if configured else "NOT_CONFIGURED",
        qpu_message="Cihaz ayarları mevcut; sağlayıcı erişimi çalıştırma sırasında doğrulanır."
        if configured
        else "Gerçek cihaz için sunucuda IBM erişimi ve cihaz ayarları gerekli.",
        max_logical_qubits=16,
        real_hardware_verified=False,
    )
