import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.store import store
from app.main import app


def _set_admin():
    store.reset()
    app.dependency_overrides[get_current_principal] = lambda: AuthenticatedPrincipal(
        sub="admin-op-1",
        email="admin@alento.local",
        roles=["administrador"],
        mfa_verified=True,
    )


def _clear():
    app.dependency_overrides.clear()


def test_admin_operational_indicators_without_clinical_content():
    _set_admin()
    client = TestClient(app)
    res = client.get("/api/v1/administration/indicators")
    assert res.status_code == 200
    body = res.json()
    assert body["acesso_clinico_irrestrito"] is False
    assert body["indicadores"]["pacientes_ativos"] >= 2
    _clear()


def test_admin_patient_and_professional_lifecycle():
    _set_admin()
    client = TestClient(app)

    res_pat = client.post(
        "/api/v1/patients",
        json={
            "nome": "Joana Pereira",
            "cpf": "11122233344",
            "email": "joana@exemplo.com",
            "data_nascimento": "1990-05-12",
        },
    )
    assert res_pat.status_code == 201
    assert res_pat.json()["cpf_masked"] == "***.222.333-**"

    # Especialista sem especialidade deve falhar
    res_esp_fail = client.post(
        "/api/v1/professionals",
        json={
            "nome": "Dr. Carlos",
            "email": "carlos@exemplo.com",
            "categoria_profissional": "especialista",
            "profissao_origem": "medico",
            "registro_profissional": "CRM-99999",
            "uf_registro": "RJ",
        },
    )
    assert res_esp_fail.status_code == 422

    # Especialista com especialidade cadastra como pendente e pode ser ativado
    res_esp_ok = client.post(
        "/api/v1/professionals",
        json={
            "nome": "Dr. Carlos",
            "email": "carlos@exemplo.com",
            "categoria_profissional": "especialista",
            "profissao_origem": "medico",
            "especialidade": "Neurologia",
            "registro_profissional": "CRM-99999",
            "uf_registro": "RJ",
        },
    )
    assert res_esp_ok.status_code == 201
    prof_id = res_esp_ok.json()["id"]
    assert res_esp_ok.json()["situacao_cadastral"] == "pendente"

    res_act = client.patch(
        f"/api/v1/professionals/{prof_id}/status",
        json={"situacao_cadastral": "ativo"},
    )
    assert res_act.status_code == 200
    assert res_act.json()["situacao_cadastral"] == "ativo"
    _clear()


def test_admin_link_approval_revocation_questionnaires_and_audit():
    _set_admin()
    client = TestClient(app)

    # Aprovar solicitação pendente cria vínculo ativo
    res_dec = client.post(
        "/api/v1/access-management/requests/sol-001/decision",
        json={"decisao": "aprovada", "motivo_decisao": "Equipe assistencial autorizada"},
    )
    assert res_dec.status_code == 200
    link_id = res_dec.json()["vinculo_criado"]["id"]

    # Revogar vínculo preserva histórico
    res_rev = client.post(
        f"/api/v1/access-management/links/{link_id}/revoke",
        json={"motivo_encerramento": "Troca de profissional"},
    )
    assert res_rev.status_code == 200
    assert res_rev.json()["historico_preservado"] is True

    # Questionário não publica sem validação clínica
    res_q = client.post(
        "/api/v1/questionnaires",
        json={"codigo": "WHO-5", "titulo": "Bem-estar WHO-5", "perguntas_count": 5},
    )
    assert res_q.status_code == 201
    q_id = res_q.json()["id"]

    assert (
        client.post(f"/api/v1/questionnaires/{q_id}/publish?validado_clinicamente=false").status_code
        == 422
    )
    assert (
        client.post(f"/api/v1/questionnaires/{q_id}/publish?validado_clinicamente=true").status_code
        == 200
    )

    # Auditoria registrou as operações
    res_audit = client.get("/api/v1/audit/access-logs")
    assert res_audit.status_code == 200
    assert res_audit.json()["conteudo_clinico_exposto"] is False
    assert len(res_audit.json()["registros"]) >= 4
    _clear()
