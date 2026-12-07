from typing import Any, Dict, Optional, Tuple

from app.core.config import get_settings
from app.core.repository import repo


class AccountProvisioningError(RuntimeError):
    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


def _find_auth_user(email: str) -> Optional[Any]:
    client = repo.client
    if client is None:
        raise AccountProvisioningError("Supabase nao configurado.", 503)
    target = email.strip().casefold()
    page = 1
    while page <= 50:
        users = client.auth.admin.list_users(page=page, per_page=200)
        for user in users or []:
            if (getattr(user, "email", "") or "").casefold() == target:
                return user
        if len(users or []) < 200:
            return None
        page += 1
    return None


def provision_managed_account(*, payload: Dict[str, Any], actor_user_id: Optional[str]) -> Dict[str, Any]:
    """Invite/attach a Supabase identity and create its least-privilege app profile."""
    client = repo.client
    if client is None:
        raise AccountProvisioningError("Supabase nao configurado.")
    email = payload["email"].strip().lower()
    if repo.profile_exists_for_email(email):
        raise AccountProvisioningError("Ja existe um perfil PSICOINTERAÇÕES com esse e-mail.")

    try:
        auth_user = _find_auth_user(email)
    except Exception as exc:
        raise AccountProvisioningError("Nao foi possivel consultar as identidades do Supabase Auth.", 502) from exc
    invitation_sent = False
    created_auth_user_id = None
    if auth_user:
        auth_user_id = str(auth_user.id)
    else:
        settings = get_settings()
        portal = {
            "paciente": "mobile-patient/index.html",
            "profissional": "web-professional/index.html",
            "administrador": "web-admin/index.html",
        }[payload["role"]]
        invite_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/invite.html"
        try:
            response = client.auth.admin.invite_user_by_email(
                email,
                options={"redirect_to": invite_url, "data": {"nome": payload["nome"], "portal_inicial": portal}},
            )
        except Exception as exc:
            raise AccountProvisioningError(
                "O convite nao foi enviado. Confira SMTP, a URL de redirecionamento permitida e se o e-mail ja existe no Auth.",
                502,
            ) from exc
        invited_user = getattr(response, "user", None)
        if invited_user is None or not getattr(invited_user, "id", None):
            raise AccountProvisioningError("O Supabase nao retornou a identidade criada pelo convite.", 502)
        auth_user_id = str(invited_user.id)
        created_auth_user_id = auth_user_id
        invitation_sent = True

    profile_data = {
        "auth_user_id": auth_user_id,
        "email": email,
        "name": payload["nome"].strip(),
        "role": payload["role"],
        "actor_user_id": actor_user_id,
        "patient": payload.get("patient"),
        "professional": payload.get("professional"),
    }
    try:
        profile = repo.create_managed_account_profile(**profile_data)
    except Exception as exc:
        if created_auth_user_id:
            try:
                client.auth.admin.delete_user(created_auth_user_id)
            except Exception:
                pass
        raise AccountProvisioningError("Nao foi possivel persistir o perfil no Supabase; o convite foi cancelado.", 500) from exc

    return {**profile, "invitation_sent": invitation_sent, "auth_user_exists": bool(auth_user and not invitation_sent)}
