"""Supabase Auth validation and application profile resolution.

The module keeps its historic name to avoid changing every router import. Tokens
are validated by Supabase Auth; authorization roles are loaded from the database
and never trusted from browser supplied metadata.
"""

from typing import Any, Dict, List, Optional
import base64
import json

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.core.database import get_supabase
from app.core.security import FieldCipher

bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticatedPrincipal(BaseModel):
    sub: str
    user_id: Optional[str] = None
    patient_id: Optional[str] = None
    professional_id: Optional[str] = None
    email: Optional[str] = None
    roles: List[str] = Field(default_factory=list)
    mfa_verified: bool = False
    categoria_profissional: Optional[str] = None
    profissao_origem: Optional[str] = None
    especialidade: Optional[str] = None
    situacao_cadastral: Optional[str] = None
    habilitacoes_adicionais: List[str] = Field(default_factory=list)
    raw_claims: Dict[str, Any] = Field(default_factory=dict)


def _claims_from_verified_token(token: str) -> Dict[str, Any]:
    """Read claims after Supabase Auth has independently validated the token."""
    try:
        encoded = token.split(".")[1]
        encoded += "=" * (-len(encoded) % 4)
        claims = json.loads(base64.urlsafe_b64decode(encoded.encode("ascii")))
        return claims if isinstance(claims, dict) else {}
    except (IndexError, ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return {}


def _items(response: Any) -> List[Dict[str, Any]]:
    data = getattr(response, "data", None) or []
    return data if isinstance(data, list) else []


async def get_current_principal(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> AuthenticatedPrincipal:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessao Supabase nao fornecida.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    client = get_supabase()
    if client is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase nao configurado.")

    try:
        user = client.auth.get_user(credentials.credentials).user
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessao Supabase invalida ou expirada.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if not user or not user.id or not user.email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="A conta nao possui e-mail validado.")
    if not getattr(user, "email_confirmed_at", None):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Confirme seu e-mail antes de acessar a plataforma.")

    try:
        result = (
            client.table("usuarios")
            .select("id,ativo,supabase_auth_id")
            .eq("supabase_auth_id", str(user.id))
            .limit(1)
            .execute()
        )
        profiles = _items(result)
        if not profiles:
            email_hash = FieldCipher().blind_index(user.email)
            profiles = _items(
                client.table("usuarios")
                .select("id,ativo,supabase_auth_id")
                .eq("email_hash", email_hash)
                .limit(1)
                .execute()
            )
        if not profiles or not profiles[0].get("ativo", True):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Conta sem perfil ativo na plataforma.")

        profile = profiles[0]
        user_id = profile["id"]
        if not profile.get("supabase_auth_id"):
            client.table("usuarios").update({"supabase_auth_id": str(user.id)}).eq("id", user_id).execute()

        role_rows = _items(
            client.table("usuarios_papeis")
            .select("papel:papeis(codigo)")
            .eq("usuario_id", user_id)
            .eq("ativo", True)
            .execute()
        )
        roles = [row["papel"]["codigo"] for row in role_rows if row.get("papel") and row["papel"].get("codigo")]
        patient_rows = _items(client.table("pacientes").select("id").eq("usuario_id", user_id).limit(1).execute())
        professional_rows = _items(
            client.table("profissionais")
            .select("id,categoria_profissional,profissao_origem,especialidade,situacao_cadastral,habilitacoes_adicionais")
            .eq("usuario_id", user_id)
            .limit(1)
            .execute()
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Falha ao carregar o perfil de acesso no Supabase.",
        ) from exc

    professional = professional_rows[0] if professional_rows else {}
    claims = _claims_from_verified_token(credentials.credentials)
    return AuthenticatedPrincipal(
        sub=str(user.id),
        user_id=user_id,
        patient_id=patient_rows[0]["id"] if patient_rows else None,
        professional_id=professional.get("id"),
        email=user.email,
        roles=roles,
        mfa_verified=claims.get("aal") == "aal2",
        categoria_profissional=professional.get("categoria_profissional"),
        profissao_origem=professional.get("profissao_origem"),
        especialidade=professional.get("especialidade"),
        situacao_cadastral=professional.get("situacao_cadastral"),
        habilitacoes_adicionais=professional.get("habilitacoes_adicionais") or [],
        raw_claims=claims,
    )
