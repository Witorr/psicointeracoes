from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from postgrest.exceptions import APIError

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import Role
from app.core.repository import repo

router = APIRouter(prefix="/questionnaires", tags=["questionnaires"])


class QuestionnaireCreateRequest(BaseModel):
    codigo: str
    titulo: str
    descricao: str = ""
    perguntas_count: int = 0


def _ensure_admin(principal: AuthenticatedPrincipal) -> None:
    if not {Role.ADMINISTRADOR.value, Role.ADMINISTRADOR_TECNICO.value}.intersection(principal.roles):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito ao perfil administrativo.")


@router.get("", summary="Listar questionarios e versoes do Supabase")
async def list_questionnaires(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_admin(principal)
    return {"items": repo.list_questionnaires()}


@router.get("/available", summary="Listar questionarios publicados para o paciente")
async def available_questionnaires(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PACIENTE.value not in principal.roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito a pacientes.")
    if repo.client is None:
        return {"items": []}
    rows = repo.client.table("questionario_versoes").select("id,versao,questionario:questionarios(codigo,titulo,descricao), perguntas:perguntas(id,ordem,etapa,enunciado,tipo_resposta,obrigatoria, opcoes:opcoes_resposta(id,ordem,rotulo,valor_referencia))").eq("status", "publicada").order("publicado_em", desc=True).execute().data or []
    for row in rows:
        row["perguntas"] = sorted(row.get("perguntas") or [], key=lambda question: question.get("ordem", 0))
        for question in row["perguntas"]:
            question["opcoes"] = sorted(question.get("opcoes") or [], key=lambda option: option.get("ordem", 0))
    return {"items": rows}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Criar questionario versionado")
async def create_questionnaire(payload: QuestionnaireCreateRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_admin(principal)
    try:
        item = repo.create_questionnaire(code=payload.codigo.strip().upper(), title=payload.titulo.strip(), description=payload.descricao, question_count=payload.perguntas_count, actor_user_id=principal.user_id)
    except APIError as exc:
        if getattr(exc, "code", None) == "23505":
            raise HTTPException(status_code=409, detail="Já existe uma versão com esses dados. Atualize a lista e tente novamente.") from exc
        raise HTTPException(status_code=503, detail="Não foi possível salvar o questionário no Supabase.") from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Não foi possível salvar o questionário no Supabase.") from exc
    repo.log_audit(usuario_id=principal.user_id, recurso="questionnaires", acao="criar_questionario", permitido=True, motivo=f"{item['codigo']} v{item['versao']} criado")
    return item


@router.post("/{questionnaire_id}/publish", summary="Publicar versao de questionario")
async def publish_questionnaire(questionnaire_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _ensure_admin(principal)
    item = repo.publish_questionnaire(questionnaire_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Versão não encontrada ou não está mais em rascunho.")
    repo.log_audit(usuario_id=principal.user_id, recurso="questionnaires", acao="liberar_versao", permitido=True, motivo=f"Versao {questionnaire_id} liberada pelo administrador")
    return item
