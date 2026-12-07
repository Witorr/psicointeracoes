from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import Role
from app.core.repository import repo

router = APIRouter(prefix="/medications", tags=["medications"])
PSYCHOTROPIC_ATC_PREFIXES = ("N05", "N06", "N03A")


class MedicationCreateRequest(BaseModel):
    principio_ativo: str
    nome_comercial: Optional[str] = None
    classe_farmacologica: str = "Psicotropico"
    codigo_atc: str
    forma_farmaceutica: str
    concentracao: str
    via_administracao: str
    fonte_validacao: str = "ANVISA/ATC-DDD"


@router.get("", summary="Pesquisar catalogo de medicamentos no Supabase")
async def search_medications(q: Optional[str] = Query(None), principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PROFISSIONAL.value not in principal.roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Consulta ao catalogo restrita a profissionais.")
    return {"items": repo.list_medications(q), "fonte": "supabase" if repo.is_supabase_active else "indisponivel"}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Cadastrar medicamento psicotropico no catalogo")
async def create_medication(payload: MedicationCreateRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PROFISSIONAL.value not in principal.roles or not principal.professional_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Somente profissionais podem cadastrar medicamentos.")
    atc = payload.codigo_atc.strip().upper()
    if not atc.startswith(PSYCHOTROPIC_ATC_PREFIXES):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Escopo restrito a ATC N05, N06 ou N03A.")
    med = repo.create_medication({"principio_ativo": payload.principio_ativo.strip(), "nome_comercial": payload.nome_comercial, "codigo_atc": atc, "forma_farmaceutica": payload.forma_farmaceutica, "concentracao": payload.concentracao, "via_administracao": payload.via_administracao, "fonte_validacao": payload.fonte_validacao, "escopo_psicotropico": True, "ativo": True, "cadastrado_por": principal.professional_id})
    repo.log_audit(usuario_id=principal.user_id, recurso="medications", acao="cadastrar_psicotropico", permitido=True, motivo=f"{med['principio_ativo']} ({med['codigo_atc']})")
    return med
