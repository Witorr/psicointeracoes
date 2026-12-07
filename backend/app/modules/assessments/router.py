from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import Role
from app.core.repository import repo

router = APIRouter(prefix="/assessments", tags=["assessments"])


class AssessmentResponseRequest(BaseModel):
    versao_id: str
    respostas: Dict[str, Any]


class EmotionalCheckInRequest(BaseModel):
    humor: str
    sentimentos: List[str] = Field(default_factory=list)
    observacao: Optional[str] = None


class MedicationAdaptationRequest(BaseModel):
    percepcao: str
    efeito_indesejado: bool = False
    observacao: Optional[str] = None


def _patient_id(principal: AuthenticatedPrincipal) -> str:
    if Role.PACIENTE.value not in principal.roles or not principal.patient_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas o proprio paciente pode registrar acompanhamentos.")
    return principal.patient_id


@router.post("/responses", status_code=status.HTTP_201_CREATED, summary="Salvar respostas cifradas de questionario")
async def submit_assessment(payload: AssessmentResponseRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    patient_id = _patient_id(principal)
    if repo.client is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Persistencia de questionarios requer Supabase.")
    version_rows = repo.client.table("questionario_versoes").select("id,status").eq("id", payload.versao_id).eq("status", "publicada").limit(1).execute().data or []
    if not version_rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Versao publicada nao encontrada.")
    questions = repo.client.table("perguntas").select("id").eq("versao_id", payload.versao_id).execute().data or []
    valid_ids = {item["id"] for item in questions}
    if not payload.respostas or not set(payload.respostas).issubset(valid_ids):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Respostas devem corresponder as perguntas desta versao.")
    session = repo.client.table("sessoes_acompanhamento").insert({"paciente_id": patient_id, "versao_id": payload.versao_id, "status": "concluida"}).execute().data[0]
    cipher = repo._cipher
    rows = [{"sessao_id": session["id"], "paciente_id": patient_id, "pergunta_id": question_id, "resposta_cifrada": cipher.encrypt(str(answer))} for question_id, answer in payload.respostas.items()]
    repo.client.table("respostas_questionario").insert(rows).execute()
    repo.create_patient_history(patient_id=patient_id, origin_type="paciente", origin_user_id=principal.user_id, category="resposta_questionario", content=f"Questionario {payload.versao_id} concluido.")
    return {"status": "concluida", "sessao_id": session["id"], "quantidade_respostas": len(rows), "diagnostico_automatico": False}


@router.post("/check-in", status_code=status.HTTP_201_CREATED, summary="Registrar check-in emocional do paciente")
async def submit_emotional_checkin(payload: EmotionalCheckInRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    patient_id = _patient_id(principal)
    detail = payload.observacao or ", ".join(payload.sentimentos) or "Sem observacoes adicionais."
    entry = repo.create_patient_history(patient_id=patient_id, origin_type="paciente", origin_user_id=principal.user_id, category="checkin_emocional", content=f"Humor: {payload.humor}. {detail}")
    return {"status": "registrado", "registro": entry, "mensagem_acolhedora": "Obrigado por compartilhar como voce esta."}


@router.post("/medication-adaptation", status_code=status.HTTP_201_CREATED, summary="Registrar percepcao de adaptacao ao tratamento")
async def submit_medication_adaptation(payload: MedicationAdaptationRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    patient_id = _patient_id(principal)
    detail = payload.observacao or "Registro enviado para acompanhamento."
    entry = repo.create_patient_history(patient_id=patient_id, origin_type="paciente", origin_user_id=principal.user_id, category="adaptacao_medicamentosa", content=f"Percepcao: {payload.percepcao}. Efeito indesejado: {'sim' if payload.efeito_indesejado else 'nao'}. {detail}")
    if payload.efeito_indesejado:
        repo.create_alert(patient_id=patient_id, recipient_user_id=None, category="acompanhamento_farmacologico", severity="alta", description=f"Relato de efeito indesejado pelo paciente: {payload.percepcao}.")
    return {"status": "registrado", "registro": entry, "alerta_profissional_gerado": payload.efeito_indesejado, "sugere_interrupcao": False, "diagnostico_automatico": False}
