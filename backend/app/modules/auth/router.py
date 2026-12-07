from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import get_settings
from app.core.keycloak import AuthenticatedPrincipal, get_current_principal

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/config", summary="Configuracao publica do Supabase Auth")
async def get_public_auth_config():
    settings = get_settings()
    public_key = settings.SUPABASE_PUBLISHABLE_KEY or settings.SUPABASE_ANON_KEY
    if not settings.SUPABASE_URL or not public_key:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase Auth nao configurado.")
    if public_key.startswith("sb_secret_") or public_key == settings.SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="A chave configurada para o navegador e secreta. Defina SUPABASE_PUBLISHABLE_KEY (sb_publishable_) ou uma chave anon legada.",
        )
    if not (public_key.startswith("sb_publishable_") or public_key.startswith("eyJ")):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Use uma chave publishable ou anon legada no navegador.")
    return {"supabase_url": settings.SUPABASE_URL, "supabase_publishable_key": public_key}


@router.get("/me", summary="Perfil e papeis do usuario Supabase autenticado")
async def get_me(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    return {
        "sub": principal.sub,
        "user_id": principal.user_id,
        "patient_id": principal.patient_id,
        "professional_id": principal.professional_id,
        "email": principal.email,
        "roles": principal.roles,
        "mfa_verified": principal.mfa_verified,
        "categoria_profissional": principal.categoria_profissional,
    }
