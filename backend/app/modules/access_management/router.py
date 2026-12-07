from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import Role
from app.core.repository import repo

router = APIRouter(prefix="/access-management", tags=["access_management"])


class LinkCreateRequest(BaseModel):
    paciente_id: str
    profissional_id: str
    justificativa: str


class LinkRevokeRequest(BaseModel):
    motivo_encerramento: str


class LinkRequestDecision(BaseModel):
    decisao: str
    motivo_decisao: str


class PatientLinkRequest(BaseModel):
    profissional_id: str
    justificativa: str


class PatientProfessionalDecision(BaseModel):
    decisao: str


def _ensure_admin(principal: AuthenticatedPrincipal) -> None:
    if not {Role.ADMINISTRADOR.value, Role.ADMINISTRADOR_TECNICO.value}.intersection(principal.roles):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas a administracao pode gerenciar vinculos.")


@router.get("/links", summary="Listar vinculos profissional-paciente")
async def list_links(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_admin(principal)
    return {"items": repo.list_links()}


@router.post("/links", status_code=status.HTTP_201_CREATED, summary="Criar vinculo profissional-paciente")
async def create_link(payload: LinkCreateRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_admin(principal)
    link = repo.create_link(payload.paciente_id, payload.profissional_id, principal.user_id)
    repo.log_audit(usuario_id=principal.user_id, recurso="access_management", acao="criar_vinculo", permitido=True, motivo=payload.justificativa, paciente_id=payload.paciente_id)
    return link


@router.post("/patient-requests", status_code=status.HTTP_201_CREATED, summary="Solicitar vinculo como paciente")
async def create_patient_link_request(payload: PatientLinkRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PACIENTE.value not in principal.roles or not principal.patient_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas o titular pode solicitar um vinculo.")
    if not payload.justificativa.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Informe a justificativa da solicitacao.")
    return repo.create_link_request(patient_id=principal.patient_id, professional_id=payload.profissional_id, requester_user_id=principal.user_id, justification=payload.justificativa.strip())


@router.get("/my-professional-requests", summary="Listar pedidos de vínculo recebidos pelo paciente")
async def list_my_professional_requests(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PACIENTE.value not in principal.roles or not principal.patient_id:
        raise HTTPException(status_code=403, detail="Apenas o paciente pode consultar seus pedidos de vínculo.")
    return {"items": repo.list_patient_professional_requests(principal.patient_id)}


@router.post("/my-professional-requests/{request_id}/decision", summary="Confirmar ou rejeitar vínculo solicitado pelo profissional")
async def decide_my_professional_request(request_id: str, payload: PatientProfessionalDecision, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PACIENTE.value not in principal.roles or not principal.patient_id or not principal.user_id:
        raise HTTPException(status_code=403, detail="Apenas o paciente pode decidir sobre seus vínculos.")
    if payload.decisao not in {"aprovada", "rejeitada"}:
        raise HTTPException(status_code=422, detail="Decisão inválida.")
    try:
        result = repo.decide_professional_link_request(request_id=request_id, patient_id=principal.patient_id, actor_user_id=principal.user_id, decision=payload.decisao)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not result:
        raise HTTPException(status_code=404, detail="Solicitação pendente não encontrada para este paciente.")
    repo.log_audit(usuario_id=principal.user_id, recurso="access_management", acao=f"vinculo_{payload.decisao}_pelo_paciente", permitido=True, motivo=f"Solicitação {request_id} decidida pelo titular", paciente_id=principal.patient_id)
    return {"status": payload.decisao, "vinculo_criado": result["vinculo_criado"] is not None}


@router.post("/links/{link_id}/revoke", summary="Revogar vinculo sem eliminar historico")
async def revoke_link(link_id: str, payload: LinkRevokeRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_admin(principal)
    link = repo.revoke_link(link_id, reason=payload.motivo_encerramento, actor_user_id=principal.user_id)
    if not link:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vinculo ativo nao encontrado.")
    repo.log_audit(usuario_id=principal.user_id, recurso="access_management", acao="revogar_vinculo", permitido=True, motivo=payload.motivo_encerramento, paciente_id=link.get("paciente_id"))
    return {"link_id": link_id, "status": "encerrado", "motivo": payload.motivo_encerramento, "historico_preservado": True}


@router.get("/requests", summary="Listar solicitacoes de vinculo")
async def list_link_requests(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_admin(principal)
    return {"items": repo.list_link_requests()}


@router.post("/requests/{request_id}/decision", summary="Aprovar ou rejeitar solicitacao de vinculo")
async def decide_link_request(request_id: str, payload: LinkRequestDecision, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_admin(principal)
    if payload.decisao not in {"aprovada", "rejeitada"}:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Decisao invalida.")
    request = repo.get_link_request(request_id)
    if request and repo.link_request_origin(request) == "profissional" and payload.decisao == "aprovada":
        raise HTTPException(status_code=409, detail="Este vínculo depende da confirmação do paciente.")
    result = repo.decide_link_request(request_id, decision=payload.decisao, reason=payload.motivo_decisao, actor_user_id=principal.user_id)
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Solicitacao pendente nao encontrada.")
    repo.log_audit(usuario_id=principal.user_id, recurso="access_management", acao=f"solicitacao_{payload.decisao}", permitido=True, motivo=payload.motivo_decisao, paciente_id=result["solicitacao"].get("paciente_id"))
    return result
