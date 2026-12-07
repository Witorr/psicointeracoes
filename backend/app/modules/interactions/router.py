from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import ClinicalAction, Role, authorize_clinical_action
from app.core.repository import repo

router = APIRouter(prefix="/interactions", tags=["interactions"])


class InteractionCheckRequest(BaseModel):
    paciente_id: str
    principios_ativos: List[str] = Field(..., min_length=2)


@router.get("/catalog", summary="Listar interacoes farmacologicas catalogadas")
async def list_interaction_catalog(paciente_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    linked = repo.has_active_link(principal.professional_id, paciente_id)
    authorize_clinical_action(principal, ClinicalAction.CHECK_INTERACTIONS, has_active_link=linked)
    return {"items": repo.list_interactions()}


@router.post("/check", summary="Consultar possiveis interacoes de medicamentos")
async def check_interactions(payload: InteractionCheckRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    linked = repo.has_active_link(principal.professional_id, payload.paciente_id)
    authorize_clinical_action(principal, ClinicalAction.CHECK_INTERACTIONS, has_active_link=linked)
    normalized = [value.strip().casefold() for value in payload.principios_ativos if value.strip()]
    rules = repo.list_interactions()
    pairs = []
    matches = []
    for index, first in enumerate(normalized):
        for second in normalized[index + 1:]:
            pairs.append((first, second))
            for rule in rules:
                if {first, second} == {str(rule.get("principio_a", "")).strip().casefold(), str(rule.get("principio_b", "")).strip().casefold()}:
                    matches.append(rule)

    if repo.client is not None:
        consult = repo.client.table("consultas_interacao").insert({"paciente_id": payload.paciente_id, "profissional_id": principal.professional_id}).execute().data[0]
        repo.client.table("itens_consulta_interacao").insert([{"consulta_id": consult["id"], "principio_ativo": item} for item in normalized]).execute()
        if matches:
            repo.client.table("resultados_interacao").insert([{"consulta_id": consult["id"], "interacao_id": item.get("id"), "gravidade": item.get("gravidade"), "resumo": item.get("risco") or "Interacao identificada na base consultada."} for item in matches]).execute()
    repo.log_audit(usuario_id=principal.user_id, recurso="interactions", acao="consultar_interacoes", permitido=True, motivo=f"{len(pairs)} pares consultados", paciente_id=payload.paciente_id)
    return {
        "principios_analisados": normalized,
        "pares_avaliados": pairs,
        "resultados": matches,
        "aviso_clinico": "Ausencia de interacao identificada na base consultada nao significa ausencia de risco. Consulte as fontes farmacologicas e valide os achados clinicamente.",
        "fontes_configuradas": sorted({item.get("fonte", "Fonte clinica") for item in rules}),
    }
