from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import ClinicalAction, Role, authorize_clinical_action
from app.core.repository import repo

router = APIRouter(prefix="/patient-history", tags=["patient_history"])


class ClinicalNoteRequest(BaseModel):
    conteudo: str
    registro_pai_id: Optional[str] = None
    visivel_paciente: bool = False


@router.get("/{patient_id}", summary="Consultar historico longitudinal autorizado")
async def get_patient_history(patient_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PACIENTE.value in principal.roles and principal.patient_id == patient_id:
        return {"patient_id": patient_id, "visao": "paciente_simplificada", "anotacoes_internas_ocultas": True, "eventos": repo.list_patient_history(patient_id, patient_view=True)}
    linked = repo.has_active_link(principal.professional_id, patient_id)
    authorize_clinical_action(principal, ClinicalAction.VIEW_HISTORY, has_active_link=linked)
    repo.log_audit(usuario_id=principal.user_id, recurso="patient_history", acao="consultar_historico", permitido=True, motivo="Consulta longitudinal", paciente_id=patient_id)
    return {"patient_id": patient_id, "visao": "profissional_longitudinal", "eventos": repo.list_patient_history(patient_id)}


@router.post("/{patient_id}/notes", status_code=status.HTTP_201_CREATED, summary="Registrar evolucao profissional assinada")
async def add_clinical_note(patient_id: str, payload: ClinicalNoteRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    linked = repo.has_active_link(principal.professional_id, patient_id)
    authorize_clinical_action(principal, ClinicalAction.RECORD_OWN_EVOLUTION, has_active_link=linked)
    if not payload.conteudo.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A evolucao nao pode estar vazia.")
    note = repo.create_clinical_note(patient_id=patient_id, professional_id=principal.professional_id, content=payload.conteudo.strip(), parent_id=payload.registro_pai_id, visible_to_patient=payload.visivel_paciente)
    repo.log_audit(usuario_id=principal.user_id, recurso="patient_history", acao="registrar_evolucao", permitido=True, motivo=f"Nota assinada {note['id']}", paciente_id=patient_id)
    return note
