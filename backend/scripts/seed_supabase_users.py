"""
Script idempotente para popular usuários de teste (Admins, Médicos/Profissionais e Pacientes),
vínculos e psicotrópicos iniciais no Supabase real usando o mesmo FieldCipher do backend.

Uso:
  backend\\.venv\\Scripts\\python.exe backend\\scripts\\seed_supabase_users.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_supabase
from app.core.security import FieldCipher


def upsert_user(client, cipher: FieldCipher, *, keycloak_sub: str, email: str, nome: str, papel_codigo: str) -> str:
    email_hash = cipher.blind_index(email)
    existing = client.table("usuarios").select("id").eq("keycloak_sub", keycloak_sub).execute()
    if existing.data:
        user_id = existing.data[0]["id"]
    else:
        res = (
            client.table("usuarios")
            .insert(
                {
                    "keycloak_sub": keycloak_sub,
                    "email_hash": email_hash,
                    "email_cifrado": cipher.encrypt(email),
                    "nome_cifrado": cipher.encrypt(nome),
                    "mfa_habilitado": papel_codigo != "paciente",
                }
            )
            .execute()
        )
        user_id = res.data[0]["id"]

    papel = client.table("papeis").select("id").eq("codigo", papel_codigo).execute()
    if papel.data:
        papel_id = papel.data[0]["id"]
        rel = (
            client.table("usuarios_papeis")
            .select("id")
            .eq("usuario_id", user_id)
            .eq("papel_id", papel_id)
            .execute()
        )
        if not rel.data:
            client.table("usuarios_papeis").insert({"usuario_id": user_id, "papel_id": papel_id}).execute()
    return user_id


def main() -> None:
    client = get_supabase()
    if client is None:
        print("ERRO: Preencha SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY em backend/.env antes de executar o seed.")
        sys.exit(1)

    cipher = FieldCipher()
    print("Conectado ao Supabase. Criando usuários de teste...")

    # 1. Administradores
    admin_op_uid = upsert_user(
        client, cipher,
        keycloak_sub="11111111-1111-4111-8111-111111111101",
        email="admin.operacional@alento.local",
        nome="Admin Operacional",
        papel_codigo="administrador",
    )
    if not client.table("administradores").select("id").eq("usuario_id", admin_op_uid).execute().data:
        client.table("administradores").insert({"usuario_id": admin_op_uid, "tipo_administrador": "operacional"}).execute()

    admin_tec_uid = upsert_user(
        client, cipher,
        keycloak_sub="11111111-1111-4111-8111-111111111102",
        email="admin.tecnico@alento.local",
        nome="Admin Técnico",
        papel_codigo="administrador_tecnico",
    )
    if not client.table("administradores").select("id").eq("usuario_id", admin_tec_uid).execute().data:
        client.table("administradores").insert({"usuario_id": admin_tec_uid, "tipo_administrador": "tecnico"}).execute()

    # 2. Profissionais (Psiquiatra, Clínico Geral, Psicólogo, Especialista)
    profs_spec = [
        ("22222222-2222-4222-8222-222222222201", "dra.helena@alento.local", "Dra. Helena Vasconcelos", "psiquiatra", "medico", "Psiquiatria", "CRM-54321", "SP", ["prescricao_habilitada"]),
        ("22222222-2222-4222-8222-222222222202", "dr.roberto@alento.local", "Dr. Roberto Almeida", "clinico_geral", "medico", "Clínica Médica", "CRM-67890", "RJ", ["prescricao_habilitada"]),
        ("22222222-2222-4222-8222-222222222203", "lucas.psicologo@alento.local", "Lucas Mendes", "psicologo", "psicologo", "TCC", "CRP-06/98123", "SP", []),
        ("22222222-2222-4222-8222-222222222204", "dra.camila.neuro@alento.local", "Dra. Camila Nogueira", "especialista", "medico", "Neurologia", "CRM-44556", "MG", []),
    ]
    prof_ids = {}
    for sub, email, nome, cat, orig, esp, reg, uf, habs in profs_spec:
        uid = upsert_user(client, cipher, keycloak_sub=sub, email=email, nome=nome, papel_codigo="profissional")
        ex = client.table("profissionais").select("id").eq("usuario_id", uid).execute()
        if ex.data:
            prof_ids[email] = ex.data[0]["id"]
        else:
            res = client.table("profissionais").insert({
                "usuario_id": uid,
                "categoria_profissional": cat,
                "profissao_origem": orig,
                "especialidade": esp,
                "registro_profissional": reg,
                "uf_registro": uf,
                "situacao_cadastral": "ativo",
                "habilitacoes_adicionais": habs,
            }).execute()
            prof_ids[email] = res.data[0]["id"]

    # 3. Pacientes
    pats_spec = [
        ("33333333-3333-4333-8333-333333333301", "maria.oliveira@alento.local", "Maria Silva Oliveira", "12345678901", "1991-04-18"),
        ("33333333-3333-4333-8333-333333333302", "rafael.santos@alento.local", "Rafael Augusto Santos", "98765432100", "1985-11-02"),
    ]
    pat_ids = {}
    for sub, email, nome, cpf, dob in pats_spec:
        uid = upsert_user(client, cipher, keycloak_sub=sub, email=email, nome=nome, papel_codigo="paciente")
        ex = client.table("pacientes").select("id").eq("usuario_id", uid).execute()
        if ex.data:
            pat_ids[email] = ex.data[0]["id"]
        else:
            res = client.table("pacientes").insert({
                "usuario_id": uid,
                "cpf_hash": cipher.blind_index(cpf),
                "cpf_cifrado": cipher.encrypt(cpf),
                "data_nascimento": dob,
            }).execute()
            pat_ids[email] = res.data[0]["id"]

    # 4. Vínculo ativo inicial (Maria <-> Dra. Helena)
    v_ex = (
        client.table("vinculos_profissionais")
        .select("id")
        .eq("paciente_id", pat_ids["maria.oliveira@alento.local"])
        .eq("profissional_id", prof_ids["dra.helena@alento.local"])
        .execute()
    )
    if not v_ex.data:
        client.table("vinculos_profissionais").insert({
            "paciente_id": pat_ids["maria.oliveira@alento.local"],
            "profissional_id": prof_ids["dra.helena@alento.local"],
            "status": "ativo",
            "criado_por": admin_op_uid,
        }).execute()

    print("Seed concluído com sucesso! Usuários criados/verificados:")
    print("- Admins: admin.operacional@alento.local, admin.tecnico@alento.local")
    print("- Profissionais: dra.helena@alento.local, dr.roberto@alento.local, lucas.psicologo@alento.local, dra.camila.neuro@alento.local")
    print("- Pacientes: maria.oliveira@alento.local, rafael.santos@alento.local")


if __name__ == "__main__":
    main()
