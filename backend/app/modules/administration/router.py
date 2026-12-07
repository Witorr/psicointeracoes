from fastapi import APIRouter, Depends, HTTPException, status

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import Role
from app.core.repository import repo

router = APIRouter(prefix="/administration", tags=["administration"])


def _require_admin(principal: AuthenticatedPrincipal) -> None:
    if (
        Role.ADMINISTRADOR.value not in principal.roles
        and Role.ADMINISTRADOR_TECNICO.value not in principal.roles
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito ao perfil administrativo.",
        )


@router.get("/indicators", summary="Indicadores operacionais (sem conteúdo clínico)")
async def get_operational_indicators(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    _require_admin(principal)
    return {
        "escopo": "operacional",
        "acesso_clinico_irrestrito": False,
        "fonte": "supabase" if repo.is_supabase_active else "local",
        "indicadores": repo.get_indicators(),
    }
