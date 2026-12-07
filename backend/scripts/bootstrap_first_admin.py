"""Create the first Alento administrator profile and send its Auth invitation.

Run from the backend directory after migrations and environment variables are set:
    python scripts/bootstrap_first_admin.py

This is intentionally a one-time, interactive bootstrap. It never prints secrets.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.core.repository import repo
from app.modules.users.provisioning import AccountProvisioningError, provision_managed_account


def main() -> int:
    settings = get_settings()
    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY or repo.client is None:
        print("Configure SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY no backend/.env antes de continuar.")
        return 1
    if not settings.FIELD_ENCRYPTION_KEY:
        print("Configure FIELD_ENCRYPTION_KEY com a mesma chave usada pelo backend para cifrar os dados.")
        return 1
    if not settings.HASH_PEPPER or settings.HASH_PEPPER == "alento-dev-pepper-change-in-prod":
        print("Configure HASH_PEPPER com o mesmo pepper persistente usado pela aplicação.")
        return 1

    try:
        admin_role = repo.client.table("papeis").select("id").eq("codigo", "administrador").limit(1).execute().data or []
        if not admin_role:
            print("O papel administrador não existe. Aplique a migration 0002_seed_roles_and_catalog.sql primeiro.")
            return 1
        assigned_admins = repo.client.table("usuarios_papeis").select("id").eq("papel_id", admin_role[0]["id"]).eq("ativo", True).limit(1).execute().data or []
        existing_admins = repo.client.table("administradores").select("id").limit(1).execute().data or []
    except Exception:
        print("Não foi possível consultar a tabela administradores. Aplique as migrations 0001–0004 primeiro.")
        return 1
    if existing_admins or assigned_admins:
        print("O bootstrap foi bloqueado porque já existe um perfil admin nas tabelas públicas do app.")
        print("A tela Authentication → Users mostra apenas identidades Auth; excluir uma identidade não remove o perfil em public.administradores/public.usuarios.")
        print("Se esse perfil for órfão de teste, remova os registros públicos associados antes de tentar novamente.")
        return 2

    name = input("Nome completo do primeiro administrador: ").strip()
    email = input("E-mail do primeiro administrador: ").strip().lower()
    if len(name) < 2 or "@" not in email:
        print("Informe um nome e um e-mail válidos.")
        return 1

    try:
        result = provision_managed_account(
            payload={"role": "administrador", "nome": name, "email": email},
            actor_user_id=None,
        )
    except AccountProvisioningError as exc:
        print(f"Não foi possível criar o primeiro administrador: {exc}")
        cause_text = str(exc.__cause__ or "").casefold()
        if "email rate limit exceeded" in cause_text:
            print("O Supabase Auth limitou o envio de convites. O SMTP padrão permite apenas poucos e-mails por hora; aguarde a janela de limite ou configure um SMTP próprio no painel Supabase.")
        elif "email address not authorized" in cause_text:
            print("O SMTP padrão só permite destinatários autorizados da organização. Configure SMTP próprio para enviar convites a qualquer endereço.")
        elif "redirect url" in cause_text or "redirect_to" in cause_text:
            print("Inclua FRONTEND_BASE_URL/invite.html nas Redirect URLs permitidas em Supabase → Authentication → URL Configuration.")
        else:
            print("Confira a entrega de e-mail, a URL de retorno e as configurações do Supabase Auth.")
        return 1
    except Exception:
        print("Falha ao consultar o Supabase. Confira migrations, conectividade e as variáveis do backend.")
        return 1

    print(f"Perfil administrador criado (id {result['perfil_id']}).")
    if result["invitation_sent"]:
        print(f"Convite enviado para {email}. Abra o e-mail para definir a senha em {settings.FRONTEND_BASE_URL.rstrip('/')}/invite.html.")
    else:
        print(f"A identidade Auth já existia para {email}; o perfil foi associado a ela. Se ainda não confirmou o e-mail, convide/confirme a conta no Supabase Auth.")
    print("Após aceitar o convite e definir a senha, acesse o painel administrativo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
