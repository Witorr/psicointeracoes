from fastapi import APIRouter, Depends, HTTPException, status
from datetime import date
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import Role
from app.core.repository import repo
from app.core.security import mask_email
from app.core.permissions import ProfessionalCategory
from app.modules.users.provisioning import AccountProvisioningError, provision_managed_account

router = APIRouter(prefix="/users", tags=["users"])


class UserProfileResponse(BaseModel):
    subject: str
    email_masked: str
    roles: list[str]
    ativo: bool = True


@router.get("/profile", response_model=UserProfileResponse, summary="Perfil básico do usuário")
async def read_profile(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    return UserProfileResponse(
        subject=principal.sub,
        email_masked=mask_email(principal.email or "usuario@alento.local"),
        roles=principal.roles,
    )


class ConsentRecordRequest(BaseModel):
    termo_tipo: str
    versao: str
    aceito: bool


class ManagedAccountCreateRequest(BaseModel):
    role: Literal["paciente", "profissional", "administrador"]
    nome: str = Field(..., min_length=2, max_length=180)
    email: str = Field(..., min_length=6, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    cpf: Optional[str] = None
    data_nascimento: Optional[date] = None
    categoria_profissional: Optional[ProfessionalCategory] = None
    profissao_origem: Optional[str] = None
    especialidade: Optional[str] = None
    registro_profissional: Optional[str] = None
    uf_registro: Optional[str] = Field(None, min_length=2, max_length=2)
    habilitacoes_adicionais: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_role_fields(self):
        if self.role == "paciente":
            digits = "".join(char for char in (self.cpf or "") if char.isdigit())
            if len(digits) != 11 or len(set(digits)) == 1:
                raise ValueError("Informe um CPF valido com 11 digitos.")
            if not self.data_nascimento:
                raise ValueError("Data de nascimento e obrigatoria para paciente.")
        elif self.role == "profissional":
            required = {
                "categoria_profissional": self.categoria_profissional,
                "profissao_origem": self.profissao_origem,
                "registro_profissional": self.registro_profissional,
                "uf_registro": self.uf_registro,
            }
            missing = [name for name, value in required.items() if not value or not str(value).strip()]
            if missing:
                raise ValueError("Preencha categoria, profissao de origem, registro e UF do profissional.")
            if self.categoria_profissional == ProfessionalCategory.ESPECIALISTA and not self.especialidade:
                raise ValueError("Especialidade e obrigatoria para a categoria especialista.")
        return self


class SelfProfileRequest(BaseModel):
    role: Literal["paciente", "profissional"]
    cpf: Optional[str] = None
    data_nascimento: Optional[date] = None
    categoria_profissional: Optional[ProfessionalCategory] = None
    profissao_origem: Optional[str] = None
    especialidade: Optional[str] = None
    registro_profissional: Optional[str] = None
    uf_registro: Optional[str] = None

    @model_validator(mode="after")
    def validate_details(self):
        if self.role == "paciente":
            digits = "".join(char for char in (self.cpf or "") if char.isdigit())
            if len(digits) != 11 or len(set(digits)) == 1 or not self.data_nascimento:
                raise ValueError("Informe CPF valido e data de nascimento.")
            self.cpf = digits
        elif not all((self.categoria_profissional, self.profissao_origem, self.registro_profissional, self.uf_registro)):
            raise ValueError("Preencha os dados profissionais obrigatorios.")
        elif self.categoria_profissional == ProfessionalCategory.ESPECIALISTA and not self.especialidade:
            raise ValueError("Informe a especialidade.")
        if self.uf_registro and len(self.uf_registro) != 2:
            raise ValueError("Informe a UF com duas letras.")
        return self


@router.post("/me/profiles", status_code=status.HTTP_201_CREATED, summary="Adicionar perfil ao administrador atual")
async def add_own_profile(payload: SelfProfileRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.ADMINISTRADOR.value not in principal.roles or not principal.user_id:
        raise HTTPException(status_code=403, detail="Somente o administrador operacional pode adicionar um perfil a propria conta.")
    if payload.role in principal.roles:
        raise HTTPException(status_code=409, detail="Este perfil ja esta ativo na conta.")
    try:
        profile_id = repo.add_profile_to_user(
            usuario_id=principal.user_id, role=payload.role, actor_user_id=principal.user_id,
            patient={"cpf": payload.cpf, "data_nascimento": payload.data_nascimento.isoformat()} if payload.role == "paciente" else None,
            professional={"categoria_profissional": payload.categoria_profissional.value,
                          "profissao_origem": payload.profissao_origem.strip(), "especialidade": payload.especialidade,
                          "registro_profissional": payload.registro_profissional.strip(),
                          "uf_registro": payload.uf_registro.upper()} if payload.role == "profissional" else None)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Nao foi possivel vincular o perfil no Supabase.") from exc
    repo.log_audit(usuario_id=principal.user_id, recurso="users", acao="adicionar_perfil_proprio",
                   permitido=True, motivo=f"Perfil {payload.role} associado ({profile_id})")
    return {"role": payload.role, "perfil_id": profile_id,
            "situacao_profissional": "pendente" if payload.role == "profissional" else None}


@router.post("/provision", status_code=status.HTTP_201_CREATED, summary="Criar perfil e convidar conta Supabase Auth")
async def provision_account(payload: ManagedAccountCreateRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if not {Role.ADMINISTRADOR.value, Role.ADMINISTRADOR_TECNICO.value}.intersection(principal.roles):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas a administracao pode criar contas.")
    if payload.role == Role.ADMINISTRADOR.value and Role.ADMINISTRADOR.value not in principal.roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Somente um administrador operacional pode conceder o papel de administrador.")

    normalized = payload.model_dump(mode="json")
    if normalized["role"] == "paciente":
        normalized["patient"] = {"cpf": payload.cpf, "data_nascimento": payload.data_nascimento.isoformat()}
    elif normalized["role"] == "profissional":
        normalized["professional"] = {
            "categoria_profissional": payload.categoria_profissional.value,
            "profissao_origem": payload.profissao_origem.strip(),
            "especialidade": payload.especialidade.strip() if payload.especialidade else None,
            "registro_profissional": payload.registro_profissional.strip(),
            "uf_registro": payload.uf_registro.upper(),
            "habilitacoes_adicionais": payload.habilitacoes_adicionais,
        }
    try:
        result = provision_managed_account(payload=normalized, actor_user_id=principal.user_id)
    except AccountProvisioningError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    repo.log_audit(
        usuario_id=principal.user_id,
        recurso="users",
        acao="provisionar_conta",
        permitido=True,
        motivo=f"Perfil {payload.role} criado ({result['perfil_id']}); convite enviado={result['invitation_sent']}",
    )
    return {
        "status": "criado",
        **result,
        "situacao_profissional": "pendente" if payload.role == "profissional" else None,
    }


@router.post("/consents", summary="Registrar consentimento LGPD por finalidade específica")
async def record_consent(
    payload: ConsentRecordRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
):
    if payload.termo_tipo not in {
        "termo_uso",
        "aviso_privacidade",
        "dados_saude",
        "compartilhamento_assistencial",
        "responsabilidade_profissional",
        "responsabilidade_administrativa",
        "pesquisa_uso_secundario",
    }:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Tipo de termo LGPD inválido.",
        )
    if repo.client is None or not principal.user_id:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Registro de consentimento requer Supabase conectado.")
    terms = repo.client.table("termos_consentimento").select("id").eq("tipo", payload.termo_tipo).eq("versao", payload.versao).eq("ativo", True).limit(1).execute().data or []
    if not terms:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Termo ativo nao encontrado para esta versao.")
    record = repo.client.table("registros_consentimento").insert({
        "usuario_id": principal.user_id,
        "termo_id": terms[0]["id"],
        "aceito": payload.aceito,
    }).execute().data
    repo.log_audit(
        usuario_id=principal.user_id,
        recurso="consents",
        acao="registrar_consentimento",
        permitido=True,
        motivo=f"{payload.termo_tipo} v{payload.versao}: {'aceito' if payload.aceito else 'recusado'}",
    )
    return {
        "status": "registrado",
        "id": record[0]["id"] if record else None,
        "usuario_id": principal.user_id,
        "termo_tipo": payload.termo_tipo,
        "versao": payload.versao,
        "aceito": payload.aceito,
    }
