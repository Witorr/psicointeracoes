from fastapi import APIRouter, Depends, HTTPException, status
from datetime import date
from pydantic import BaseModel, Field, model_validator

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import ClinicalAction, Role, authorize_clinical_action
from app.core.repository import repo
from app.modules.users.provisioning import AccountProvisioningError, provision_managed_account

router = APIRouter(prefix="/patients", tags=["patients"])


class PatientCreateRequest(BaseModel):
    nome: str
    cpf: str
    email: str
    data_nascimento: str


class ProfessionalPatientInviteRequest(BaseModel):
    nome: str = Field(..., min_length=2, max_length=180)
    cpf: str
    email: str = Field(..., pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    data_nascimento: date

    @model_validator(mode="after")
    def validate_cpf(self):
        digits = "".join(char for char in self.cpf if char.isdigit())
        if len(digits) != 11 or len(set(digits)) == 1:
            raise ValueError("Informe um CPF válido com 11 dígitos.")
        self.cpf = digits
        return self


class ProfessionalLinkRequest(BaseModel):
    email: str = Field(..., pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _ensure_active_professional(principal: AuthenticatedPrincipal) -> None:
    if Role.PROFISSIONAL.value not in principal.roles or not principal.professional_id or not principal.user_id or principal.situacao_cadastral != "ativo":
        raise HTTPException(status_code=403, detail="Acesso exclusivo a profissionais ativos.")


def _ensure_admin(principal: AuthenticatedPrincipal) -> None:
    if not {Role.ADMINISTRADOR.value, Role.ADMINISTRADOR_TECNICO.value}.intersection(principal.roles):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito ao perfil administrativo.")


@router.get("/me", summary="Consultar a identidade do paciente autenticado")
async def get_my_patient(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PACIENTE.value not in principal.roles or not principal.patient_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Conta sem perfil de paciente.")
    return {"id": principal.patient_id, "email": principal.email}


@router.get("/linked", summary="Listar pacientes com vinculo ativo do profissional")
async def list_linked_patients(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PROFISSIONAL.value not in principal.roles or not principal.professional_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso exclusivo a profissionais.")
    return {"items": repo.list_professional_patients(principal.professional_id)}


@router.post("/professional-invitations", status_code=201, summary="Convidar novo paciente pelo profissional")
async def invite_patient_by_professional(payload: ProfessionalPatientInviteRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_active_professional(principal)
    try:
        repo.ensure_professional_link_schema()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="A migração de vínculos profissionais ainda não foi aplicada no Supabase.") from exc
    if repo.patient_exists_for_cpf(payload.cpf):
        raise HTTPException(status_code=409, detail="Este paciente já possui cadastro. Solicite o vínculo pela opção de paciente existente.")
    try:
        profile = provision_managed_account(payload={
            "role": "paciente", "nome": payload.nome, "email": payload.email,
            "patient": {"cpf": payload.cpf, "data_nascimento": payload.data_nascimento.isoformat()},
        }, actor_user_id=principal.user_id)
    except AccountProvisioningError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    try:
        request = repo.request_professional_link(patient_id=profile["perfil_id"], professional_id=principal.professional_id, requester_user_id=principal.user_id)
    except Exception as exc:
        repo.log_audit(usuario_id=principal.user_id, recurso="patients", acao="convidar_paciente_sem_vinculo", permitido=True, motivo=f"Convite criado para perfil {profile['perfil_id']}; solicitação de vínculo pendente de recuperação", paciente_id=profile["perfil_id"])
        raise HTTPException(status_code=503, detail="Convite enviado, mas não foi possível registrar o vínculo. Solicite o vínculo pela opção de paciente existente.") from exc
    repo.log_audit(usuario_id=principal.user_id, recurso="patients", acao="convidar_paciente", permitido=True, motivo=f"Perfil {profile['perfil_id']} convidado; vínculo aguardando confirmação do paciente", paciente_id=profile["perfil_id"])
    return {"perfil_id": profile["perfil_id"], "invitation_sent": profile["invitation_sent"], "solicitacao_id": request["id"], "status_vinculo": "pendente"}


@router.post("/professional-link-requests", status_code=202, summary="Solicitar vínculo com paciente existente")
async def request_existing_patient_link(payload: ProfessionalLinkRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_active_professional(principal)
    try:
        repo.ensure_professional_link_schema()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="A migração de vínculos profissionais ainda não foi aplicada no Supabase.") from exc
    patient_id = repo.find_patient_id_by_email(payload.email)
    if patient_id:
        try:
            request = repo.request_professional_link(patient_id=patient_id, professional_id=principal.professional_id, requester_user_id=principal.user_id)
            repo.log_audit(usuario_id=principal.user_id, recurso="patients", acao="solicitar_vinculo", permitido=True, motivo=f"Solicitação {request['id']} aguarda confirmação do paciente", paciente_id=patient_id)
        except ValueError:
            pass
    return {"message": "Se houver uma conta de paciente com esse e-mail, a solicitação estará disponível para confirmação no perfil do paciente."}


@router.get("/professional-link-requests", summary="Acompanhar vínculos solicitados pelo profissional")
async def list_own_professional_requests(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_active_professional(principal)
    return {"items": repo.list_professional_link_requests(principal.professional_id, principal.user_id)}


@router.get("", summary="Listar pacientes cadastrados (visao administrativa mascarada)")
async def list_patients(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_admin(principal)
    repo.log_audit(usuario_id=principal.user_id, recurso="patients", acao="listar_administrativo", permitido=True, motivo="Listagem administrativa")
    return {"items": repo.list_patients(), "fonte": "supabase" if repo.is_supabase_active else "sem_conexao"}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Cadastrar perfil de paciente")
async def create_patient(payload: PatientCreateRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_admin(principal)
    try:
        result = provision_managed_account(payload={
            "role": "paciente", "nome": payload.nome, "email": payload.email,
            "cpf": payload.cpf, "data_nascimento": payload.data_nascimento,
            "patient": {"cpf": payload.cpf, "data_nascimento": payload.data_nascimento},
        }, actor_user_id=principal.user_id)
    except AccountProvisioningError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    repo.log_audit(usuario_id=principal.user_id, recurso="patients", acao="criar_paciente", permitido=True, motivo=f"Novo perfil cadastrado: {result['perfil_id']}; convite enviado={result['invitation_sent']}")
    return {"status": "criado", **result}


@router.get("/{patient_id}", summary="Consultar dados cadastrais com autorizacao")
async def get_patient(patient_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PACIENTE.value in principal.roles and principal.patient_id == patient_id:
        return {"patient_id": patient_id, "acesso": "titular"}
    linked = repo.has_active_link(principal.professional_id, patient_id)
    authorize_clinical_action(principal, ClinicalAction.VIEW_PATIENT_DEMOGRAPHICS, has_active_link=linked)
    return {"patient_id": patient_id, "acesso": "profissional_vinculado"}
