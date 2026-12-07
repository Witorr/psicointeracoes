from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import ProfessionalCategory, Role
from app.core.repository import repo
from app.modules.users.provisioning import AccountProvisioningError, provision_managed_account

router = APIRouter(prefix="/professionals", tags=["professionals"])


class ProfessionalCreateRequest(BaseModel):
    nome: str
    email: str
    categoria_profissional: ProfessionalCategory
    profissao_origem: str = Field(..., description="Ex.: medico, psicologo, farmaceutico, enfermeiro")
    especialidade: Optional[str] = Field(None, description="Obrigatória quando categoria_profissional == especialista")
    registro_profissional: str = Field(..., description="CRM, CRP, CRF ou COREN")
    uf_registro: str = Field(..., min_length=2, max_length=2)
    habilitacoes_adicionais: List[str] = []


class ProfessionalStatusRequest(BaseModel):
    situacao_cadastral: str = Field(..., pattern="^(pendente|ativo|suspenso|inativo)$")


@router.get("/workspace", summary="Dados do ambiente profissional com vinculos ativos")
async def get_professional_workspace(
    patient_id: Optional[str] = None,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    if Role.PROFISSIONAL.value not in principal.roles or not principal.professional_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso exclusivo a profissionais ativos.")
    if principal.situacao_cadastral != "ativo":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Situacao cadastral profissional nao esta ativa.")
    patients = repo.list_professional_patients(principal.professional_id)
    linked_ids = {patient["id"] for patient in patients}
    selected_id = patient_id if patient_id in linked_ids else (patients[0]["id"] if patients else None)
    medications = repo.list_medications()
    alerts = [item for item in repo.list_alerts() if item.get("paciente_id") in linked_ids]
    workspace = {
        "professional_id": principal.professional_id,
        "active_role": principal.categoria_profissional,
        "profissao_origem": principal.profissao_origem,
        "habilitacoes_adicionais": principal.habilitacoes_adicionais,
        "patients": patients,
        "active_patient_id": selected_id,
        "medications": medications,
        "alerts": alerts,
        "treatments": repo.list_patient_treatments(selected_id) if selected_id else [],
        "history": repo.list_patient_history(selected_id) if selected_id else [],
        "assessment_scores": repo.list_patient_assessment_scores(selected_id) if selected_id else [],
        "schedules": repo.list_patient_schedules(selected_id, principal.professional_id) if selected_id else [],
        "known_interactions": repo.list_interactions(),
        "questionnaires": [item for item in repo.list_questionnaires() if item.get("status") == "publicada"],
    }
    return workspace


@router.get("", summary="Listar profissionais cadastrados")
async def list_professionals(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if (
        Role.ADMINISTRADOR.value not in principal.roles
        and Role.ADMINISTRADOR_TECNICO.value not in principal.roles
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Listagem administrativa restrita a administradores.",
        )
    return {"items": repo.list_professionals(), "fonte": "supabase" if repo.is_supabase_active else "local"}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Cadastro de profissional de saúde")
async def create_professional(
    payload: ProfessionalCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    if (
        Role.ADMINISTRADOR.value not in principal.roles
        and Role.ADMINISTRADOR_TECNICO.value not in principal.roles
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Somente administradores podem cadastrar profissionais.",
        )

    if payload.categoria_profissional == ProfessionalCategory.ESPECIALISTA and not payload.especialidade:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A categoria 'especialista' exige o preenchimento de especialidade e profissão de origem.",
        )

    try:
        prof = provision_managed_account(payload={
            "role": "profissional", "nome": payload.nome, "email": payload.email,
            "professional": {
                "categoria_profissional": payload.categoria_profissional.value,
                "profissao_origem": payload.profissao_origem,
                "especialidade": payload.especialidade,
                "registro_profissional": payload.registro_profissional,
                "uf_registro": payload.uf_registro.upper(),
                "habilitacoes_adicionais": payload.habilitacoes_adicionais,
            },
        }, actor_user_id=principal.user_id)
    except AccountProvisioningError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    repo.log_audit(
        usuario_id=principal.user_id,
        recurso="professionals",
        acao="criar_profissional",
        permitido=True,
        motivo=f"Profissional {prof['perfil_id']} ({payload.categoria_profissional.value}) cadastrado por {principal.sub}; convite enviado={prof['invitation_sent']}",
    )
    return {
        "status": "cadastrado",
        "id": prof["perfil_id"],
        "role": prof["role"],
        "invitation_sent": prof["invitation_sent"],
        "situacao_cadastral": "pendente",
    }


@router.patch("/{professional_id}/status", summary="Atualizar situação cadastral do profissional")
async def update_professional_status(
    professional_id: str,
    payload: ProfessionalStatusRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    if (
        Role.ADMINISTRADOR.value not in principal.roles
        and Role.ADMINISTRADOR_TECNICO.value not in principal.roles
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito a administradores.")

    prof = repo.update_professional_status(professional_id, payload.situacao_cadastral)
    if not prof:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profissional não encontrado.")

    repo.log_audit(
        usuario_id=principal.user_id,
        recurso="professionals",
        acao="alterar_situacao",
        permitido=True,
        motivo=f"{professional_id} -> {payload.situacao_cadastral} por {principal.sub}",
    )
    return prof
