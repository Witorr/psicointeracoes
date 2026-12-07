from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import ClinicalAction, authorize_clinical_action
from app.core.repository import repo

router = APIRouter(prefix="/schedules", tags=["schedules"])


class ScheduleCreateRequest(BaseModel):
    paciente_id: str
    versao_id: str
    frequencia_dias: int = Field(..., gt=0)
    data_inicio: str
    justificativa: str


@router.get("", summary="Listar programacoes de acompanhamento do paciente")
async def list_schedules(patient_id: str = Query(...), principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    linked = repo.has_active_link(principal.professional_id, patient_id)
    authorize_clinical_action(principal, ClinicalAction.CONFIGURE_SCHEDULE_FREQUENCY, has_active_link=linked)
    return {"items": repo.list_patient_schedules(patient_id, principal.professional_id)}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Criar programacao individualizada")
async def create_schedule(payload: ScheduleCreateRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    linked = repo.has_active_link(principal.professional_id, payload.paciente_id)
    authorize_clinical_action(principal, ClinicalAction.CONFIGURE_SCHEDULE_FREQUENCY, has_active_link=linked)
    if not payload.justificativa.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe a justificativa clinica.")
    item = repo.create_schedule(patient_id=payload.paciente_id, professional_id=principal.professional_id, version_id=payload.versao_id, frequency_days=payload.frequencia_dias, start_date=payload.data_inicio, justification=payload.justificativa.strip())
    repo.log_audit(usuario_id=principal.user_id, recurso="schedules", acao="criar_programacao", permitido=True, motivo="Programacao individual criada", paciente_id=payload.paciente_id)
    return {**item, "periodicidade_global_fixa": False}
