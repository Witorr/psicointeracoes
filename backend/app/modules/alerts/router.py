from enum import Enum
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import ClinicalAction, Role, authorize_clinical_action
from app.core.repository import repo

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AlertState(str, Enum):
    GERADO = "gerado"
    ENVIADO = "enviado"
    RECEBIDO = "recebido"
    VISUALIZADO = "visualizado"
    TRATADO = "tratado"


class AlertTransitionRequest(BaseModel):
    novo_status: AlertState
    justificativa_tratativa: str = ""


class AlertRuleCreateRequest(BaseModel):
    codigo: str
    categoria: str
    gravidade: str
    descricao: str


@router.get("/rules", summary="Listar regras de alerta configuraveis")
async def list_alert_rules(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if not {Role.ADMINISTRADOR.value, Role.ADMINISTRADOR_TECNICO.value, Role.PROFISSIONAL.value}.intersection(principal.roles):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso nao autorizado.")
    return {"items": repo.list_alert_rules(), "diagnostico_automatico": False}


@router.post("/rules", status_code=status.HTTP_201_CREATED, summary="Criar regra de alerta")
async def create_alert_rule(payload: AlertRuleCreateRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if not {Role.ADMINISTRADOR.value, Role.ADMINISTRADOR_TECNICO.value}.intersection(principal.roles):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Restrito a administradores.")
    rule = repo.create_alert_rule(code=payload.codigo.strip().upper(), category=payload.categoria, severity=payload.gravidade, description=payload.descricao, professional_id=principal.professional_id)
    repo.log_audit(usuario_id=principal.user_id, recurso="alerts", acao="criar_regra_alerta", permitido=True, motivo=f"Regra {rule['codigo']} criada")
    return rule


@router.get("", summary="Listar alertas de pacientes vinculados")
async def list_alerts(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    linked_patients = repo.list_professional_patients(principal.professional_id or "") if Role.PROFISSIONAL.value in principal.roles else []
    has_any_link = bool(linked_patients)
    authorize_clinical_action(principal, ClinicalAction.ACCESS_CLINICAL_ALERTS, has_active_link=has_any_link)
    ids = {patient["id"] for patient in linked_patients}
    return {"items": [item for item in repo.list_alerts() if item.get("paciente_id") in ids], "diagnostico_automatico": False}


@router.post("/{alert_id}/transition", summary="Atualizar estado do alerta clinico")
async def transition_alert(alert_id: str, payload: AlertTransitionRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    alert = next((item for item in repo.list_alerts() if item.get("id") == alert_id), None)
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alerta nao encontrado.")
    linked = repo.has_active_link(principal.professional_id, alert["paciente_id"])
    authorize_clinical_action(principal, ClinicalAction.ACCESS_CLINICAL_ALERTS, has_active_link=linked)
    updated = repo.transition_alert(alert_id, new_status=payload.novo_status.value, actor_user_id=principal.user_id, reason=payload.justificativa_tratativa)
    repo.log_audit(usuario_id=principal.user_id, recurso="alerts", acao="transicionar_alerta", permitido=True, motivo=f"{alert_id} -> {payload.novo_status.value}", paciente_id=alert["paciente_id"])
    return {"alert_id": alert_id, "status": (updated or {}).get("status", payload.novo_status.value), "justificativa_tratativa": payload.justificativa_tratativa, "diagnostico_automatico": False}
