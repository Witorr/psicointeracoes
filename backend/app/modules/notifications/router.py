from fastapi import APIRouter, Depends, HTTPException, status

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import Role
from app.core.repository import repo

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", summary="Listar notificacoes do usuario autenticado")
async def list_notifications(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if not principal.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Perfil de usuario nao encontrado.")
    if repo.client is None:
        return {"notificacoes": []}
    rows = repo.client.table("notificacoes").select("id,alerta_id,canal,titulo,mensagem,status,criado_em").eq("destinatario_usuario_id", principal.user_id).order("criado_em", desc=True).limit(100).execute().data or []
    return {"notificacoes": rows}
