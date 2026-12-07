from fastapi import APIRouter, Depends, HTTPException, status

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import Role
from app.core.repository import repo

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/access-logs", summary="Consultar trilha de auditoria de acessos e alterações")
async def list_access_logs(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if (
        Role.ADMINISTRADOR.value not in principal.roles
        and Role.ADMINISTRADOR_TECNICO.value not in principal.roles
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Consulta de auditoria restrita ao perfil administrativo.",
        )
    return {
        "escopo": "auditoria_operacional",
        "conteudo_clinico_exposto": False,
        "fonte": "supabase" if repo.is_supabase_active else "local",
        "registros": repo.list_audit_logs(),
    }
